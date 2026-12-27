"""Exercise the real webcam in Tk. Reports metadata, never camera pixels."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import tkinter as tk

from src.config import load_config
from src.ui import LabWindow


def validate(name):
    root = tk.Tk()
    results = {}

    def wait_for(condition, stage, timeout=16):
        deadline = time.perf_counter()+timeout
        while time.perf_counter() < deadline:
            root.update()
            if condition():
                return
            time.sleep(.02)
        details = app.session.error if app.session else app.camera_controls.detail.get()
        raise RuntimeError(f'{stage}: {details}')

    with TemporaryDirectory(prefix='hand_camera_gui_') as temp:
        app = LabWindow(root, load_config(), data=temp)
        controls = app.camera_controls
        try:
            wait_for(lambda: not controls.scanning, 'inventario')
            first = [label for label in controls.devices if name.casefold() in label.casefold()]
            if len(first) != 1:
                raise RuntimeError('Nombre de cámara no inequívoco: ' + str(first))
            controls.device.set(first[0])
            selected = controls.devices[first[0]]
            wanted = selected['identity']
            controls.refresh()
            wait_for(lambda: not controls.scanning, 'actualizar inventario')
            assert controls.devices[controls.device.get()]['identity'] == wanted
            results['inventory_refresh'] = True
            results['device'] = selected['name']

            controls.backend.set('DirectShow')
            app.start()
            assert app.session is None
            app.probe_camera()
            dshow = app.session
            wait_for(lambda: app.last_preview >= 4 and app.canvas.find_all(), 'vista previa DirectShow')
            assert not dshow.tracking_enabled.is_set() and not dshow.perf.result
            assert dshow.source_metadata['device_identity'] == wanted
            results['dshow_preview'] = dshow.source_metadata | {'frames_seen': app.last_preview+1}
            app.start()
            wait_for(lambda: app.last_frame >= 0 and len(dshow.perf.result) >= 4, 'inferencia sobre la captura activa')
            assert app.session is dshow
            results['live_stream'] = {'capture_reused': True, 'results': len(dshow.perf.result), 'last_state': dshow.last[1]['tracking']}

            controls.backend.set('Media Foundation')
            controls.selection_changed()
            wait_for(lambda: app.session is not dshow and app.last_preview >= 4, 'cambiar backend')
            assert not dshow.running
            mf = app.session
            assert mf.source_metadata['backend_actual'] == 'MSMF' and mf.source_metadata['device_identity'] == wanted
            assert not mf.perf.result and mf.calibration.result is None
            results['msmf_preview'] = mf.source_metadata | {'frames_seen': app.last_preview+1}
            controls.save()
            persisted = json.loads((Path(temp)/'camera_preferences.json').read_text(encoding='utf8'))
            assert persisted['identity'] == wanted and persisted['backend'] == 'MSMF'
            results['saved_identity'] = wanted

            app.stop()
            wait_for(lambda: not mf.running, 'detener Media Foundation')
            app.probe_camera()
            wait_for(lambda: app.last_preview >= 4, 'reiniciar Media Foundation')
            assert app.session is not mf
            second_mf = app.session
            app.close()
            root.after(12000, root.quit)
            root.mainloop()
            assert not second_mf.running
            results['released_after_restart_and_close'] = True
        finally:
            if app.session:
                app.session.stop()
            try:
                root.destroy()
            except tk.TclError:
                pass
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--name', default='ASUS FHD webcam')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    data = validate(args.name)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({key: value for key, value in data.items() if key not in ('dshow_preview', 'msmf_preview')}, indent=2))


if __name__ == '__main__':
    main()
