"""MediaPipe Tasks adapter, with one unmirrored input convention."""

import cv2
import mediapipe as mp

from .config import model_path


class HandTracker:
    def __init__(self, settings, mode, callback=None):
        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=model_path(), delegate=mp.tasks.BaseOptions.Delegate.CPU),
            running_mode=getattr(mp.tasks.vision.RunningMode, mode), num_hands=1,
            min_hand_detection_confidence=settings['detection'],
            min_hand_presence_confidence=settings['presence'],
            min_tracking_confidence=settings['tracking'], result_callback=callback,
        )
        self.engine = mp.tasks.vision.HandLandmarker.create_from_options(options)

    @staticmethod
    def image(bgr):
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

    def submit(self, bgr, timestamp_ms):
        self.engine.detect_async(self.image(bgr), timestamp_ms)

    def video(self, bgr, timestamp_ms):
        return self.engine.detect_for_video(self.image(bgr), timestamp_ms)

    def close(self):
        self.engine.close()


def observation(result, target='Right'):
    if not result.hand_landmarks:
        return {'tracking': 'no_hand', 'handedness': None, 'score': None, 'image': [], 'world': []}
    label = result.handedness[0][0] if result.handedness and result.handedness[0] else None
    convert = lambda points: [[float(p.x), float(p.y), float(p.z)] for p in points]
    image = convert(result.hand_landmarks[0])
    world = convert(result.hand_world_landmarks[0]) if result.hand_world_landmarks else []
    handedness = label.category_name if label else None
    state = 'wrong_hand' if handedness != target else ('tracked' if len(world) == len(image) == 21 else 'incomplete')
    return {'tracking': state, 'handedness': handedness, 'score': float(label.score) if label else None,
            'image': image, 'world': world}
