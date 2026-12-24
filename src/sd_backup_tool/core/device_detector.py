# -*- coding: utf-8 -*-
"""
Watches for sources (memory cards, cameras, phones) and backup destinations.
"""

import logging
import os
import re
import shutil
from dataclasses import dataclass, replace
from threading import Event

from PyQt5.QtCore import QThread, pyqtSignal

from . import winutil, wpd

log = logging.getLogger(__name__)

POLL_SECONDS = 1.5

CARD, ACTION_CAMERA, CAMERA, PHONE, PORTABLE, FOLDER = (
    'card', 'action_camera', 'camera', 'phone', 'portable', 'folder')

# USB vendor id -> (brand, kind)
_VENDORS = {
    '2ca3': ('DJI', ACTION_CAMERA),
    '2672': ('GoPro', ACTION_CAMERA),
    '2e1a': ('Insta360', ACTION_CAMERA),
    '054c': ('Sony', CAMERA), '04a9': ('Canon', CAMERA), '04b0': ('Nikon', CAMERA),
    '04cb': ('Fujifilm', CAMERA), '04da': ('Panasonic', CAMERA), '07b4': ('Olympus', CAMERA),
    '05ac': ('Apple', PHONE), '04e8': ('Samsung', PHONE), '18d1': ('Google', PHONE),
    '2717': ('Xiaomi', PHONE), '12d1': ('Huawei', PHONE), '22d9': ('OPPO', PHONE),
    '2d95': ('vivo', PHONE), '2a70': ('OnePlus', PHONE), '22b8': ('Motorola', PHONE),
}
_ACTION_CAMERA_NAMES = re.compile(r'\b(dji|osmo|gopro|hero ?\d|insta360)', re.IGNORECASE)

_ACTION_CAMERA_LABELS = re.compile(r'internal[ _]?storage$|sd_card$|osmo|dji', re.IGNORECASE)


@dataclass(frozen=True)
class Source:
    id: str            # Drive root, folder path or device id
    name: str          # May be empty for an unlabelled card
    kind: str
    is_mtp: bool = False
    roots: tuple = ()  # Folders to scan; a camera can have two (internal and card)
    serials: tuple = ()  # Volume serials, so that a swapped card counts as new
    brand: str = ''    # Only for drives provided by a known camera
    usb_id: str = ''


@dataclass(frozen=True)
class Destination:
    root: str
    label: str
    total: int
    free: int


def describe_portable_device(pnp_id, name, manufacturer=''):
    """Build a Source with a friendly name and kind for an MTP/PTP device."""
    brand, kind = _VENDORS.get(wpd.usb_vendor_id(pnp_id), ('', PORTABLE))
    if _ACTION_CAMERA_NAMES.search(f'{manufacturer} {name}'):
        kind = ACTION_CAMERA
    # Some cameras only call themselves "MTP Device": say who made it.
    if not name or re.fullmatch(r'(mtp|usb|portable)?\s*(usb\s*)?device', name, re.IGNORECASE):
        name = brand or manufacturer or name
    elif brand and brand.lower() not in name.lower():
        name = f'{brand} {name}'
    return Source(pnp_id, name, kind, is_mtp=True)


def card_kind(root):
    """Recognise an action camera (or its card) from its DCIM folder names."""
    try:
        for entry in os.listdir(os.path.join(root, 'DCIM')):
            if re.match(r'DJI|\d{3}(_?DJI|GOPRO)|Camera0\d', entry, re.IGNORECASE):
                return ACTION_CAMERA
    except OSError:
        pass
    return CARD


def is_card(root, filesystem):
    """Removable media, or a fixed-type reader holding a camera-formatted card.

    External hard disks are "fixed" as well, so they must be FAT/exFAT and have the
    DCIM folder every camera creates.
    """
    kind = winutil.drive_type(root)
    if kind == winutil.DRIVE_REMOVABLE:
        return True
    return (kind == winutil.DRIVE_FIXED
            and root[0].upper() != os.environ.get('SystemDrive', 'C:')[0].upper()
            and filesystem in ('FAT', 'FAT32', 'EXFAT')
            and os.path.isdir(os.path.join(root, 'DCIM')))


def identify_drive(root, label, serial, filesystem):
    """Return a Source if the drive is a memory card or camera, otherwise None."""
    usb_id = winutil.usb_device_of_drive(root)
    brand, kind = _VENDORS.get(wpd.usb_vendor_id(usb_id), ('', ''))
    log.info('Drive %s label=%r type=%s filesystem=%s usb=%s',
             root, label, winutil.drive_type(root), filesystem, usb_id)
    source = Source(root, label, kind, roots=(root,), serials=(serial,), brand=brand, usb_id=usb_id)
    # Action camera makers sell no hard disks, so their drives always count, even an
    # internal storage that Windows reports as a fixed disk or that has no DCIM yet.
    # The label is a second clue, should a camera use another vendor's USB id.
    if kind == ACTION_CAMERA or (usb_id and _ACTION_CAMERA_LABELS.match(label)):
        return replace(source, kind=ACTION_CAMERA)
    if not is_card(root, filesystem):
        return None
    if kind == CAMERA and os.path.isdir(os.path.join(root, 'DCIM')):
        return source
    return replace(source, kind=card_kind(root), brand='')


def combine_storages(cards):
    """Merge the drives of one camera, e.g. an Osmo's InternalStorage and SD card."""
    cameras = {card.usb_id for card in cards
               if card.usb_id and (card.brand or card.kind == ACTION_CAMERA)}
    result, groups = [], {}
    for card in cards:
        if card.usb_id in cameras:
            groups.setdefault(card.usb_id, []).append(card)
        else:
            result.append(card)
    for usb_id, parts in groups.items():
        main = next(p for p in parts if p.brand or p.kind == ACTION_CAMERA)
        result.append(replace(
            main, id=usb_id, name=main.name if len(parts) == 1 else '',
            roots=tuple(p.id for p in parts), serials=tuple(p.serials[0] for p in parts)))
    return result


class DeviceDetector(QThread):
    """Polls on a background thread and reports only changes."""

    source_connected = pyqtSignal(object)      # Source
    source_removed = pyqtSignal(str)           # Source.id
    destinations_changed = pyqtSignal(object)  # list[Destination]

    def __init__(self, parent=None):
        super().__init__(parent)
        self._wake = Event()
        self._stopping = False
        self._refresh = True
        self._sources = {}
        self._drive_cache = {}  # root -> (volume serial, Source or None)
        self._known_drives = None

    def refresh(self):
        """Re-check everything now, including free space."""
        self._refresh = True
        self._wake.set()

    def stop(self):
        self._stopping = True
        self._wake.set()
        self.wait()

    def run(self):
        winutil.suppress_missing_disk_dialogs()
        with wpd.com_apartment():
            try:
                manager = wpd.DeviceManager()
            except OSError:
                log.exception('Windows Portable Devices is unavailable; only drives are detected')
                manager = None
            while not self._stopping:
                self._wake.clear()
                try:
                    self._poll(manager)
                except Exception:
                    log.exception('Device check failed')
                self._wake.wait(POLL_SECONDS)
            if manager:
                manager.close()

    def _poll(self, manager):
        refresh, self._refresh = self._refresh, False
        if refresh:
            self._drive_cache.clear()
        drives = winutil.logical_drives()
        current = self._find_cards(drives)
        current.update(self._find_portable(manager))

        for source_id, source in self._sources.items():
            if current.get(source_id) != source:
                log.info('Removed: %s', source)
                self.source_removed.emit(source_id)
        for source_id, source in current.items():
            if self._sources.get(source_id) != source:
                log.info('Connected: %s', source)
                self.source_connected.emit(source)
        sources_changed = current != self._sources
        self._sources = current

        # Free space is only read on changes, so sleeping disks are left alone.
        if refresh or sources_changed or drives != self._known_drives:
            self._known_drives = drives
            self.destinations_changed.emit(self._find_destinations(drives, current))

    def _find_cards(self, drives):
        cards = []
        for root in drives:
            cached = self._drive_cache.get(root)
            removable = winutil.drive_type(root) == winutil.DRIVE_REMOVABLE
            # A card reader keeps its letter while cards change; fixed disks do not.
            if cached is None or removable:
                info = winutil.volume_info(root)
                if info is None:
                    self._drive_cache.pop(root, None)
                    continue
                if cached is None or cached[0] != info[1]:
                    cached = self._drive_cache[root] = (info[1], identify_drive(root, *info))
            if cached[1]:
                cards.append(cached[1])
        for root in set(self._drive_cache) - set(drives):
            del self._drive_cache[root]
        return {source.id: source for source in combine_storages(cards)}

    def _find_portable(self, manager):
        if manager is None:
            return {}
        known = {i: s for i, s in self._sources.items() if s.is_mtp}
        try:
            ids = manager.device_ids()
        except OSError as error:
            log.warning('Could not list portable devices: %s', error)
            return known  # A hiccup is not a disconnection
        return {
            i: known.get(i) or describe_portable_device(i, manager.name(i), manager.manufacturer(i))
            for i in ids if not wpd.is_drive_letter_device(i)
        }

    @staticmethod
    def _find_destinations(drives, sources):
        result = []
        used = {root for source in sources.values() for root in source.roots}
        for root in drives:
            if root in used or winutil.drive_type(root) != winutil.DRIVE_FIXED:
                continue
            try:
                usage = shutil.disk_usage(root)
            except OSError:
                continue
            info = winutil.volume_info(root)
            result.append(Destination(root, info[0] if info else '', usage.total, usage.free))
        return result
