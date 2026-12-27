"""Bounded Windows camera probes. Saves statistics and never stores pixels."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.windows_cameras import discover, identity


PROFILES = ({}, {'width': 640, 'height': 480, 'fps': 30},
            {'width': 640, 'height': 480, 'fps': 20}, {'width': 1280, 'height': 720, 'fps': 30})


def probe(backend, index, profile):
    import cv2
    from src.camera import BACKENDS, capture_format, configure, usable

    start = time.perf_counter()
    camera = cv2.VideoCapture(index, BACKENDS[backend])
    result = dict(opened=camera.isOpened(), open_s=time.perf_counter()-start, valid_frames=0)
    try:
        if not result['opened']:
            return result | {'status': 'open_failed'}
        result['actual_backend'] = camera.getBackendName()
        result['property_set_results'] = configure(camera, profile)
        signatures, times, means, maxima = [], [], [], []
        consecutive = maximum_failures = empty_frames = read_failures = 0
        first = None
        for _ in range(18):
            ok, frame = camera.read()
            now = time.perf_counter()
            if usable(ok, frame):
                if first is None:
                    first = {'seconds': now-start, 'shape': list(frame.shape), 'dtype': str(frame.dtype)}
                consecutive = 0
                times.append(now)
                sample = frame[::8, ::8].copy()
                signatures.append(zlib.crc32(sample))
                means.append(float(sample.mean()))
                maxima.append(int(frame.max()))
            else:
                consecutive += 1
                maximum_failures = max(maximum_failures, consecutive)
                empty_frames += int(bool(ok))
                read_failures += int(not ok)
                if consecutive >= 6:
                    break
        flags = []
        if maxima and max(maxima) <= 8:
            flags.append('black_or_dark_scene')
        if len(signatures) >= 10 and len(set(signatures)) == 1:
            flags.append('identical_sampled_frames')
        fps = camera.get(cv2.CAP_PROP_FPS)
        result.update(status='frames_received' if len(times) >= 3 else 'insufficient_frames',
                      first_frame=first, valid_frames=len(times), actual_fps=fps,
                      effective_fps=(len(times)-1)/(times[-1]-times[0]) if len(times)>1 else None,
                      fourcc=capture_format(camera), empty_frames=empty_frames, read_failures=read_failures,
                      max_consecutive_failures=maximum_failures, unique_samples=len(set(signatures)),
                      mean_range=[min(means), max(means)] if means else None, flags=flags)
        if first:
            height, width = first['shape'][:2]
            result['negotiated'] = {'width': width, 'height': height, 'fps': fps}
            result['requested_values_match'] = all(
                abs(result['negotiated'][key] - profile[key]) <= (0.5 if key == 'fps' else 0)
                for key in ('width', 'height', 'fps') if key in profile)
        return result
    finally:
        camera.release()


def child_probe(backend, index, profile, timeout):
    cmd = [sys.executable, '-B', str(Path(__file__).resolve()), '--worker', backend, str(index), json.dumps(profile)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=timeout,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as error:
        stderr = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else error.stderr
        return {'status': 'timeout', 'timeout_s': timeout, 'driver_log': stderr or ''}
    try:
        result = json.loads(proc.stdout)
    except ValueError:
        result = {'status': 'worker_failed', 'exit_code': proc.returncode}
    result['driver_log'] = proc.stderr.strip()
    if '0x800700aa' in proc.stderr.casefold():
        result['driver_condition'] = 'ERROR_BUSY'
    return result


def advertised_modes(executable, inventory, timeout):
    if executable is None:
        return {}
    options = {}
    bindings = [item for item in inventory['native'] if item['backend'] == 'DSHOW' and item['name']]
    for binding in bindings:
        name = binding['name']
        if sum(item['name'] == name for item in bindings) > 1:
            continue
        command = [str(executable), '-hide_banner', '-f', 'dshow', '-list_options', 'true', '-i', 'video='+name]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=timeout,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired) as error:
            options[binding['index']] = {'name': name, 'modes': [], 'error': str(error)}
            continue
        modes = [line.partition('] ')[2].strip() for line in proc.stderr.splitlines()
                 if 'pixel_format=' in line or 'vcodec=' in line]
        modes = list(dict.fromkeys(modes))
        formats = [fourcc for codec, fourcc in (('pixel_format=yuyv422', 'YUY2'), ('vcodec=mjpeg', 'MJPG'))
                   if any(codec in line for line in modes)]
        options[binding['index']] = {'name': name, 'modes': modes, 'formats': formats}
    return options


def diagnose(inventory, timeout, default_only, advertised=None):
    rows = []
    native = inventory['native']
    indices = sorted({binding['index'] for binding in native})
    routes = [(r['backend'], r['index']) for r in native] + [('ANY', i) for i in indices]
    for backend, index in routes:
        observed_formats = set()
        for profile in PROFILES[:1] if default_only else PROFILES:
            row = child_probe(backend, index, profile, timeout)
            observed_formats.add(row.get('fourcc'))
            rows.append(dict(requested_backend=backend, index=index, profile=profile, **row))
        if not default_only:
            if backend == 'DSHOW':
                observed_formats.update((advertised or {}).get(index, {}).get('formats', []))
            for fourcc in sorted(observed_formats & {'MJPG', 'YUY2'}):
                profile = PROFILES[1] | {'format': fourcc}
                row = child_probe(backend, index, profile, timeout)
                rows.append(dict(requested_backend=backend, index=index, profile=profile, **row))
    for row in rows:
        actual = row.get('actual_backend')
        binding = next((item for item in native if actual == item['backend'] and row['index'] == item['index']), None)
        row['identity_by_backend_order'] = identity(binding) if binding else None
    return rows


def report_text(report):
    lines = ['# Diagnóstico de cámaras', '', '## Dispositivos enumerados', '',
             '| Dispositivo | Tipo | Windows | Índices |', '| --- | --- | --- | --- |']
    for device in report['inventory']['devices']:
        bindings = ', '.join(f"{b['backend']} {b['index']}" for b in device['bindings'])
        status = (device['pnp'] or {}).get('Status', 'sin coincidencia PnP')
        lines.append(f"| {device['name']} | {device['kind']} | {status} | {bindings} |")
    if report.get('advertised_dshow'):
        lines.extend(['', '## Modos anunciados por DirectShow', ''])
        for device in report['advertised_dshow'].values():
            modes = ', '.join(device['modes']) or 'sin modos legibles'
            lines.append(f"- {device['name']} · `{modes}`")
    names = {x['identity']: x['name'] for x in report['inventory']['devices']}
    lines.extend(['', '## Aperturas y lectura', '', '| Ruta | Dispositivo según orden nativo | Perfil | Dimensiones / FPS del driver | Fotogramas | Primer fotograma (s) | Resultado |',
                  '| --- | --- | --- | --- | ---: | ---: | --- |'])
    for row in report['probes']:
        config = row['profile']
        profile = f"{config['width']}×{config['height']}@{config['fps']} {config.get('format', '')}" if config else 'Nativo'
        actual = row.get('negotiated', {})
        negotiated = f"{actual['width']}×{actual['height']} / {actual['fps']:.2f}" if actual else '—'
        name = names.get(row['identity_by_backend_order'], '—')
        flags = ', '.join([row['status'], *row.get('flags', [])])
        first = row.get('first_frame')
        first_time = f"{first['seconds']:.3f}" if first else '—'
        lines.append(f"| {row['requested_backend']} {row['index']} | {name} | {profile} | {negotiated} | {row.get('valid_frames', 0)} | {first_time} | {flags} |")
    lines.extend(['', 'Los índices se interpretan en el backend que abrió el dispositivo. Se contrastan con el orden nativo del inventario y el identificador PnP, cuando existe. OpenCV no devuelve el identificador de la fuente abierta y un cambio de dispositivos durante la medición puede alterar el orden.',
                  '', 'La imagen oscura y las muestras idénticas indican condiciones por comprobar. Los fallos de apertura sin código explícito no distinguen un dispositivo ocupado de otros problemas del controlador. Los modos de video son los probados. No se declara una lista exhaustiva de formatos anunciados.'])
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=Path(__file__).resolve().parents[1]/'reports'/'camera_diagnostics')
    parser.add_argument('--timeout', type=float, default=9)
    parser.add_argument('--defaults-only', action='store_true')
    parser.add_argument('--ffmpeg', type=Path, help='FFmpeg opcional para consultar modos nativos DirectShow')
    parser.add_argument('--worker', nargs=3, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        backend, index, profile = args.worker
        print(json.dumps(probe(backend, int(index), json.loads(profile))))
        return
    inventory = discover()
    advertised = advertised_modes(args.ffmpeg, inventory, args.timeout)
    report = dict(utc=datetime.now(timezone.utc).isoformat(), inventory=inventory,
                  advertised_dshow=advertised,
                  probes=diagnose(inventory, args.timeout, args.defaults_only, advertised))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out/'devices.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf8')
    (args.out/'README.md').write_text(report_text(report), encoding='utf8')
    print(args.out)


if __name__ == '__main__':
    main()
