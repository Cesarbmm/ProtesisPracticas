import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / 'models' / 'hand_landmarker.task'
MODEL_SHA = 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'


def load_config(path=ROOT / 'config' / 'tracking_config.json'):
    with Path(path).open(encoding='utf8') as file:
        return json.load(file)


def model_path():
    with MODEL.open('rb') as file:
        digest = hashlib.file_digest(file, 'sha256').hexdigest()
    if digest != MODEL_SHA:
        raise ValueError('El modelo local no coincide con la versión oficial 1')
    return str(MODEL)
