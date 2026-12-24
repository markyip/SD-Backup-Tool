# -*- coding: utf-8 -*-
"""Small ctypes wrappers around the Win32 calls the application needs."""

import ctypes
from ctypes import wintypes

DRIVE_REMOVABLE = 2
DRIVE_FIXED = 3

_ES_CONTINUOUS = 0x80000000
_ES_SYSTEM_REQUIRED = 0x00000001
_SEM_FAILCRITICALERRORS = 0x0001
_ERROR_ALREADY_EXISTS = 183

_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
_k32.GetVolumeInformationW.argtypes = [
    wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD), wintypes.LPWSTR, wintypes.DWORD]
_k32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateMutexW.restype = wintypes.HANDLE


def suppress_missing_disk_dialogs():
    """Stop Windows showing "insert a disk" for empty card readers (per thread)."""
    _k32.SetThreadErrorMode(_SEM_FAILCRITICALERRORS, None)


def logical_drives():
    """Return the roots of all mounted drive letters, e.g. ['C:\\\\', 'D:\\\\']."""
    mask = _k32.GetLogicalDrives()
    return [f'{chr(65 + i)}:\\' for i in range(26) if mask >> i & 1]


def drive_type(root):
    return _k32.GetDriveTypeW(root)


def volume_info(root):
    """Return (label, serial, filesystem), or None if no media is present."""
    label = ctypes.create_unicode_buffer(261)
    filesystem = ctypes.create_unicode_buffer(261)
    serial = wintypes.DWORD()
    ok = _k32.GetVolumeInformationW(
        root, label, 261, ctypes.byref(serial), None, None, filesystem, 261)
    return (label.value, serial.value, filesystem.value.upper()) if ok else None


def keep_awake(enabled):
    """Prevent (or allow again) sleep for as long as the calling thread runs."""
    _k32.SetThreadExecutionState(
        _ES_CONTINUOUS | (_ES_SYSTEM_REQUIRED if enabled else 0))


def acquire_single_instance(name):
    """Create the named mutex. Returns its handle, or None if already running.

    The installer and uninstaller look for the same mutex (AppMutex).
    """
    handle = _k32.CreateMutexW(None, False, name)
    return None if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS else handle


def activate_window(titles):
    """Bring the first window with one of the given titles to the front."""
    user32 = ctypes.WinDLL('user32')
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    for title in titles:
        hwnd = user32.FindWindowW(None, title)
        if hwnd:
            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
            return True
    return False


# -- Which USB device does a drive letter belong to? -----------------------

class _GUID(ctypes.Structure):
    _fields_ = [('d1', wintypes.DWORD), ('d2', wintypes.WORD), ('d3', wintypes.WORD),
                ('d4', ctypes.c_ubyte * 8)]


class _InterfaceData(ctypes.Structure):  # SP_DEVICE_INTERFACE_DATA
    _fields_ = [('size', wintypes.DWORD), ('guid', _GUID), ('flags', wintypes.DWORD),
                ('reserved', ctypes.c_size_t)]


class _DeviceInfo(ctypes.Structure):  # SP_DEVINFO_DATA
    _fields_ = [('size', wintypes.DWORD), ('guid', _GUID), ('instance', wintypes.DWORD),
                ('reserved', ctypes.c_size_t)]


class _InterfaceDetail(ctypes.Structure):  # SP_DEVICE_INTERFACE_DETAIL_DATA_W
    _fields_ = [('size', wintypes.DWORD), ('path', ctypes.c_wchar * 1024)]


_DISK_INTERFACE = _GUID(0x53f56307, 0xb6bf, 0x11d0,
                        (ctypes.c_ubyte * 8)(0x94, 0xf2, 0x00, 0xa0, 0xc9, 0x1e, 0xfb, 0x8b))
_INVALID_HANDLE = ctypes.c_void_p(-1).value
_IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080

_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.DeviceIoControl.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]

_setup = ctypes.WinDLL('setupapi')
_setup.SetupDiGetClassDevsW.argtypes = [
    ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
_setup.SetupDiGetClassDevsW.restype = wintypes.HANDLE
_setup.SetupDiEnumDeviceInterfaces.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
_setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
    ctypes.c_void_p]
_setup.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
_cfg = ctypes.WinDLL('cfgmgr32')


def _device_number(path):
    """(type, number) of the disk behind a path. Needs no read access or admin rights."""
    handle = _k32.CreateFileW(path, 0, 3, None, 3, 0, None)
    if handle in (None, _INVALID_HANDLE):
        return None
    try:
        result = (wintypes.DWORD * 3)()
        returned = wintypes.DWORD()
        ok = _k32.DeviceIoControl(handle, _IOCTL_STORAGE_GET_DEVICE_NUMBER, None, 0,
                                  result, ctypes.sizeof(result), ctypes.byref(returned), None)
        return (result[0], result[1]) if ok else None
    finally:
        _k32.CloseHandle(handle)


def _usb_parent(instance):
    r"""Climb to the USB device, e.g. 'USB\VID_2CA3&PID_0023\123', or ''."""
    current, name = wintypes.DWORD(instance), ctypes.create_unicode_buffer(256)
    for _ in range(4):
        parent = wintypes.DWORD()
        if _cfg.CM_Get_Parent(ctypes.byref(parent), current, 0) or \
                _cfg.CM_Get_Device_IDW(parent, name, 256, 0):
            return ''
        device_id = name.value.upper()
        # "&MI_xx" is one function of a device, not the device itself.
        if device_id.startswith('USB\\VID_') and '&MI_' not in device_id:
            return device_id
        current = parent
    return ''


def usb_device_of_drive(root):
    """Id of the USB device providing a drive; '' for other drives.

    Two storages in one camera return the same id.
    """
    wanted = _device_number(f'\\\\.\\{root[:2]}')
    if wanted is None:
        return ''
    devices = _setup.SetupDiGetClassDevsW(ctypes.byref(_DISK_INTERFACE), None, None, 0x12)
    if devices in (None, _INVALID_HANDLE):
        return ''
    try:
        index = 0
        interface = _InterfaceData(size=ctypes.sizeof(_InterfaceData))
        while _setup.SetupDiEnumDeviceInterfaces(
                devices, None, ctypes.byref(_DISK_INTERFACE), index, ctypes.byref(interface)):
            index += 1
            # The declared size is that of the fixed part of the structure.
            detail = _InterfaceDetail(size=8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            info = _DeviceInfo(size=ctypes.sizeof(_DeviceInfo))
            if _setup.SetupDiGetDeviceInterfaceDetailW(
                    devices, ctypes.byref(interface), ctypes.byref(detail),
                    ctypes.sizeof(detail), None, ctypes.byref(info)) \
                    and _device_number(detail.path) == wanted:
                return _usb_parent(info.instance)
        return ''
    finally:
        _setup.SetupDiDestroyDeviceInfoList(devices)
