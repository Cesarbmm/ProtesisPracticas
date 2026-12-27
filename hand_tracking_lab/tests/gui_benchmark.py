"""Exercise the real Tk controls and obtain a paced application load."""

import argparse
import json
from pathlib import Path
import subprocess
import tkinter as tk
import time

import numpy as np

from src.config import load_config
from src.ui import LabWindow


def run(video, out, seconds, peer_ready=None, calibrate=False, capture=None):
    root = tk.Tk()
    app = LabWindow(root, load_config(), video, out.parent / 'records')
    if capture:
        root.geometry('1100x740+60+55')
        root.attributes('-topmost', True)
    app.start()
    updates = []
    sampled = []
    phase = -1
    started = None
    final = {}

    def tick():
        nonlocal started, phase
        session = app.session
        if session.error:
            final['error'] = session.error
            app.close()
            return
        if session.last is not None and started is None:
            app.start_record()
            started = time.perf_counter()
            if peer_ready:
                peer_ready.touch()
        if started is not None:
            current = time.perf_counter()
            if calibrate:
                frame = session.last[-1]['frame_id']
                desired = frame // 115
                if desired != phase and 0 <= desired < 6 and frame % 115 >= 14:
                    app.calibrate()
                    phase = desired
            updates.append(current)
            latest = session.last[-1]
            if latest['valid']:
                sampled.append(latest['virtual_dof'])
                if capture and 'capture' not in final and np.median(list(latest['finger_openings'].values())) >= 55:
                    from PIL import ImageGrab
                    app.present(session.last)
                    root.update_idletasks()
                    x, y = root.winfo_rootx(), root.winfo_rooty()
                    screen = ImageGrab.grab()
                    sx = screen.width / root.winfo_screenwidth()
                    sy = screen.height / root.winfo_screenheight()
                    screen.crop((round(x*sx), round(y*sy), round((x+root.winfo_width())*sx),
                                 round((y+root.winfo_height())*sy))).save(capture)
                    final['capture'] = capture.name
            if current-started >= seconds:
                final.update(session.perf.status())
                final.update(elapsed_s=current-started, calibrated=session.calibration.result is not None,
                             valid_ui_observations=len(sampled), frame_id=latest['frame_id'],
                             max_tick_interval_ms=max(np.diff(updates), default=0)*1000)
                if session.calibration.result:
                    final['calibration'] = session.calibration.result.json()
                try:
                    sample = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used',
                                             '--format=csv,noheader,nounits'], capture_output=True, text=True,
                                            timeout=2, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                    final['nvidia_system_snapshot'] = sample.stdout.strip() if sample.returncode == 0 else None
                except (OSError, subprocess.TimeoutExpired):
                    final['nvidia_system_snapshot'] = None
                app.close()
                return
        root.after(40, tick)

    root.after(round((seconds+20)*1000), lambda: (final.update(error='timeout'), app.close()))
    root.after(40, tick)
    root.mainloop()
    assert not app.session.running
    out.parent.mkdir(parents=True, exist_ok=True)
    if app.last_record:
        final['record'] = app.last_record.path.name
    out.write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding='utf8')
    if final.get('error'):
        raise RuntimeError(final['error'])
    if calibrate and not (final['calibrated'] and final['valid_ui_observations'] > 0 and final.get('record')):
        raise AssertionError('La calibración o el registro GUI no completaron su recorrido')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--video', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=float, required=True)
    parser.add_argument('--peer-ready', type=Path)
    parser.add_argument('--calibrate', action='store_true')
    parser.add_argument('--capture', type=Path)
    args = parser.parse_args()
    run(args.video, args.out, args.seconds, args.peer_ready, args.calibrate, args.capture)


if __name__ == '__main__':
    main()
