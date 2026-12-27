"""Bounded asynchronous CSV writer. Packets contain no encoded images."""

import csv
import json
from datetime import datetime, timezone
from importlib.metadata import version
from queue import Empty, Full, Queue
import threading
import time
from uuid import uuid4

from .config import MODEL_SHA
from .virtual_dof import MOTORS


TIME_FIELDS = ('frame_id', 'received_ns', 'submitted_ns', 'result_ns', 'persisted_ns')
METRICS = ('capture_fps', 'inference_fps', 'display_fps', 'p50_ms', 'p95_ms', 'p99_ms',
           'dropped', 'losses', 'recoveries', 'cpu_pct', 'rss_bytes')


class Recorder:
    def __init__(self, parent, settings, source):
        token = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid4().hex[:8]
        self.path = parent / ('test_session_' + token)
        self.path.mkdir(parents=True)
        self.metadata = {'schema': 'hand_tracking_lab_v1', 'clock': 'perf_counter_ns', 'model_sha256': MODEL_SHA,
                         'source': source, 'settings': settings, 'motor_order': MOTORS,
                         'started_utc': datetime.now(timezone.utc).isoformat(),
                         'versions': {n: version(n) for n in ('mediapipe', 'numpy', 'opencv-contrib-python', 'psutil')}}
        self.settings = settings
        self.queue = Queue(maxsize=256)
        self.done = threading.Event()
        self.overflow = 0
        self.error = None
        self.calibrations = {}
        self.metadata_file()
        self.thread = threading.Thread(target=self.write, name='lab-csv', daemon=True)
        self.thread.start()

    def metadata_file(self):
        (self.path/'metadata.json').write_text(json.dumps(self.metadata, indent=2), encoding='utf8')

    def send(self, kind, payload):
        if self.done.is_set() or self.error:
            return
        try:
            self.queue.put_nowait((kind, payload))
        except Full:
            self.overflow += 1

    def stop(self):
        self.done.set()

    def write(self):
        from contextlib import ExitStack
        try:
            with ExitStack() as stack:
                schema = {
                    'frames': (*TIME_FIELDS, 'source_ms', 'task_ms', 'state', 'handedness', 'handedness_score',
                               'tracking_event', 'valid', 'calibration_id', 'palm_width_estimated'),
                    'landmarks': ('frame_id', 'id', 'x_image', 'y_image', 'z_image', 'x_world', 'y_world', 'z_world'),
                    'finger_kinematics': ('frame_id', 'digit', 'indicator_name', 'raw_indicator', 'raw_pct', 'clipped_pct',
                                          'filtered_pct', 'valid', 'calibration_id', 'descriptors_json'),
                    'virtual_dof': ('frame_id', *MOTORS, 'ring_pct', 'pinky_pct', 'ring_pinky_difference', 'valid'),
                    'performance': ('frame_id', 'ui_update_ns', 'persisted_ns', *METRICS),
                }
                writers = {}
                for name, fields in schema.items():
                    handle = stack.enter_context((self.path/(name+'.csv')).open('w', newline='', encoding='utf8'))
                    writers[name] = csv.DictWriter(handle, fields)
                    writers[name].writeheader()
                while not self.done.is_set() or not self.queue.empty():
                    try:
                        kind, packet = self.queue.get(timeout=.1)
                    except Empty:
                        continue
                    if kind == 'frame':
                        self.write_frame(writers, packet)
                    elif kind == 'calibration':
                        self.calibrations[packet['id']] = packet
                    else:
                        writers['performance'].writerow(packet | {'persisted_ns': time.perf_counter_ns()})
        except Exception as error:
            self.error = str(error)
        finally:
            (self.path/'calibration.json').write_text(json.dumps(self.calibrations, indent=2), encoding='utf8')
            self.metadata.update(finished_utc=datetime.now(timezone.utc).isoformat(), writer_overflow=self.overflow,
                                 writer_error=self.error)
            self.metadata_file()

    @staticmethod
    def write_frame(w, packet):
        w['frames'].writerow(packet['times'] | packet['frame'] | {'persisted_ns': time.perf_counter_ns()})
        frame_id = packet['times']['frame_id']
        for n, point in enumerate(packet.get('image', [])):
            world = packet['world'][n] if n < len(packet['world']) else (None, None, None)
            w['landmarks'].writerow(dict(zip(('frame_id', 'id', 'x_image', 'y_image', 'z_image', 'x_world', 'y_world', 'z_world'),
                                             (frame_id, n, *point, *world))))
        for digit, entry in packet.get('digits', {}).items():
            w['finger_kinematics'].writerow({'frame_id': frame_id, 'digit': digit, **entry})
        if 'dof' in packet:
            w['virtual_dof'].writerow({'frame_id': frame_id, **packet['dof']})
