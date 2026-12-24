# -*- coding: utf-8 -*-
"""
Read-only access to MTP/PTP devices through Windows Portable Devices (WPD).

The COM interfaces are called directly with ctypes. Unlike the Explorer shell
objects, WPD reports real file names and sizes, streams file contents, works from
background threads and does not depend on the Windows display language.

Every thread must wrap its use of this module in `with com_apartment():` and open
its own Device; objects are not shared between threads.
"""

import ctypes
import re
import uuid
from contextlib import contextmanager
from ctypes import POINTER, byref, c_double, c_ubyte, c_ulong, c_ulonglong, c_void_p, c_wchar_p
from datetime import datetime, timedelta

_ole32 = ctypes.OleDLL('ole32')
_ole32.CoTaskMemFree.argtypes = [c_void_p]
_ole32.CoTaskMemFree.restype = None
_ole32.CoUninitialize.restype = None
_ole32.CoCreateInstance.argtypes = [c_void_p, c_void_p, c_ulong, c_void_p, POINTER(c_void_p)]
_ole32.PropVariantClear.argtypes = [c_void_p]

ROOT = 'DEVICE'  # WPD_DEVICE_OBJECT_ID


class GUID(ctypes.Structure):
    _fields_ = [('data', c_ubyte * 16)]

    def __init__(self, text=None):
        super().__init__()
        if text:
            self.data[:] = uuid.UUID(text).bytes_le

    def __str__(self):
        return str(uuid.UUID(bytes_le=bytes(self.data)))


class PropertyKey(ctypes.Structure):
    _fields_ = [('fmtid', GUID), ('pid', c_ulong)]


class PropVariant(ctypes.Structure):
    _fields_ = [('vt', ctypes.c_ushort), ('reserved', ctypes.c_ushort * 3),
                ('dbl', c_double), ('pad', c_void_p)]


_VT_DATE = 7
_CLSID_MANAGER = GUID('0af10cec-2ecd-4b92-9581-34f6ae0637f3')
_IID_MANAGER = GUID('a1567595-4c2f-4574-a6fa-ecef917b9a40')
_CLSID_DEVICE = GUID('f7c0039a-4762-488a-b4b3-760ef9a1ba9b')  # free-threaded variant
_IID_DEVICE = GUID('625e2df8-6392-4cf0-9ad1-3cfa5f17775c')
_CLSID_VALUES = GUID('0c15d503-d017-47ce-9016-7b3f978721cc')
_IID_VALUES = GUID('6848f6f2-3155-4f86-b6f5-263eeeab3143')
_CLSID_KEYS = GUID('de2d022d-2480-43be-97f0-d1fa2cf98f4f')
_IID_KEYS = GUID('dada2357-e0ad-492e-98db-dd61c53ba353')

_OBJECT = 'ef6b490d-5cd8-437a-affc-da8b60ee4a3c'
_CLIENT = '204d9f0c-2292-4080-9f42-40664e70f859'
_KEY_NAME = PropertyKey(GUID(_OBJECT), 4)
_KEY_FORMAT = PropertyKey(GUID(_OBJECT), 6)
_KEY_CONTENT_TYPE = PropertyKey(GUID(_OBJECT), 7)
_KEY_SIZE = PropertyKey(GUID(_OBJECT), 11)
_KEY_FILE_NAME = PropertyKey(GUID(_OBJECT), 12)
_KEY_CREATED = PropertyKey(GUID(_OBJECT), 18)
_KEY_MODIFIED = PropertyKey(GUID(_OBJECT), 19)
_KEY_AUTHORED = PropertyKey(GUID(_OBJECT), 20)
_KEY_RESOURCE_DEFAULT = PropertyKey(GUID('e81e79be-34f0-41bf-b53f-f1a06ae87842'), 0)

_CONTAINER_TYPES = {
    '99ed0160-17ff-4c44-9d98-1d7a6f941921',  # functional object (a storage)
    '27e2e392-a111-48e0-ab0c-e17705a05f85',  # folder
}
# MTP format code (the first half of the format GUID) for names without extension.
_EXTENSION_BY_FORMAT = {
    '3801': '.jpg', '3808': '.jpg', '380b': '.png', '380d': '.tif', '3811': '.dng',
    '300a': '.avi', '300b': '.mpg', '300d': '.mov', 'b982': '.mp4', 'b984': '.3gp',
}

# Prototypes by vtable slot, taken from PortableDeviceApi.h / PortableDeviceTypes.h.
_HR = ctypes.HRESULT


def _method(slot, *argtypes):
    prototype = ctypes.WINFUNCTYPE(_HR, *argtypes)

    def call(self, *args):
        return prototype(slot, 'method')(self.ptr, *args)
    return call


class _Com:
    """Owns one COM reference."""

    def __init__(self, ptr):
        self.ptr = ptr

    @classmethod
    def create(cls, clsid, iid):
        ptr = c_void_p()
        _ole32.CoCreateInstance(byref(clsid), None, 1, byref(iid), byref(ptr))
        return cls(ptr)

    def close(self):
        if self.ptr:
            ctypes.WINFUNCTYPE(c_ulong)(2, 'Release')(self.ptr)
            self.ptr = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class _Manager(_Com):
    get_devices = _method(3, c_void_p, POINTER(c_ulong))
    refresh = _method(4)
    friendly_name = _method(5, c_wchar_p, c_wchar_p, POINTER(c_ulong))
    description = _method(6, c_wchar_p, c_wchar_p, POINTER(c_ulong))
    manufacturer = _method(7, c_wchar_p, c_wchar_p, POINTER(c_ulong))


class _DeviceInterface(_Com):
    open = _method(3, c_wchar_p, c_void_p)
    content = _method(5, POINTER(c_void_p))
    disconnect = _method(8)


class _Content(_Com):
    enum_objects = _method(3, c_ulong, c_wchar_p, c_void_p, POINTER(c_void_p))
    properties = _method(4, POINTER(c_void_p))
    transfer = _method(5, POINTER(c_void_p))


class _Properties(_Com):
    get_values = _method(5, c_wchar_p, c_void_p, POINTER(c_void_p))


class _Resources(_Com):
    get_stream = _method(5, c_wchar_p, POINTER(PropertyKey), c_ulong,
                         POINTER(c_ulong), POINTER(c_void_p))


class _Enumerator(_Com):
    next = _method(3, c_ulong, c_void_p, POINTER(c_ulong))


class _Keys(_Com):
    add = _method(5, POINTER(PropertyKey))


class _Stream(_Com):
    read = _method(3, c_void_p, c_ulong, POINTER(c_ulong))


class _Values(_Com):
    _get_value = _method(6, POINTER(PropertyKey), POINTER(PropVariant))
    set_string = _method(7, POINTER(PropertyKey), c_wchar_p)
    _get_string = _method(8, POINTER(PropertyKey), POINTER(c_void_p))
    set_uint = _method(9, POINTER(PropertyKey), c_ulong)
    _get_uint64 = _method(14, POINTER(PropertyKey), POINTER(c_ulonglong))
    _get_guid = _method(28, POINTER(PropertyKey), POINTER(GUID))

    def string(self, key):
        ptr = c_void_p()
        try:
            self._get_string(byref(key), byref(ptr))
            return ctypes.wstring_at(ptr.value) if ptr.value else ''
        except OSError:
            return ''
        finally:
            _ole32.CoTaskMemFree(ptr)

    def uint64(self, key):
        value = c_ulonglong()
        try:
            self._get_uint64(byref(key), byref(value))
            return value.value
        except OSError:
            return 0

    def guid(self, key):
        value = GUID()
        try:
            self._get_guid(byref(key), byref(value))
            return str(value)
        except OSError:
            return ''

    def date(self, key):
        value = PropVariant()
        try:
            self._get_value(byref(key), byref(value))
            if value.vt == _VT_DATE:
                date = datetime(1899, 12, 30) + timedelta(days=value.dbl)
                return date if date.year >= 1990 else None
        except (OSError, OverflowError, ValueError):
            pass
        finally:
            _ole32.PropVariantClear(byref(value))
        return None


@contextmanager
def com_apartment():
    """Initialise COM for the current (background) thread."""
    _ole32.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED
    try:
        yield
    finally:
        _ole32.CoUninitialize()


def usb_vendor_id(pnp_id):
    """Lower-case USB vendor id from a PnP device id, or ''."""
    match = re.search(r'vid_([0-9a-f]{4})', pnp_id, re.IGNORECASE)
    return match.group(1).lower() if match else ''


def is_drive_letter_device(pnp_id):
    """USB disks are listed as WPD devices too; those already have a drive letter."""
    return 'wpdbusenum' in pnp_id.lower()


class DeviceManager:
    """Lists connected portable devices."""

    def __init__(self):
        self._manager = _Manager.create(_CLSID_MANAGER, _IID_MANAGER)

    def close(self):
        self._manager.close()

    def device_ids(self):
        self._manager.refresh()
        count = c_ulong(0)
        self._manager.get_devices(None, byref(count))
        if not count.value:
            return []
        ids = (c_void_p * count.value)()
        self._manager.get_devices(ids, byref(count))
        result = []
        for ptr in ids[:count.value]:
            if ptr:
                result.append(ctypes.wstring_at(ptr))
                _ole32.CoTaskMemFree(ptr)
        return result

    def _text(self, getter, pnp_id):
        length = c_ulong(0)
        try:
            getter(pnp_id, None, byref(length))
            if not length.value:
                return ''
            buffer = ctypes.create_unicode_buffer(length.value + 1)
            getter(pnp_id, buffer, byref(length))
            return buffer.value.strip()
        except OSError:
            return ''

    def name(self, pnp_id):
        return (self._text(self._manager.friendly_name, pnp_id)
                or self._text(self._manager.description, pnp_id))

    def manufacturer(self, pnp_id):
        return self._text(self._manager.manufacturer, pnp_id)


class DeviceObject:
    """A file, folder or storage on a device."""
    __slots__ = ('id', 'name', 'is_container', 'size', 'date')

    def __init__(self, object_id, values):
        self.id = object_id
        self.is_container = values.guid(_KEY_CONTENT_TYPE) in _CONTAINER_TYPES
        self.name = values.string(_KEY_FILE_NAME) or values.string(_KEY_NAME)
        self.size = 0
        self.date = None
        if not self.is_container:
            if '.' not in self.name:
                self.name += _EXTENSION_BY_FORMAT.get(values.guid(_KEY_FORMAT)[:4], '')
            size = values.uint64(_KEY_SIZE)
            # 0xFFFFFFFF is how MTP says "4 GB or more"; treat it as unknown.
            self.size = 0 if size == 0xFFFFFFFF else size
            self.date = (values.date(_KEY_MODIFIED) or values.date(_KEY_CREATED)
                         or values.date(_KEY_AUTHORED))


class Device:
    """An open, read-only connection to one portable device."""

    def __init__(self, pnp_id):
        self._open = []
        self.unreadable = 0  # Objects whose properties could not be read
        try:
            with _Values.create(_CLSID_VALUES, _IID_VALUES) as client:
                client.set_string(PropertyKey(GUID(_CLIENT), 2), 'SD Backup Tool')
                client.set_uint(PropertyKey(GUID(_CLIENT), 3), 1)
                client.set_uint(PropertyKey(GUID(_CLIENT), 4), 5)
                client.set_uint(PropertyKey(GUID(_CLIENT), 5), 0)
                client.set_uint(PropertyKey(GUID(_CLIENT), 8), 0x20000)     # SECURITY_IMPERSONATION
                client.set_uint(PropertyKey(GUID(_CLIENT), 9), 0x80000000)  # GENERIC_READ
                self._device = self._own(_DeviceInterface.create(_CLSID_DEVICE, _IID_DEVICE))
                self._device.open(pnp_id, client.ptr)
            self._content = self._get(_Content, self._device.content)
            self._properties = self._get(_Properties, self._content.properties)
            self._resources = self._get(_Resources, self._content.transfer)
            self._keys = self._own(_Keys.create(_CLSID_KEYS, _IID_KEYS))
            for key in (_KEY_NAME, _KEY_FILE_NAME, _KEY_CONTENT_TYPE, _KEY_FORMAT,
                        _KEY_SIZE, _KEY_CREATED, _KEY_MODIFIED, _KEY_AUTHORED):
                self._keys.add(byref(key))
        except OSError:
            self.close()
            raise

    def _own(self, com):
        self._open.append(com)
        return com

    def _get(self, cls, getter):
        ptr = c_void_p()
        getter(byref(ptr))
        return self._own(cls(ptr))

    def close(self):
        while self._open:
            self._open.pop().close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def child_ids(self, parent_id):
        ptr = c_void_p()
        self._content.enum_objects(0, parent_id, None, byref(ptr))
        result = []
        with _Enumerator(ptr) as enumerator:
            batch = (c_void_p * 64)()
            while True:
                fetched = c_ulong(0)
                enumerator.next(64, batch, byref(fetched))
                for item in batch[:fetched.value]:
                    result.append(ctypes.wstring_at(item))
                    _ole32.CoTaskMemFree(item)
                if fetched.value < 64:
                    return result

    def children(self, parent_id=ROOT):
        """Yield the DeviceObjects directly inside parent_id."""
        for object_id in self.child_ids(parent_id):
            ptr = c_void_p()
            try:
                self._properties.get_values(object_id, self._keys.ptr, byref(ptr))
            except OSError:
                self.child_ids(ROOT)  # Raises if the whole device has gone
                self.unreadable += 1  # Otherwise just this object is unreadable
                continue
            with _Values(ptr) as values:
                yield DeviceObject(object_id, values)

    def is_alive(self):
        try:
            self.child_ids(ROOT)
            return True
        except OSError:
            return False

    def read(self, object_id, chunk_size=1024 * 1024):
        """Yield the contents of a file in chunks (reused memory: copy to keep)."""
        optimal = c_ulong(0)
        ptr = c_void_p()
        self._resources.get_stream(object_id, byref(_KEY_RESOURCE_DEFAULT), 0,
                                   byref(optimal), byref(ptr))
        with _Stream(ptr) as stream:
            buffer = ctypes.create_string_buffer(max(chunk_size, optimal.value))
            view = memoryview(buffer)
            while True:
                count = c_ulong(0)
                stream.read(buffer, len(buffer), byref(count))
                if not count.value:
                    return
                yield view[:count.value]
