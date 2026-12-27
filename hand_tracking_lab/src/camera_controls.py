"""Tk camera controls. Enumeration never executes on Tk's thread."""

from queue import Empty, SimpleQueue
import threading
import tkinter as tk
from tkinter import ttk

from . import camera_preferences as preferences
from .windows_cameras import discover, routes_for


class CameraControls:
    def __init__(self, parent, settings, path, mirror, changed):
        self.settings, self.path, self.mirror, self.changed = settings, path, mirror, changed
        try:
            self.saved = preferences.load(path)
        except (OSError, ValueError):
            self.saved = {}
        self.device = tk.StringVar(value='')
        self.backend = tk.StringVar(value=next((label for label, key in preferences.BACKEND_LABELS.items()
                                              if key == self.saved.get('backend')), 'Automático'))
        saved_profile = self.saved.get('profile')
        self.profile = tk.StringVar(value=saved_profile if saved_profile in preferences.PROFILES else 'Configuración actual')
        saved_format = self.saved.get('format')
        self.format = tk.StringVar(value=saved_format if saved_format in ('MJPG', 'YUY2') else 'Automático')
        self.index = tk.StringVar(value=str(self.saved.get('index', settings['camera'])))
        self.detail = tk.StringVar(value='Detectando dispositivos…')
        self.inbox = SimpleQueue()
        self.scanning = False
        self.inventory = {'devices': [], 'errors': {}}
        self.devices = {}
        self.mirror.set(self.saved.get('mirror', self.mirror.get()))

        row = ttk.Frame(parent)
        row.pack(fill='x', pady=(0, 3))
        ttk.Label(row, text='Cámara').pack(side='left', padx=(0, 5))
        self.selector = ttk.Combobox(row, textvariable=self.device, state='readonly', width=32)
        self.selector.pack(side='left', padx=(0, 6))
        self.refresh_button = ttk.Button(row, text='Actualizar cámaras', command=self.refresh)
        self.refresh_button.pack(side='left', padx=(0, 8))
        self.backend_selector = ttk.Combobox(row, textvariable=self.backend, state='readonly', width=17,
                                             values=tuple(preferences.BACKEND_LABELS))
        self.backend_selector.pack(side='left', padx=(0, 6))
        self.index_input = ttk.Entry(row, textvariable=self.index, width=4)
        self.index_input.pack(side='left')
        self.index_input.bind('<Return>', self.selection_changed)

        options = ttk.Frame(parent)
        options.pack(fill='x', pady=(0, 4))
        ttk.Label(options, text='Perfil').pack(side='left', padx=(0, 5))
        self.profile_selector = ttk.Combobox(options, textvariable=self.profile, state='readonly', width=28,
                                             values=tuple(preferences.PROFILES))
        self.profile_selector.pack(side='left', padx=(0, 6))
        self.format_selector = ttk.Combobox(options, textvariable=self.format, state='readonly', width=12,
                                            values=('Automático', 'MJPG', 'YUY2'))
        self.format_selector.pack(side='left', padx=(0, 6))
        self.save_button = ttk.Button(options, text='Guardar cámara', command=self.save)
        self.save_button.pack(side='left')
        ttk.Label(parent, textvariable=self.detail, wraplength=900).pack(anchor='w', pady=(0, 8))
        self.selectors = (self.selector, self.backend_selector, self.profile_selector, self.format_selector)
        for selector in self.selectors:
            selector.bind('<<ComboboxSelected>>', self.selection_changed)
        self.refresh()

    def refresh(self):
        if self.scanning:
            return
        self.scanning = True
        self.detail.set('Detectando dispositivos…')

        def work():
            try:
                self.inbox.put(discover())
            except Exception as error:
                self.inbox.put({'devices': [], 'errors': {'Inventario': str(error)}})

        threading.Thread(target=work, name='lab-camera-inventory', daemon=True).start()

    def poll(self, locked=False):
        try:
            updated = self.inbox.get_nowait()
        except Empty:
            updated = None
        if updated is not None:
            self.scanning = False
            previous = self.devices.get(self.device.get(), {})
            wanted = previous.get('identity') or self.saved.get('identity')
            advanced = self.device.get() == preferences.ADVANCED or (not wanted and self.saved.get('advanced'))
            self.inventory = updated
            self.devices = {}
            for row in sorted(updated['devices'], key=lambda r: (r['kind'] != 'physical', r['name'])):
                pnp = (row['pnp'] or {}).get('FriendlyName')
                label = row['name'] + (f' · {pnp}' if pnp and pnp != row['name'] else '')
                if label in self.devices:
                    suffix = ', '.join(f"{b['backend']} {b['index']}" for b in row['bindings'])
                    label += f' [{suffix}]'
                self.devices[label] = row
            self.selector['values'] = (*self.devices, preferences.ADVANCED)
            matching = next((label for label, row in self.devices.items() if row['identity'] == wanted), '')
            if advanced:
                self.device.set(preferences.ADVANCED)
            elif wanted:
                self.device.set(matching)
            else:
                self.device.set(next(iter(self.devices), ''))
            if wanted and not matching:
                self.detail.set('La cámara guardada o seleccionada no está disponible. Elija otra.')
            else:
                self.describe()
        for item in self.selectors:
            item.state(['disabled'] if locked or self.scanning else ['!disabled'])
        self.index_input.state(['!disabled'] if self.device.get() == preferences.ADVANCED and not locked else ['disabled'])
        self.refresh_button.state(['disabled'] if self.scanning or locked else ['!disabled'])
        self.save_button.state(['disabled'] if locked or self.scanning else ['!disabled'])

    def describe(self):
        row = self.devices.get(self.device.get())
        if self.device.get() == preferences.ADVANCED:
            self.detail.set('Modo avanzado. El índice solo identifica una posición en el backend elegido.')
        elif row:
            values = [f"{binding['backend']} {binding['index']}" for binding in row['bindings']]
            status = (row['pnp'] or {}).get('Status', 'sin estado PnP')
            kind = {'physical': 'física', 'virtual': 'virtual', 'infrared': 'infrarroja'}.get(row['kind'], 'tipo sin confirmar')
            self.detail.set(f"Windows {status} · {' / '.join(values)} · {kind}")
        else:
            errors = self.inventory.get('errors', {})
            self.detail.set('Elija una cámara.' if not errors else 'Inventario parcial. ' + ' · '.join(errors.values()))

    def selection_changed(self, _event=None):
        self.describe()
        self.changed()

    def values(self):
        if self.scanning:
            raise ValueError('Espere a que termine la detección de cámaras.')
        row = self.devices.get(self.device.get())
        advanced = self.device.get() == preferences.ADVANCED
        if not row and not advanced:
            raise ValueError('Elija una cámara disponible.')
        index = int(self.index.get()) if advanced else self.settings['camera']
        if index < 0:
            raise ValueError('El índice debe ser cero o mayor.')
        selection = dict(identity=row['identity'] if row else None, name=row['name'] if row else None,
                         backend=preferences.BACKEND_LABELS[self.backend.get()],
                         format=None if self.format.get() == 'Automático' else self.format.get())
        routes_for(selection, index, self.inventory)
        profiles = {key: self.settings.get(key, 0) for key in ('width', 'height', 'fps', 'inference_fps_limit')}
        if self.profile.get() == 'Configuración actual':
            profiles.update(self.saved.get('capture_settings', {}))
        else:
            profiles.update(preferences.PROFILES[self.profile.get()] or {})
        return profiles | dict(camera=index, camera_selection=selection, mirror_preview=self.mirror.get())

    def save(self):
        try:
            result = self.values()
            saved = result['camera_selection'] | {'mirror': self.mirror.get(), 'profile': self.profile.get(),
                    'index': result['camera'], 'advanced': self.device.get() == preferences.ADVANCED,
                    'capture_settings': {key: result[key] for key in ('width', 'height', 'fps', 'inference_fps_limit')}}
            preferences.save(self.path, saved)
            self.saved = saved
            self.detail.set('Preferencia de cámara guardada. Se volverá a resolver su identificador al abrir.')
        except (OSError, ValueError, RuntimeError) as error:
            self.detail.set(str(error))
