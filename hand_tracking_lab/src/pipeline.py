"""Bounded acquisition, inference, visualization and persistence stages."""

import json
from queue import Empty, Full, Queue
import threading
import time

from .calibration import CalibrationRun
from .camera import FrameSource
from .finger_kinematics import describe
from .hand_tracker import HandTracker, observation
from .performance import Performance
from .temporal_filter import Smoother
from .virtual_dof import DIGITS, MOTORS, project


class Session:
    def __init__(self, settings, video=None, preview=False):
        self.settings = settings
        self.video = video
        self.samples = Queue(maxsize=1)
        self.stop_flag = threading.Event()
        self.camera_ready = threading.Event()
        self.tracking_enabled = threading.Event()
        if not preview or video is not None:
            self.tracking_enabled.set()
        self.received = threading.Event()
        self.guard = threading.Lock()
        self.calibration = CalibrationRun(**settings['calibration'])
        self.filter = Smoother(**settings['filter'])
        self.recorder = None
        self.last = None
        self.preview_frame = None
        self.camera_warning = None
        self.error = None
        self.source_metadata = {'kind': 'video' if video else 'camera', 'camera': settings['camera']}
        self.latest_result = None
        self.previous_valid = False
        self.perf = Performance()
        self.capture_thread = threading.Thread(target=self.capture, name='lab-camera', daemon=True)
        self.worker = threading.Thread(target=self.inference, name='lab-tracker', daemon=True)

    def start(self):
        self.capture_thread.start()
        self.worker.start()

    def stop(self):
        self.stop_flag.set()

    def start_tracking(self):
        if self.camera_ready.is_set() and self.running and not self.stop_flag.is_set():
            self.tracking_enabled.set()
            return True
        return False

    @property
    def running(self):
        return self.capture_thread.is_alive() or self.worker.is_alive()

    def record(self, kind, packet):
        with self.guard:
            if self.recorder:
                self.recorder.send(kind, packet)

    def set_recorder(self, recorder):
        with self.guard:
            old, self.recorder = self.recorder, recorder
            if old:
                old.stop()
            if recorder and self.calibration.result:
                recorder.send('calibration', self.calibration.result.json())

    def calibration_action(self, reset=False):
        with self.guard:
            if reset:
                self.calibration = CalibrationRun(**self.settings['calibration'])
                self.filter.reset()
                self.last = None
            else:
                self.calibration.start_hold(time.perf_counter_ns())

    def set_filter(self, mode, tau):
        with self.guard:
            self.filter = Smoother(mode, tau, self.settings['filter']['reset_gap_s'])

    def publish_drop(self, frame, reason):
        self.perf.dropped += 1
        self.record('frame', {'times': {'frame_id': frame.id, 'received_ns': frame.received_ns, 'source_ms': frame.nominal_ms},
                              'frame': {'state': reason, 'valid': False}})

    def capture(self):
        source = None
        try:
            source = FrameSource(self.settings, self.video)
            self.source_metadata.update(source.metadata)
            target = time.perf_counter()
            failures = 0
            while not self.stop_flag.is_set():
                if self.video and self.stop_flag.wait(max(0, target - time.perf_counter())):
                    break
                frame = source.read(loop=bool(self.video))
                if frame is None:
                    failures += 1
                    if self.video is None and failures < 5:
                        if self.stop_flag.wait(.05):
                            break
                        continue
                    raise RuntimeError('Se interrumpió la recepción de fotogramas')
                failures = 0
                if self.stop_flag.is_set():
                    self.publish_drop(frame, 'stopped')
                    break
                if frame.id == 0:
                    height, width = frame.pixels.shape[:2]
                    self.source_metadata.update(width=width, height=height, driver_fps=source.driver_fps)
                if self.video is None:
                    if frame.id < 12:
                        self.camera_warning = 'Imagen oscura. Compruebe la tapa y la luz.' if frame.pixels.max() <= 8 else None
                    self.camera_ready.set()
                target = max(target + 1/source.fps, time.perf_counter())
                self.perf.capture.append(frame.received_ns)
                if not self.tracking_enabled.is_set():
                    self.preview_frame = frame
                    continue
                try:
                    self.samples.put_nowait(frame)
                except Full:
                    try:
                        self.publish_drop(self.samples.get_nowait(), 'superseded')
                    except Empty:
                        pass
                    self.samples.put_nowait(frame)
        except Exception as error:
            self.error = str(error)
            self.stop_flag.set()
            if self.video is None:
                self.record('frame', {'times': {'frame_id': source.index if source else 0},
                                      'frame': {'state': 'capture_error', 'tracking_event': 'lost', 'valid': False}})
                self.last = None
                self.preview_frame = None
        finally:
            if source:
                source.close()

    def callback(self, result, _image, timestamp):
        self.latest_result = (timestamp, result, time.perf_counter_ns())
        self.received.set()

    def inference(self):
        tracker = None
        previous_stamp = -1
        next_submit_s = 0.0
        try:
            mode = 'VIDEO' if self.video else 'LIVE_STREAM'
            if self.video is None:
                while not (self.tracking_enabled.is_set() and self.camera_ready.is_set()):
                    if self.stop_flag.wait(.05):
                        return
            tracker = HandTracker(self.settings['tracking'], mode, self.callback if mode == 'LIVE_STREAM' else None)
            while not self.stop_flag.is_set():
                rate = self.settings.get('inference_fps_limit', 0)
                if rate > 0 and self.stop_flag.wait(max(0, next_submit_s-time.perf_counter())):
                    break
                try:
                    frame = self.samples.get(timeout=.1)
                except Empty:
                    with self.guard:
                        self.calibration.update(None, time.perf_counter_ns())
                    continue
                now = time.perf_counter_ns()
                if rate > 0:
                    next_submit_s = time.perf_counter() + 1/rate
                stamp = max(previous_stamp+1, round(frame.nominal_ms) if self.video else frame.received_ns//1_000_000)
                previous_stamp = stamp
                if self.video:
                    result = tracker.video(frame.pixels, stamp)
                    result_ns = time.perf_counter_ns()
                else:
                    self.received.clear()
                    tracker.submit(frame.pixels, stamp)
                    if not self.received.wait(2):
                        self.publish_drop(frame, 'inference_timeout')
                        raise RuntimeError('MediaPipe no devolvió el fotograma enviado')
                    received_id, result, result_ns = self.latest_result
                    if received_id != stamp:
                        raise RuntimeError('Resultado fuera de secuencia')
                    if self.stop_flag.is_set():
                        self.publish_drop(frame, 'stopped')
                        break
                seen = observation(result, self.settings['target_hand'])
                self.process(frame, seen, now, stamp, result_ns)
        except Exception as error:
            self.error = str(error)
            self.stop_flag.set()
        finally:
            if tracker:
                tracker.close()
            try:
                self.publish_drop(self.samples.get_nowait(), 'stopped')
            except Empty:
                pass

    def process(self, frame, seen, start_ns, stamp, result_ns):
        self.perf.result.append(result_ns)
        self.perf.latencies.append((result_ns - start_ns)/1e6)
        features = width = None
        if seen['tracking'] == 'tracked':
            try:
                features, width = describe(seen['world'])
            except ValueError:
                seen['tracking'] = 'degenerate'
        current_valid = features is not None
        event = None
        if current_valid != self.previous_valid:
            event = 'recovered' if current_valid else 'lost'
            if current_valid:
                self.perf.recoveries += 1
            else:
                self.perf.losses += 1
            self.previous_valid = current_valid
        with self.guard:
            previous = self.calibration.result
            self.calibration.update(features, result_ns)
            calibration = self.calibration.result
            if self.recorder and calibration and calibration is not previous:
                self.recorder.send('calibration', calibration.json())
            raw = calibration.normalize(features) if calibration and current_valid else None
            smooth = self.filter.update(raw, result_ns)
        clip = lambda value: min(100, max(0, value))
        clipped = {k: clip(v) for k, v in raw.items()} if raw else None
        filtered = {k: clip(v) for k, v in smooth.items()} if smooth else None
        selected = filtered if self.filter.mode == 'ema' else clipped
        motors, difference = project(clipped, self.settings['ring_weight'])
        displayed_motors, _ = project(selected, self.settings['ring_weight'])
        calibration_id = calibration.id if calibration else None
        times = {'frame_id': frame.id, 'received_ns': frame.received_ns, 'submitted_ns': start_ns,
                 'result_ns': result_ns, 'source_ms': frame.nominal_ms, 'task_ms': stamp}
        packet = {
            'times': times, 'image': seen['image'], 'world': seen['world'],
            'frame': {'state': seen['tracking'], 'handedness': seen['handedness'], 'handedness_score': seen['score'],
                      'tracking_event': event, 'valid': clipped is not None, 'calibration_id': calibration_id,
                      'palm_width_estimated': width},
            'dof': dict(zip(MOTORS, motors or [None]*4)) | dict(ring_pct=clipped['ring'] if clipped else None,
                pinky_pct=clipped['pinky'] if clipped else None, ring_pinky_difference=difference, valid=clipped is not None),
            'digits': {},
        }
        for digit in DIGITS:
            indicator = calibration.references[digit]['indicator'] if calibration else None
            packet['digits'][digit] = dict(indicator_name=indicator,
                raw_indicator=features[digit][indicator] if indicator and features else None,
                raw_pct=raw[digit] if raw else None, clipped_pct=clipped[digit] if clipped else None,
                filtered_pct=filtered[digit] if filtered else None, valid=raw is not None, calibration_id=calibration_id,
                descriptors_json=json.dumps(features[digit], separators=(',', ':')) if features else None)
        self.record('frame', packet)
        output = {'timestamp_ns': result_ns, 'frame_id': frame.id, 'valid': clipped is not None,
                  'calibration_id': calibration_id, 'finger_openings': clipped, 'virtual_dof': motors,
                  'ring_pinky_difference': difference}
        self.last = (frame.pixels, seen, selected, displayed_motors, output)
