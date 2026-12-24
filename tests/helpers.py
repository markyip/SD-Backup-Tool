import os
import sys
import time
from datetime import datetime
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

from PyQt5.QtCore import QCoreApplication  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

DJI_ID = r'\\?\usb#vid_2ca3&pid_0023#123456#{6ac27878-a6fa-4155-ba85-f98f491d4f33}'


def wait_until(condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError('timed out')
        QCoreApplication.processEvents()
        time.sleep(0.005)


def folder(name, *children):
    return SimpleNamespace(name=name, is_container=True, size=0, date=None, children=children)


def file(name, data=b'', date=None, size=None):
    return SimpleNamespace(name=name, is_container=False, data=data, date=date,
                           size=len(data) if size is None else size, children=())


class FakeDevice:
    """Stands in for wpd.Device; the class attributes describe the camera."""
    root = folder('')
    connected = True
    fail_after_chunks = None
    open_errors = 0

    def __init__(self, pnp_id):
        if type(self).open_errors:
            type(self).open_errors -= 1
            raise OSError('access denied')
        self.unreadable = 0
        self._objects = {}
        self._register(self.root, 'DEVICE')

    def _register(self, item, object_id):
        item.id = object_id
        self._objects[object_id] = item
        for index, child in enumerate(item.children):
            self._register(child, f'{object_id}/{index}')

    def _check(self):
        if not type(self).connected:
            raise OSError('gone')

    def child_ids(self, parent_id):
        self._check()
        return [c.id for c in self._objects[parent_id].children]

    def children(self, parent_id='DEVICE'):
        return iter([self._objects[i] for i in self.child_ids(parent_id)])

    def is_alive(self):
        return type(self).connected

    def read(self, object_id, chunk_size=0):
        data = self._objects[object_id].data
        for number, start in enumerate(range(0, len(data), 1000)):
            if number == type(self).fail_after_chunks:
                type(self).connected = False
            self._check()
            yield memoryview(data)[start:start + 1000]

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass


def dji_camera():
    """A fresh FakeDevice class laid out like an Osmo Action in MTP mode."""
    day = datetime(2025, 3, 4, 10, 20, 30)
    return type('Dji', (FakeDevice,), {'root': folder(
        '',
        folder('Internal storage', folder('DCIM', folder(
            'DJI_001',
            file('DJI_20250304102030_0001_D.MP4', b'v' * 5500, day),
            file('DJI_20250304102030_0001_D.LRF', b'x' * 10, day),
            file('DJI_20250305110000_0002_D.JPG', b'p' * 700)))),
        folder('SD card', folder('DCIM', folder(
            'DJI_001', file('DJI_20250304102030_0001_D.MP4', b'w' * 4000, day)))))})
