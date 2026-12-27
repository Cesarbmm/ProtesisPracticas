"""Prepare disposable replay files from Google's public test images."""

from pathlib import Path
import sys
from urllib.request import urlopen

import cv2
import numpy as np

from src.config import load_config
from src.hand_tracker import HandTracker, observation


def main(destination):
    p = Path(destination)
    p.mkdir(parents=True, exist_ok=True)
    tracker = HandTracker(load_config()['tracking'], 'IMAGE')
    endpoints = {}
    try:
        for posture, name in (('open', 'right_hands.jpg'), ('closed', 'fist.jpg')):
            with urlopen('https://storage.googleapis.com/mediapipe-assets/'+name, timeout=20) as response:
                image = cv2.imdecode(np.frombuffer(response.read(), dtype=np.uint8), cv2.IMREAD_COLOR)
            if posture == 'open':
                image = image[:, 355:]
            height, width = image.shape[:2]
            scale = min(390/height, 490/width)
            image = cv2.resize(image, (round(width*scale), round(height*scale)))
            height, width = image.shape[:2]
            frame = np.full((480, 640, 3), 217, dtype=np.uint8)
            top, left = (480-height)//2, (640-width)//2
            frame[top:top+height, left:left+width] = image
            if observation(tracker.engine.detect(tracker.image(frame)))['tracking'] == 'wrong_hand':
                frame = cv2.flip(frame, 1)
            if observation(tracker.engine.detect(tracker.image(frame)))['tracking'] != 'tracked':
                raise RuntimeError(f'Fixture {name} sin mano derecha detectable')
            cv2.imwrite(str(p/(posture+'.png')), frame)
            endpoints[posture] = frame
    finally:
        tracker.close()
    blank = np.full((480, 640, 3), 217, dtype=np.uint8)
    alternating = [endpoints[k] for k in ('open', 'closed')]*3
    for name, segments in {'fist': [(endpoints['closed'], 90)],
                           'alternating': [(frame, 115) for frame in alternating] + [(blank, 40), (endpoints['open'], 50)]}.items():
        writer = cv2.VideoWriter(str(p/(name+'.mp4')), cv2.VideoWriter_fourcc(*'mp4v'), 30, (640, 480))
        if not writer.isOpened():
            raise RuntimeError('El codificador MP4 de prueba no está disponible')
        try:
            for frame, count in segments:
                for _ in range(count):
                    writer.write(frame)
        finally:
            writer.release()


if __name__ == '__main__':
    main(sys.argv[1])
