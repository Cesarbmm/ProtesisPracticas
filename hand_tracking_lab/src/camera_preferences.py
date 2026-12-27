"""Local camera preferences, separate from project defaults and calibrations."""

import json


PROFILES = {
    'Configuración actual': None,
    'Nativo': {'width': 0, 'height': 0, 'fps': 0, 'inference_fps_limit': 0},
    'Independiente · 640×480 · 30': {'width': 640, 'height': 480, 'fps': 30, 'inference_fps_limit': 0},
    'Coexistencia · 480×360 · 20': {'width': 480, 'height': 360, 'fps': 20, 'inference_fps_limit': 20},
    '640×480 · 20': {'width': 640, 'height': 480, 'fps': 20, 'inference_fps_limit': 20},
    '1280×720 · 30': {'width': 1280, 'height': 720, 'fps': 30, 'inference_fps_limit': 0},
}

BACKEND_LABELS = {'Automático': 'Automatic', 'DirectShow': 'DSHOW', 'Media Foundation': 'MSMF'}
ADVANCED = 'Índice avanzado'


def load(path):
    if not path.is_file():
        return {}
    value = json.loads(path.read_text(encoding='utf8'))
    if not isinstance(value, dict):
        raise ValueError('Preferencias de cámara inválidas')
    return value


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.partial')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    temporary.replace(path)
