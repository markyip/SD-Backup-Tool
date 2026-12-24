# -*- coding: utf-8 -*-
"""Finds photos and videos on a card, folder or MTP device."""

import logging
import os
import time
from datetime import datetime

from PyQt5.QtCore import QObject, QThread, pyqtSignal

from . import media, wpd

log = logging.getLogger(__name__)

# How long to wait for the user to unlock a phone or choose "File transfer".
WAIT_FOR_ACCESS_SECONDS = 120

_SKIPPED_FOLDERS = {'system volume information', '$recycle.bin', 'lost.dir',
                    'thmbnl'}  # Sony video thumbnails
_SKIPPED_ANDROID_FOLDERS = {'data', 'obb'}  # App caches; WhatsApp lives in "media"


def _skip_folder(name, parent):
    name = name.lower()
    return (name.startswith('.') or name in _SKIPPED_FOLDERS
            or (parent.lower() == 'android' and name in _SKIPPED_ANDROID_FOLDERS))


def _device_file_date(path, item):
    """Sony's date folder decides the day; the file's own date adds the time."""
    folder_date = media.date_from_path(path)
    own_date = item.date or media.date_from_name(item.name)
    if folder_date and not (own_date and own_date.date() == folder_date.date()):
        return folder_date
    return own_date or datetime.now()


class ScanError(Exception):
    """str(error) is a translation key."""


class ScanWorker(QThread):
    progress = pyqtSignal(int, object)  # Files, total bytes
    waiting_for_access = pyqtSignal()
    completed = pyqtSignal(object, int)  # list[MediaFile], unreadable items
    failed = pyqtSignal(str)            # Translation key

    def __init__(self, source, parent=None):
        super().__init__(parent)
        self.source = source
        self._stopping = False
        self._bytes = 0
        self._unreadable = 0
        self._last_progress = 0.0

    def stop(self):
        self._stopping = True

    def run(self):
        files = []
        started = time.monotonic()
        try:
            if self.source.is_mtp:
                with wpd.com_apartment():
                    self._scan_device(files)
            else:
                self._scan_folder(files)
        except ScanError as error:
            if not self._stopping:
                self.failed.emit(str(error))
            return
        except OSError:
            log.exception('Scan failed')
            if not self._stopping:
                self.failed.emit('scan_failed_disconnected')
            return
        if not self._stopping:
            log.info('Found %d files in %.1fs (%d unreadable items)',
                     len(files), time.monotonic() - started, self._unreadable)
            self.completed.emit(files, self._unreadable)

    def _add(self, files, file):
        files.append(file)
        self._bytes += file.size
        now = time.monotonic()
        if now - self._last_progress > 0.1:
            self._last_progress = now
            self.progress.emit(len(files), self._bytes)

    # -- Drives and folders ------------------------------------------------

    def _scan_folder(self, files):
        for root in self.source.roots:
            self._scan_root(root, files)

    def _scan_root(self, root, files):
        pending = [root]
        while pending and not self._stopping:
            folder = pending.pop()
            try:
                with os.scandir(folder) as entries:
                    for entry in entries:
                        if self._stopping:
                            return
                        try:
                            self._scan_entry(entry, folder, files, pending)
                        except OSError:
                            if not os.path.isdir(root):
                                raise
                            self._unreadable += 1
                            log.warning('Skipped unreadable file %s', entry.path)
            except OSError:
                if not os.path.isdir(root):
                    raise
                self._unreadable += 1
                log.warning('Skipped unreadable folder %s', folder)

    def _scan_entry(self, entry, folder, files, pending):
        if entry.is_dir(follow_symlinks=False):
            if not _skip_folder(entry.name, os.path.basename(folder)):
                pending.append(entry.path)
            return
        kind = media.media_type(entry.name)
        if not kind:
            return
        stat = entry.stat()
        # Copying a file resets its creation time, so the earlier one is the original.
        taken = min(getattr(stat, 'st_birthtime', stat.st_ctime), stat.st_mtime)
        try:
            date = datetime.fromtimestamp(taken)
        except (OSError, ValueError, OverflowError):
            date = media.date_from_name(entry.name) or datetime.now()
        self._add(files, media.MediaFile(entry.name, entry.path, stat.st_size, kind, date))

    # -- MTP devices -------------------------------------------------------

    def _scan_device(self, files):
        device, storages = self._wait_for_storages()
        with device:
            for storage in storages:
                self._scan_container(device, storage, storage.name, files)
            self._unreadable += device.unreadable

    def _wait_for_storages(self):
        """Open the device, waiting while it is locked or in charge-only mode."""
        deadline = time.monotonic() + WAIT_FOR_ACCESS_SECONDS
        announced = False
        while not self._stopping:
            device = None
            try:
                device = wpd.Device(self.source.id)
                storages = [o for o in device.children() if o.is_container]
                # A locked phone may list its storage but show nothing inside.
                if any(device.child_ids(s.id) for s in storages):
                    return device, storages
            except OSError as error:
                log.info('Device not ready: %s', error)
            if device:
                device.close()
            if time.monotonic() > deadline:
                break
            if not announced:
                announced = True
                self.waiting_for_access.emit()
            for _ in range(20):
                if self._stopping:
                    break
                time.sleep(0.1)
        raise ScanError('scan_failed_no_access')

    def _scan_container(self, device, container, path, files):
        pending = [(container, path)]
        while pending and not self._stopping:
            folder, path = pending.pop()
            try:
                for item in device.children(folder.id):
                    if self._stopping:
                        return
                    item_path = f'{path}\\{item.name}'
                    if item.is_container:
                        if not _skip_folder(item.name, folder.name):
                            pending.append((item, item_path))
                        continue
                    kind = media.media_type(item.name)
                    if kind:
                        date = _device_file_date(path, item)
                        self._add(files, media.MediaFile(
                            item.name, item_path, item.size, kind, date, item.id))
            except OSError:
                if not device.is_alive():
                    raise
                self._unreadable += 1
                log.warning('Skipped unreadable folder %s', path)


class FileScanner(QObject):
    """Runs one scan at a time; results of superseded scans are dropped."""

    progress = pyqtSignal(int, object)
    waiting_for_access = pyqtSignal()
    completed = pyqtSignal(object, int)
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker = None
        self._retired = set()

    def start(self, source):
        self.cancel()
        worker = self._worker = ScanWorker(source)
        worker.progress.connect(self.progress)
        worker.waiting_for_access.connect(self.waiting_for_access)
        worker.completed.connect(self.completed)
        worker.failed.connect(self.failed)
        worker.start()

    def cancel(self):
        """Stop without blocking the user interface."""
        worker, self._worker = self._worker, None
        if worker is None:
            return
        for signal in (worker.progress, worker.waiting_for_access,
                       worker.completed, worker.failed):
            signal.disconnect()
        worker.stop()
        # Keep a reference until the thread has really ended.
        self._retired = {w for w in self._retired if w.isRunning()}
        if worker.isRunning():
            self._retired.add(worker)

    def shutdown(self):
        self.cancel()
        for worker in self._retired:
            worker.wait()
