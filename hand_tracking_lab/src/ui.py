"""Institutional Tk desktop instrument. The GUI never owns the camera."""

import copy
from pathlib import Path
from queue import Empty, SimpleQueue
import shutil
import threading
import time
import tkinter as tk
from tkinter import filedialog, ttk

import cv2

from .camera_controls import CameraControls
from .config import ROOT
from .finger_kinematics import CONNECTIONS
from .pipeline import Session
from .recorder import Recorder
from .virtual_dof import DIGITS, MOTORS

SURFACE = '#C9CFD3'
INK = '#142C3B'
BLUE = '#0A3D6B'
TEAL = '#087267'
LIGHT = '#E5ECEF'
DIGIT_LABELS = ('Pulgar', 'Índice', 'Medio', 'Anular', 'Meñique')
MOTOR_LABELS = ('M1 · Meñique y anular', 'M2 · Índice', 'M3 · Pulgar', 'M4 · Medio')
STATES = {'no_hand': 'Sin mano visible', 'wrong_hand': 'Se requiere la mano derecha',
          'incomplete': 'Landmarks incompletos', 'degenerate': 'Marco palmar no válido', 'tracked': 'Mano derecha detectada'}


class LabWindow:
    def __init__(self, root, settings, video=None, data=None):
        self.root = root
        self.settings = settings
        self.video = video
        self.data = Path(data or ROOT/'data')
        self.session = self.recorder = self.last_record = None
        self.last_frame = -1
        self.last_preview = -1
        self.restart_camera = False
        self.image = None
        self.closing = False
        self.export_thread = None
        self.export_messages = SimpleQueue()
        root.title('Hand Tracking Lab · LABIA')
        root.geometry('1180x790')
        root.minsize(940, 710)
        root.configure(background=SURFACE)
        root.protocol('WM_DELETE_WINDOW', self.close)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TFrame', background=SURFACE)
        style.configure('TLabel', background=SURFACE, foreground=INK, font=('Segoe UI', 10))
        style.configure('Title.TLabel', font=('Segoe UI Semibold', 24))
        style.configure('Section.TLabel', font=('Segoe UI Semibold', 13))
        style.configure('TCheckbutton', background=SURFACE, foreground=INK)
        style.configure('TButton', padding=(9, 6), font=('Segoe UI', 10))
        style.configure('Primary.TButton', background=BLUE, foreground='white')
        style.map('Primary.TButton', background=[('active', '#1A5687')])
        style.configure('Finger.Horizontal.TProgressbar', background=BLUE, troughcolor=LIGHT, bordercolor=LIGHT)
        style.configure('Motor.Horizontal.TProgressbar', background=TEAL, troughcolor=LIGHT, bordercolor=LIGHT)

        self.show_image = tk.BooleanVar(value=True)
        self.show_points = tk.BooleanVar(value=True)
        self.mirror = tk.BooleanVar(value=settings['mirror_preview'])
        self.smooth = tk.StringVar(value=settings['filter']['mode'])
        self.tau = tk.StringVar(value=str(settings['filter']['tau_s']))
        self.state = tk.StringVar(value='Video de referencia detenido' if video else 'Cámara detenida')
        self.prompt = tk.StringVar(value='Inicie la fuente para calibrar')
        self.message = tk.StringVar(value='Registro detenido')
        self.difference = tk.StringVar(value='Diferencia anular–meñique   —')
        self.diagnostics = tk.StringVar(value='Captura   —   ·   Inferencia   —   ·   Visualización   —')
        self.values = {}

        shell = ttk.Frame(root, padding=(22, 18)); shell.pack(fill='both', expand=True)
        header = ttk.Frame(shell); header.pack(fill='x', pady=(0, 15))
        logo = ROOT.parent/'EMG_Prosthesis_TD3/matlab_code/acquisition_v2/resources/LABIA.png'
        if logo.is_file():
            original = tk.PhotoImage(file=logo)
            step = max(1, round(original.width()/115))
            self.logo = original.subsample(step)
            ttk.Label(header, image=self.logo).pack(side='left', padx=(0, 14))
        title = ttk.Frame(header); title.pack(side='left')
        ttk.Label(title, text='Hand Tracking Lab', style='Title.TLabel').pack(anchor='w')
        ttk.Label(title, text='Laboratorio de Inteligencia Artificial · Escuela Politécnica Nacional').pack(anchor='w')

        self.camera_controls = (None if video else CameraControls(shell, settings, self.data/'camera_preferences.json',
                                                                self.mirror, self.change_camera))
        toolbar = ttk.Frame(shell); toolbar.pack(fill='x', pady=(0, 12))
        self.probe_button = self.button(toolbar, 'Probar cámara', self.probe_camera, True) if not video else None
        self.start_button = self.button(toolbar, 'Iniciar video' if video else 'Iniciar seguimiento', self.start, True)
        self.stop_button = self.button(toolbar, 'Detener', self.stop)
        for text, variable in (('Imagen', self.show_image), ('Landmarks', self.show_points), ('Espejo', self.mirror)):
            ttk.Checkbutton(toolbar, text=text, variable=variable).pack(side='left', padx=(8, 0))
        ttk.Label(toolbar, textvariable=self.state, style='Section.TLabel').pack(side='right')

        content = ttk.Frame(shell); content.pack(fill='both', expand=True)
        content.columnconfigure(0, weight=5); content.columnconfigure(1, weight=3)
        content.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(content, bg='#172833', highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky='nsew', padx=(0, 18))
        panel = ttk.Frame(content); panel.grid(row=0, column=1, sticky='nsew')
        panel.columnconfigure(0, weight=1)
        self.meters(panel, 'Apertura por dedo', DIGITS, DIGIT_LABELS, 0, 'Finger')
        self.meters(panel, 'Grados de libertad virtuales', MOTORS, MOTOR_LABELS, 6, 'Motor')
        ttk.Label(panel, textvariable=self.difference).grid(row=11, column=0, sticky='w', pady=(9, 4))
        ttk.Label(panel, textvariable=self.prompt, wraplength=335, style='Section.TLabel').grid(row=12, column=0, sticky='w', pady=(7, 2))
        calibration = ttk.Frame(panel); calibration.grid(row=13, column=0, sticky='w')
        self.calibrate_button = self.button(calibration, 'Capturar postura', self.calibrate, True)
        self.reset_button = self.button(calibration, 'Restablecer', self.reset)
        filtering = ttk.Frame(panel); filtering.grid(row=14, column=0, sticky='w', pady=(10, 0))
        ttk.Label(filtering, text='Suavizado').pack(side='left')
        ttk.Combobox(filtering, textvariable=self.smooth, values=('off', 'ema'), state='readonly', width=5).pack(side='left', padx=5)
        ttk.Entry(filtering, textvariable=self.tau, width=6).pack(side='left')
        ttk.Label(filtering, text='s').pack(side='left', padx=3)
        self.button(filtering, 'Aplicar', self.set_filter)

        ttk.Label(shell, textvariable=self.diagnostics, font=('Consolas', 10)).pack(fill='x', pady=(10, 6))
        footer = ttk.Frame(shell); footer.pack(fill='x')
        self.record_button = self.button(footer, 'Iniciar registro', self.start_record, True)
        self.end_button = self.button(footer, 'Detener registro', self.stop_record)
        self.export_button = self.button(footer, 'Exportar resultados', self.export)
        ttk.Label(footer, textvariable=self.message, wraplength=400).pack(side='left', padx=8)
        self.root.after(20, self.refresh)

    @staticmethod
    def button(parent, text, callback, primary=False):
        control = ttk.Button(parent, text=text, command=callback, style='Primary.TButton' if primary else 'TButton')
        control.pack(side='left', padx=(0, 6))
        return control

    def meters(self, parent, title, keys, labels, start, style):
        ttk.Label(parent, text=title, style='Section.TLabel').grid(row=start, column=0, sticky='w', pady=(6, 3))
        for row, (key, label) in enumerate(zip(keys, labels), start+1):
            line = ttk.Frame(parent); line.grid(row=row, column=0, sticky='ew', pady=2)
            line.columnconfigure(1, weight=1)
            ttk.Label(line, text=label, width=23).grid(row=0, column=0, sticky='w')
            bar = ttk.Progressbar(line, maximum=100, style=f'{style}.Horizontal.TProgressbar')
            bar.grid(row=0, column=1, sticky='ew', padx=5)
            value = tk.StringVar(value='—')
            ttk.Label(line, textvariable=value, width=6, anchor='e').grid(row=0, column=2)
            self.values[key] = (bar, value)

    def start(self):
        if self.video is None:
            if self.session and self.session.start_tracking():
                self.last_frame = -1
                self.state.set('Cámara en vivo · iniciando MediaPipe…')
                self.prompt.set('Calibración nueva para esta captura')
            return
        if self.session and self.session.running:
            return
        try:
            settings = copy.deepcopy(self.settings)
            self.last_frame = -1
            self.session = Session(settings, self.video)
            self.session.start()
            self.state.set('Abriendo video de referencia…')
        except (ValueError, RuntimeError) as error:
            self.message.set(str(error))

    def probe_camera(self):
        if self.closing or self.session and self.session.running:
            return
        try:
            settings = copy.deepcopy(self.settings)
            settings.update(self.camera_controls.values())
            self.session = Session(settings, preview=True)
            self.clear()
            self.last_preview = -1
            self.state.set('Abriendo cámara…')
            self.prompt.set('Compruebe la imagen antes de iniciar el seguimiento')
            self.session.start()
        except (ValueError, RuntimeError) as error:
            self.state.set('Cámara sin abrir')
            self.message.set(str(error))

    def change_camera(self):
        if self.recorder:
            self.message.set('Detenga el registro antes de cambiar la cámara o su configuración.')
            return
        if self.session and self.session.running:
            self.restart_camera = True
            self.session.stop()
            self.state.set('Liberando la cámara anterior…')
            self.prompt.set('El cambio de fuente requiere una nueva calibración')
            self.clear()

    def stop(self):
        self.restart_camera = False
        if self.session:
            self.session.stop()
            if self.video is None:
                self.state.set('Liberando cámara…')
                self.clear()

    def calibrate(self):
        if self.session and self.session.running:
            self.session.calibration_action()

    def reset(self):
        if self.session:
            self.session.calibration_action(reset=True)

    def set_filter(self):
        try:
            value = float(self.tau.get())
            if not 0.005 <= value <= 2:
                raise ValueError('Elija un suavizado de 0,005 a 2 s')
            if self.session:
                self.session.set_filter(self.smooth.get(), value)
                if self.recorder:
                    self.recorder.metadata.setdefault('filter_changes', []).append(dict(
                        timestamp_ns=time.perf_counter_ns(), mode=self.smooth.get(), tau_s=value))
            self.settings['filter'].update(mode=self.smooth.get(), tau_s=value)
            self.message.set('Suavizado aplicado')
        except ValueError as error:
            self.message.set(str(error))

    def start_record(self):
        if (not self.session or not self.session.running or self.recorder or
                not self.session.tracking_enabled.is_set() or self.session.last is None):
            return
        try:
            settings = copy.deepcopy(self.session.settings)
            settings['filter'].update(mode=self.session.filter.mode, tau_s=self.session.filter.tau_s)
            self.recorder = Recorder(self.data, settings, dict(self.session.source_metadata))
            self.session.set_recorder(self.recorder)
            self.message.set('Registrando landmarks y métricas')
        except OSError as error:
            self.message.set(str(error))

    def stop_record(self):
        if self.recorder:
            self.last_record, self.recorder = self.recorder, None
            self.session.set_recorder(None)
            self.message.set('Guardando registro…')

    def export(self):
        if not self.last_record or self.last_record.thread.is_alive() or self.export_thread and self.export_thread.is_alive():
            return
        target = filedialog.askdirectory(title='Carpeta para exportar la prueba')
        if target:
            source = self.last_record.path
            destination = Path(target)/source.name

            def copy():
                try:
                    shutil.copytree(source, destination)
                    self.export_messages.put(f'Exportado a {destination}')
                except OSError as error:
                    self.export_messages.put(str(error))

            self.message.set('Exportando…')
            self.export_thread = threading.Thread(target=copy, name='lab-export')
            self.export_thread.start()

    def close(self):
        self.closing = True
        self.stop()

    def refresh(self):
        running = bool(self.session and self.session.running)
        if not running and self.recorder:
            self.stop_record()
        saving = bool(self.last_record and self.last_record.thread.is_alive())
        exporting = bool(self.export_thread and self.export_thread.is_alive())
        try:
            self.message.set(self.export_messages.get_nowait())
        except Empty:
            pass
        if self.closing and not running and not saving and not exporting:
            self.root.destroy()
            return
        if self.camera_controls:
            self.camera_controls.poll(locked=bool(self.recorder))
            if self.restart_camera and not running and not self.closing:
                self.restart_camera = False
                self.probe_camera()
                running = bool(self.session and self.session.running)
            self.probe_button.state(['!disabled'] if not running and not self.closing and not self.camera_controls.scanning else ['disabled'])
        tracking = bool(running and self.session.tracking_enabled.is_set() and not self.session.stop_flag.is_set())
        ready_to_track = bool(running and self.session.camera_ready.is_set() and not tracking and not self.session.stop_flag.is_set())
        can_start = (not running if self.video else ready_to_track) and not self.closing
        for control, enabled in ((self.start_button, can_start), (self.stop_button, running),
                                 (self.record_button, tracking and self.session.last is not None and self.recorder is None and not saving),
                                 (self.end_button, self.recorder is not None),
                                 (self.export_button, self.last_record and not saving and not exporting),
                                 (self.calibrate_button, tracking), (self.reset_button, tracking)):
            control.state(['!disabled'] if enabled else ['disabled'])
        if tracking and self.session.last:
            self.present(self.session.last)
        elif ready_to_track and self.session.preview_frame is not None:
            self.present_preview(self.session.preview_frame)
        elif self.session and self.session.error:
            self.state.set('Error de fuente')
            if not running and not saving:
                self.message.set(self.session.error)
            self.stop_record()
            self.clear()
        elif not running and self.session is not None:
            self.state.set('Video de referencia detenido' if self.video else 'Cámara liberada')
            self.clear()
        if self.last_record and not saving and self.message.get() == 'Guardando registro…':
            self.message.set(self.last_record.error or f'Guardado · {self.last_record.path.name}')
        self.root.after(25, self.refresh)

    def clear(self):
        self.update_meters(None, None, None)
        self.canvas.delete('all')

    def update_meters(self, fingers, motors, difference):
        data = (fingers or {}) | dict(zip(MOTORS, motors or []))
        for key, (bar, value) in self.values.items():
            bar['value'] = data.get(key, 0)
            value.set(f'{data[key]:.0f} %' if key in data else '—')
        marker = f'{difference:.1f} pp' if difference is not None else '—'
        self.difference.set(f'Diferencia anular–meñique   {marker}')

    def present_preview(self, frame):
        if time.perf_counter_ns()-frame.received_ns > 400_000_000:
            self.state.set('Vista previa · esperando imagen')
            self.clear()
            return
        self.state.set('Vista previa de cámara · sin MediaPipe')
        if frame.id == self.last_preview:
            return
        self.last_preview = frame.id
        self.draw_camera(frame.pixels, [])
        info = self.session.source_metadata
        title = info['name'] or 'Índice avanzado'
        fps = info.get('driver_fps')
        rate = f'{fps:.2f} FPS del driver' if fps is not None else 'FPS del driver sin informar'
        fourcc = info.get('negotiated_format') or 'formato sin informar'
        profile = ' · perfil nativo de respaldo' if info.get('native_profile_fallback') else ''
        requested = info.get('requested_profile', {})
        if requested.get('width') and (requested['width'], requested['height']) != (info['width'], info['height']):
            profile += f" · solicitado {requested['width']}×{requested['height']}"
        warning = ' · ' + self.session.camera_warning if self.session.camera_warning else ''
        self.diagnostics.set(f"{title} · {info['backend_actual']} {info['camera']} · {info['width']}×{info['height']} "
                             f"· {rate} · {fourcc}{profile}{warning}")

    def present(self, result):
        pixels, seen, fingers, motors, output = result
        now = time.perf_counter_ns()
        self.prompt.set(self.session.calibration.prompt(now))
        if now - output['timestamp_ns'] > 400_000_000:
            self.state.set('Resultado desactualizado')
            self.clear()
            return
        if output['frame_id'] == self.last_frame:
            return
        self.last_frame = output['frame_id']
        source = 'Video de referencia' if self.video else 'Cámara en vivo'
        self.state.set(f"{source} · {STATES[seen['tracking']]}")
        self.update_meters(fingers, motors, output['ring_pinky_difference'])
        self.draw_camera(pixels, seen['image'])
        updated = time.perf_counter_ns()
        self.session.perf.display.append(updated)
        d = self.session.perf.status()
        p95 = f"{d['p95_ms']:.1f}" if d['p95_ms'] is not None else '—'
        self.diagnostics.set(f"FPS cámara {d['capture_fps']:.1f}  inferencia {d['inference_fps']:.1f}  UI {d['display_fps']:.1f}"
                             f"  ·  P95 {p95} ms  ·  descartes {d['dropped']}  ·  pérdidas {d['losses']}"
                             f"  ·  CPU {d['cpu_pct']:.0f}%  RAM {d['rss_bytes']/2**20:.0f} MiB")
        self.session.record('performance', {'frame_id': self.last_frame, 'ui_update_ns': updated, **d})

    def draw_camera(self, pixels, landmarks):
        self.canvas.delete('all')
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        ph, pw = pixels.shape[:2]
        ratio = min(width/pw, height/ph)
        rw, rh = max(1, round(pw*ratio)), max(1, round(ph*ratio))
        left, top = (width-rw)//2, (height-rh)//2
        show, mirror = self.show_image.get(), self.mirror.get()
        if show:
            rgb = cv2.cvtColor(cv2.resize(pixels, (rw, rh)), cv2.COLOR_BGR2RGB)
            if mirror:
                rgb = cv2.flip(rgb, 1)
            self.image = tk.PhotoImage(data=f'P6 {rw} {rh} 255\n'.encode() + rgb.tobytes(), format='PPM')
            self.canvas.create_image(left, top, anchor='nw', image=self.image)
        if self.show_points.get() and len(landmarks) == 21:
            points = [(left+(1-x if mirror else x)*rw, top+y*rh) for x, y, _ in landmarks]
            for a, b in CONNECTIONS:
                self.canvas.create_line(*points[a], *points[b], fill='#68F0CE', width=2)
            for x, y in points:
                self.canvas.create_oval(x-3, y-3, x+3, y+3, fill='#F9FFFE', outline='#207971')
