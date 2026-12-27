"""Native Windows inventories, using the same enumeration as OpenCV 4.13."""

import ctypes as c
from contextlib import contextmanager
import json
import re
import subprocess
import sys
from uuid import UUID


PTR = c.c_void_p
DWORD = c.c_uint32
HRESULT = c.c_int32


def guid(value):
    return (c.c_ubyte * 16).from_buffer_copy(UUID(value).bytes_le)


def method(obj, slot, result, *arguments):
    vtable = c.cast(obj, c.POINTER(c.POINTER(PTR))).contents
    return c.WINFUNCTYPE(result, PTR, *arguments)(vtable[slot])


def check(result, operation):
    if result < 0:
        raise OSError(f'{operation}: HRESULT 0x{result & 0xffffffff:08X}')
    return result


@contextmanager
def com():
    if sys.platform != 'win32':
        raise OSError('El inventario requiere Windows')
    library = c.WinDLL('ole32')
    status = library.CoInitializeEx(None, 0)
    # A caller may already own an STA on this thread.
    if status & 0xffffffff != 0x80010106:
        check(status, 'CoInitializeEx')
    library.CoTaskMemFree.argtypes = [PTR]
    try:
        yield library
    finally:
        if status >= 0:
            library.CoUninitialize()


def release(obj):
    if obj:
        method(obj, 2, DWORD)(obj)


def property_text(bag, name):
    # VARIANT has an eight-byte tag/header and a pointer at offset eight.
    variant = (c.c_uint64 * 3)()
    try:
        status = method(bag, 3, HRESULT, c.c_wchar_p, PTR, PTR)(bag, name, c.byref(variant), None)
        return c.wstring_at(variant[1]) if status >= 0 and variant[0] & 0xffff == 8 and variant[1] else None
    finally:
        c.WinDLL('oleaut32').VariantClear(c.byref(variant))


def directshow():
    devices = []
    with com() as library:
        enumerator, monikers, context = PTR(), PTR(), PTR()
        try:
            check(library.CoCreateInstance(guid('62be5d10-60eb-11d0-bd3b-00a0c911ce86'), None, 1,
                  guid('29840822-5b84-11d0-bd3b-00a0c911ce86'), c.byref(enumerator)), 'CoCreateInstance SystemDeviceEnum')
            status = check(method(enumerator, 3, HRESULT, PTR, PTR, DWORD)(enumerator,
                           guid('860bb310-5d01-11d0-bd3b-00a0c911ce86'), c.byref(monikers), 0),
                           'CreateClassEnumerator')
            if status == 1:
                return devices
            check(library.CreateBindCtx(0, c.byref(context)), 'CreateBindCtx')
            next_moniker = method(monikers, 3, HRESULT, DWORD, PTR, PTR)
            while True:
                moniker, bag, display = PTR(), PTR(), PTR()
                if check(next_moniker(monikers, 1, c.byref(moniker), None), 'IEnumMoniker.Next') != 0:
                    break
                try:
                    status = method(moniker, 9, HRESULT, PTR, PTR, PTR, PTR)(moniker, None, None,
                                    guid('55272a00-42cb-11ce-8135-00aa004bb851'), c.byref(bag))
                    name, path = (property_text(bag, key) for key in ('FriendlyName', 'DevicePath')) if status >= 0 else (None, None)
                    status = method(moniker, 20, HRESULT, PTR, PTR, PTR)(moniker, context, None, c.byref(display))
                    symbolic = c.wstring_at(display) if status >= 0 and display else None
                    devices.append(dict(backend='DSHOW', index=len(devices), name=name, id=path or symbolic,
                                        hardware=False if symbolic and symbolic.startswith('@device:sw:') else None))
                finally:
                    library.CoTaskMemFree(display)
                    release(bag)
                    release(moniker)
        finally:
            release(context)
            release(monikers)
            release(enumerator)
    return devices


def media_foundation():
    devices = []
    with com() as library:
        platform = c.WinDLL('mfplat')
        foundation = c.WinDLL('mf')
        check(platform.MFStartup(0x20070, 0), 'MFStartup')
        attributes, entries, count = PTR(), c.POINTER(PTR)(), DWORD()
        try:
            check(platform.MFCreateAttributes(c.byref(attributes), 1), 'MFCreateAttributes')
            check(method(attributes, 24, HRESULT, PTR, PTR)(attributes,
                  guid('c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3'), guid('8ac3587a-4ae7-42d8-99e0-0a6013eef90f')), 'SetGUID')
            check(foundation.MFEnumDeviceSources(attributes, c.byref(entries), c.byref(count)), 'MFEnumDeviceSources')
            for index in range(count.value):
                entry = entries[index]

                def attribute_text(key):
                    result, length = PTR(), DWORD()
                    try:
                        status = method(entry, 13, HRESULT, PTR, PTR, PTR)(entry, guid(key), c.byref(result), c.byref(length))
                        return c.wstring_at(result, length.value) if status >= 0 and result else None
                    finally:
                        library.CoTaskMemFree(result)

                hardware = DWORD()
                status = method(entry, 7, HRESULT, PTR, PTR)(entry, guid('de7046ba-54d6-4487-a2a4-ec7c0d1bd163'), c.byref(hardware))
                devices.append(dict(backend='MSMF', index=index,
                                    name=attribute_text('60d0e559-52f8-4fa2-bbce-acdb34a8ec01'),
                                    id=attribute_text('58f0aad8-22bf-4f8a-bb3d-d2c4978c6e2f'),
                                    hardware=bool(hardware.value) if status >= 0 else None))
        finally:
            if entries:
                for index in range(count.value):
                    release(entries[index])
            library.CoTaskMemFree(entries)
            release(attributes)
            platform.MFShutdown()
    return devices


def pnp_devices():
    command = ('[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); '
               '$items = @(Get-PnpDevice -PresentOnly -Class Camera,Image '
               '| Select-Object Status,FriendlyName,InstanceId); ConvertTo-Json -InputObject $items -Compress')
    proc = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                          capture_output=True, encoding='utf-8', errors='replace', timeout=12,
                          creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    return json.loads(proc.stdout) or []


def instance_key(symbolic):
    match = re.search(r'(?i)(?:USB|PCI|SWD|ROOT|BTHENUM)[#\\][^#\\]+[#\\][^#\\]+', symbolic or '')
    return match.group(0).replace('#', '\\').casefold() if match else None


def identity(binding):
    native = binding['id']
    return instance_key(native) or (f"{binding['backend']}:{native.casefold()}" if native else None)


def discover(include_pnp=True):
    native, errors, pnp = [], {}, []
    enumerators = {'DSHOW': directshow, 'MSMF': media_foundation}
    for backend, enumerate_devices in enumerators.items():
        try:
            native.extend(enumerate_devices())
        except OSError as error:
            errors[backend] = str(error)
    if include_pnp:
        try:
            pnp = pnp_devices()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            errors['PnP'] = str(error)
    groups = {}
    for binding in native:
        key = identity(binding)
        if key is None:
            continue
        associated = next((item for item in pnp if item['InstanceId'].casefold() == key), None)
        if key not in groups:
            name = binding['name'] or (associated or {}).get('FriendlyName') or key
            kind = ('infrared' if re.search(r'\b(?:IR|infrared)\b', name, re.I) else
                    'physical' if key.startswith(('usb\\', 'pci\\')) else
                    'virtual' if binding['hardware'] is False or re.search(r'virtual|sharing camera', name, re.I) else
                    'physical' if binding['hardware'] is True else 'unknown')
            groups[key] = dict(name=name, identity=key, kind=kind, pnp=associated, bindings=[])
        groups[key]['bindings'].append(binding)
    return dict(devices=list(groups.values()), native=native, pnp=pnp, errors=errors)


def enumerate_backend(backend):
    return {'DSHOW': directshow, 'MSMF': media_foundation}[backend]()


def routes_for(selection, index, inventory):
    backend = selection.get('backend', 'Automatic')
    key = selection.get('identity')
    if not key:
        return [dict(backend='ANY' if backend == 'Automatic' else backend, index=int(index), id=None, name=None)]
    device = next((row for row in inventory['devices'] if row['identity'] == key), None)
    if device is None:
        raise RuntimeError('La cámara seleccionada ya no está disponible. Actualice la lista y elija otra.')
    names = ('DSHOW', 'MSMF') if backend == 'Automatic' else (backend,)
    routes = []
    for name in names:
        matches = [binding for binding in device['bindings'] if binding['backend'] == name]
        if len(matches) == 1:
            routes.append(matches[0])
    if not routes:
        raise RuntimeError('La cámara seleccionada no tiene un índice inequívoco para ese backend.')
    return routes
