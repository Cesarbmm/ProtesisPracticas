"""OpenCV capture and prerecorded source with explicit timing origins."""

import time
from dataclasses import dataclass
import math

import cv2

from .windows_cameras import discover, enumerate_backend, routes_for


BACKENDS = {'DSHOW': cv2.CAP_DSHOW, 'MSMF': cv2.CAP_MSMF, 'ANY': cv2.CAP_ANY}


def capture_format(capture):
    reported = capture.get(cv2.CAP_PROP_FOURCC)
    if not math.isfinite(reported):
        return None
    value = int(reported)
    result = ''.join(chr((value >> (8 * i)) & 255) for i in range(4))
    return result if result.isascii() and result.isprintable() else None


def configure(capture, settings):
    result = {}
    if settings.get('format'):
        value = cv2.VideoWriter_fourcc(*settings['format'])
        result['format'] = capture.set(cv2.CAP_PROP_FOURCC, value)
    for name, prop in (('width', cv2.CAP_PROP_FRAME_WIDTH), ('height', cv2.CAP_PROP_FRAME_HEIGHT),
                       ('fps', cv2.CAP_PROP_FPS)):
        if settings.get(name):
            result[name] = capture.set(prop, settings[name])
    return result


def usable(ok, frame):
    return bool(ok and frame is not None and frame.size and frame.ndim == 3 and frame.shape[2] == 3)


@dataclass(frozen=True)
class Frame:
    id: int
    received_ns: int
    pixels: object
    nominal_ms: float | None = None


class FrameSource:
    def __init__(self, settings, video=None):
        self.video = video
        self.first_frame = None
        self.metadata = {'kind': 'video' if video is not None else 'camera'}
        if video is None:
            self.capture = self.open_camera(settings)
        else:
            self.capture = cv2.VideoCapture(str(video))
        if not self.capture.isOpened():
            self.capture.release()
            raise RuntimeError('No se pudo abrir la cámara o el video')
        self.metadata['backend_actual'] = self.capture.getBackendName()
        fps = self.capture.get(cv2.CAP_PROP_FPS)
        self.driver_fps = fps if math.isfinite(fps) and fps > 0 else None
        self.fps = self.driver_fps or settings.get('fps') or 30
        self.index = 0

    def open_camera(self, settings):
        selection = settings.get('camera_selection', {'backend': 'DSHOW'})
        inventory = discover(include_pnp=False) if selection.get('identity') else {'devices': []}
        routes = routes_for(selection, settings['camera'], inventory)
        errors = []
        for route in routes:
            requested = {key: settings.get(key) for key in ('width', 'height', 'fps')}
            requested['format'] = selection.get('format')
            profiles = [requested] if any(requested.values()) else []
            profiles.append({})
            for profile in profiles:
                stage = route['backend'] + ' ' + str(route['index'])
                try:
                    capture = cv2.VideoCapture(int(route['index']), BACKENDS[route['backend']])
                except cv2.error as error:
                    errors.append(f'{stage}: {error}')
                    break
                keep = False
                try:
                    if not capture.isOpened():
                        errors.append(stage + ': no abrió')
                        break
                    applied = configure(capture, profile)
                    received = time.perf_counter_ns()
                    for _ in range(4):
                        ok, frame = capture.read()
                        received = time.perf_counter_ns()
                        if usable(ok, frame):
                            break
                    else:
                        errors.append(stage + ': sin fotogramas en el perfil ' + str(profile or 'nativo'))
                        continue
                    if route['id']:
                        current = enumerate_backend(route['backend'])
                        if not any(device['index'] == route['index'] and device['id'] == route['id'] for device in current):
                            raise RuntimeError('Cambió el orden de los dispositivos durante la apertura. Actualice cámaras.')
                    self.first_frame = (frame, received)
                    self.metadata.update(camera=route['index'], name=route['name'], device_id=route['id'],
                                         device_identity=selection.get('identity'), backend_requested=selection.get('backend'),
                                         requested_profile=requested, negotiated_format=capture_format(capture),
                                         native_profile_fallback=not profile and any(requested.values()),
                                         property_set_results=applied, opening_attempts=errors)
                    keep = True
                    return capture
                except cv2.error as error:
                    errors.append(f'{stage}: {error}')
                finally:
                    if not keep:
                        capture.release()
        raise RuntimeError('No se pudo obtener imagen de la cámara. ' + ' | '.join(errors))

    def read(self, loop=False):
        if self.first_frame is not None:
            pixels, received = self.first_frame
            self.first_frame = None
            ok = True
        else:
            ok, pixels = self.capture.read()
            received = time.perf_counter_ns()
        if not ok and self.video is not None and loop:
            self.capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, pixels = self.capture.read()
            received = time.perf_counter_ns()
        if not usable(ok, pixels):
            return None
        timestamp = self.index * 1000 / self.fps if self.video is not None else None
        frame = Frame(self.index, received, pixels, timestamp)
        self.index += 1
        return frame

    def close(self):
        self.capture.release()
