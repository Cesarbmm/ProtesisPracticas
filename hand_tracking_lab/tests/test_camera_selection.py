import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np

from src.camera import Frame
from src.camera_preferences import load, save
from src.config import load_config
from src.pipeline import Session
from src.windows_cameras import instance_key, routes_for


KEY = r'usb\vid_1234&pid_5678&mi_00\abc'


class CameraSelectionTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {'devices': [dict(identity=KEY, bindings=[dict(backend='DSHOW', index=3, id='d'),
                                                                   dict(backend='MSMF', index=0, id='m')])]}

    def test_windows_interface_classes_share_pnp_instance(self):
        dshow = r'@device:pnp:\\?\usb#vid_1234&pid_5678&mi_00#abc#{00000000-0000-0000-0000-000000000000}\global'
        msmf = r'\\?\USB#VID_1234&PID_5678&MI_00#ABC#{11111111-1111-1111-1111-111111111111}\global'
        self.assertEqual(instance_key(dshow), KEY)
        self.assertEqual(instance_key(msmf), KEY)
        self.assertIsNone(instance_key('virtual capture'))

    def test_backend_order_is_resolved_by_identity_not_old_index(self):
        routes = routes_for({'identity': KEY, 'backend': 'Automatic'}, 9, self.inventory)
        self.assertEqual([(item['backend'], item['index']) for item in routes], [('DSHOW', 3), ('MSMF', 0)])
        self.assertEqual(routes_for({'identity': KEY, 'backend': 'MSMF'}, 9, self.inventory)[0]['index'], 0)

    def test_missing_or_ambiguous_identity_cannot_open_another_camera(self):
        with self.assertRaises(RuntimeError):
            routes_for({'identity': 'missing'}, 0, self.inventory)
        self.inventory['devices'][0]['bindings'].append({'backend': 'DSHOW', 'index': 5})
        with self.assertRaises(RuntimeError):
            routes_for({'identity': KEY, 'backend': 'DSHOW'}, 3, self.inventory)

    def test_advanced_index_has_no_confirmed_identity(self):
        route, = routes_for({'backend': 'Automatic'}, 7, self.inventory)
        self.assertEqual((route['backend'], route['index'], route['id']), ('ANY', 7, None))

    def test_local_preferences_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'data'/'camera_preferences.json'
            self.assertEqual(load(path), {})
            wanted = dict(identity=KEY, name='Cámara USB', backend='MSMF', format='YUY2', mirror=True,
                          capture_settings={'width': 640, 'height': 480, 'fps': 30})
            save(path, wanted)
            self.assertEqual(load(path), wanted)
            self.assertEqual(json.loads(path.read_text(encoding='utf8'))['name'], wanted['name'])
            self.assertFalse(path.with_suffix('.partial').exists())

    def test_read_failure_invalidates_capture_and_releases(self):
        class Camera:
            metadata, fps, driver_fps, index, closed = {}, 30, 30, 0, False

            def read(self, loop=False):
                if self.index >= 2:
                    return None
                frame = Frame(self.index, time.perf_counter_ns(), np.full((20, 20, 3), 125, np.uint8))
                self.index += 1
                return frame

            def close(self):
                self.closed = True

        capture = Camera()
        recorded = []
        session = Session(load_config(), preview=True)
        session.record = lambda kind, payload: recorded.append((kind, payload))
        with patch('src.pipeline.FrameSource', return_value=capture), patch('src.pipeline.HandTracker') as tracker:
            session.start()
            session.capture_thread.join(4)
            session.worker.join(4)
            tracker.assert_not_called()
        self.assertTrue(capture.closed)
        self.assertFalse(session.running)
        self.assertIsNone(session.preview_frame)
        self.assertIn('interrumpió', session.error)
        self.assertEqual(recorded[-1][1]['frame'], {'state': 'capture_error', 'tracking_event': 'lost', 'valid': False})
        self.assertNotIn('received_ns', recorded[-1][1]['times'])
