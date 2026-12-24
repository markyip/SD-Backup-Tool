# -*- coding: utf-8 -*-
"""
Copies media files to the destination.

Files are written to "<name>.part", checked, and only then renamed, so a file with
its final name is always complete.
"""

import errno
import logging
import os
import shutil
import time
from contextlib import nullcontext
from dataclasses import dataclass, field

from PyQt5.QtCore import QThread, pyqtSignal

from . import media, winutil, wpd

log = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024
SAMPLE_SIZE = 64 * 1024
SPACE_RESERVE = 200 * 1024 * 1024  # Never fill a disk to the last byte
PART_SUFFIX = '.part'
_ERROR_DISK_FULL = 112


@dataclass
class BackupProgress:
    file_name: str
    files_done: int
    files_total: int
    bytes_done: int
    bytes_total: int
    speed: float          # Bytes per second; 0 while unknown


@dataclass
class BackupResult:
    copied: int = 0
    skipped: int = 0      # Already backed up
    failed: list = field(default_factory=list)  # Names of files not copied
    total: int = 0
    folder: str = ''
    cancelled: bool = False
    error: str = ''       # Translation key if the backup could not finish
    error_args: tuple = ()


class BackupAborted(Exception):
    """The whole backup must stop. args[0] is a translation key."""


class Cancelled(Exception):
    pass


def _read_sample(path, size):
    with open(path, 'rb') as f:
        head = f.read(SAMPLE_SIZE)
        f.seek(max(0, size - SAMPLE_SIZE))
        return head, f.read(SAMPLE_SIZE)


def is_same_file(file, existing):
    """Whether `existing` already holds this file's contents.

    Compares the size plus, where the source is directly readable, the first and
    last 64 KB. MTP would need a full download, so there the size decides.
    """
    size = os.path.getsize(existing)
    if file.object_id:
        return size == file.size if file.size else size > 0
    return size == file.size and _read_sample(file.path, size) == _read_sample(existing, size)


def choose_target(file, base, taken=()):
    """Return the path to copy to, or None if the file is already backed up.

    A different file with the same name gets " (2)", " (3)"... `taken` holds
    lower-case paths already promised to other files in this run.
    """
    first = media.destination_path(file, base)
    stem, extension = os.path.splitext(first)
    target, number = first, 1
    while True:
        if target.lower() not in taken:
            if not os.path.exists(target):
                return target
            if is_same_file(file, target):
                return None
        number += 1
        target = f'{stem} ({number}){extension}'


class BackupWorker(QThread):
    preparing = pyqtSignal()
    progress = pyqtSignal(object)   # BackupProgress
    completed = pyqtSignal(object)  # BackupResult, always emitted exactly once

    def __init__(self, source, files, destination, parent=None):
        super().__init__(parent)
        self.source = source
        self.files = files
        self.destination = destination
        self._stopping = False
        self._device = None
        self._total_bytes = 0
        self._done_bytes = 0
        self._started = 0.0
        self._last_progress = 0.0

    def stop(self):
        self._stopping = True

    def run(self):
        result = BackupResult(total=len(self.files), folder=self.destination)
        winutil.suppress_missing_disk_dialogs()
        winutil.keep_awake(True)
        try:
            with wpd.com_apartment() if self.source.is_mtp else nullcontext():
                try:
                    self._backup(result)
                finally:
                    if self._device:
                        self._device.close()
        except Cancelled:
            result.cancelled = True
        except BackupAborted as error:
            result.error, *args = error.args
            result.error_args = tuple(args)
        except Exception:
            log.exception('Backup failed')
            result.error = 'error_unexpected'
        finally:
            winutil.keep_awake(False)
        log.info('Backup finished: %d copied, %d skipped, %d failed, cancelled=%s, error=%s',
                 result.copied, result.skipped, len(result.failed), result.cancelled, result.error)
        self.completed.emit(result)

    def _backup(self, result):
        self.preparing.emit()
        jobs = self._plan(result)
        self._total_bytes = sum(file.size for file, _ in jobs)
        free = shutil.disk_usage(self.destination).free
        if self._total_bytes + SPACE_RESERVE > free and jobs:
            raise BackupAborted('error_insufficient_space',
                                media.format_size(self._total_bytes + SPACE_RESERVE),
                                media.format_size(free))
        if self.source.is_mtp and jobs:
            try:
                self._device = wpd.Device(self.source.id)
            except OSError:
                raise BackupAborted('error_source_disconnected')

        self._started = time.monotonic()
        folders = set()
        for index, (file, target) in enumerate(jobs):
            self._report(file, index, len(jobs), force=True)
            bytes_before = self._done_bytes
            if self._copy_with_retry(file, target, index, len(jobs)):
                result.copied += 1
                folders.add(os.path.dirname(target))
                result.folder = os.path.commonpath(folders)
            else:
                result.failed.append(file.name)
            self._done_bytes = bytes_before + file.size

    def _plan(self, result):
        """Decide what to copy where, leaving out files already backed up."""
        jobs, taken = [], set()
        for file in self.files:
            self._check_cancelled()
            try:
                target = choose_target(file, self.destination, taken)
            except OSError:
                log.exception('Could not compare %s', file.path)
                self._raise_if_disconnected()
                result.failed.append(file.name)
                continue
            if target is None:
                result.skipped += 1
            else:
                taken.add(target.lower())
                jobs.append((file, target))
        return jobs

    def _copy_with_retry(self, file, target, index, count):
        bytes_before = self._done_bytes
        for attempt in (1, 2):
            self._done_bytes = bytes_before
            try:
                self._copy(file, target, index, count)
                return True
            except OSError as error:
                log.warning('Attempt %d for %s failed: %s', attempt, file.path, error)
                if error.errno == errno.ENOSPC or getattr(error, 'winerror', 0) == _ERROR_DISK_FULL:
                    raise BackupAborted('error_disk_full')
                self._raise_if_disconnected()
        return False

    def _copy(self, file, target, index, count):
        part = target + PART_SUFFIX
        os.makedirs(os.path.dirname(target), exist_ok=True)
        written = 0
        try:
            with open(part, 'wb') as output:
                for chunk in self._read(file):
                    self._check_cancelled()
                    output.write(chunk)
                    written += len(chunk)
                    self._done_bytes += len(chunk)
                    self._report(file, index, count)
                output.flush()
                os.fsync(output.fileno())
            expected = file.size
            if (expected or not file.object_id) and written != expected:
                raise OSError(f'expected {expected} bytes, got {written}')
            if file.object_id:
                if not written:
                    raise OSError('the device sent no data')
                timestamp = file.date.timestamp()
                os.utime(part, (timestamp, timestamp))
            else:
                shutil.copystat(file.path, part)
            os.replace(part, target)
        except BaseException:
            try:
                os.remove(part)
            except OSError:
                pass
            raise

    def _read(self, file):
        if file.object_id:
            yield from self._device.read(file.object_id, CHUNK_SIZE)
            return
        buffer = memoryview(bytearray(CHUNK_SIZE))
        with open(file.path, 'rb', buffering=0) as source:
            while count := source.readinto(buffer):
                yield buffer[:count]

    def _check_cancelled(self):
        if self._stopping:
            raise Cancelled

    def _raise_if_disconnected(self):
        if not os.path.isdir(self.destination):
            raise BackupAborted('error_destination_disconnected')
        alive = self._device.is_alive() if self._device else (
            self.source.is_mtp or all(map(os.path.isdir, self.source.roots)))
        if not alive:
            raise BackupAborted('error_source_disconnected')

    def _report(self, file, index, count, force=False):
        now = time.monotonic()
        if not force and now - self._last_progress < 0.1:
            return
        self._last_progress = now
        elapsed = now - self._started
        self.progress.emit(BackupProgress(
            file.name, index, count, self._done_bytes, self._total_bytes,
            self._done_bytes / elapsed if elapsed > 1 else 0))
