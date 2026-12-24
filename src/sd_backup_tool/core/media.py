# -*- coding: utf-8 -*-
"""Media file rules shared by the scanner and the backup worker."""

import os
import re
from dataclasses import dataclass
from datetime import datetime

PHOTO, VIDEO, RAW = 'photo', 'video', 'raw'

_EXTENSIONS = {
    PHOTO: {'.jpg', '.jpeg', '.png', '.bmp', '.gif', '.heic', '.heif', '.hif', '.webp',
            '.tiff', '.tif', '.insp'},
    RAW: {'.cr2', '.cr3', '.crw', '.nef', '.arw', '.sr2', '.orf', '.rw2', '.dng',
          '.raf', '.pef', '.raw', '.gpr'},
    VIDEO: {'.mp4', '.mov', '.avi', '.mkv', '.mts', '.m2ts', '.wmv', '.flv',
            '.3gp', '.m4v', '.mpg', '.mpeg',
            '.360', '.insv', '.osv'},  # GoPro MAX, Insta360, DJI Osmo 360
}
_TYPE_BY_EXTENSION = {ext: kind for kind, exts in _EXTENSIONS.items() for ext in exts}

_FOLDERS = {PHOTO: 'Photos', VIDEO: 'Videos', RAW: 'Raw'}
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {f'{p}{i}' for p in ('COM', 'LPT') for i in range(1, 10)}


@dataclass
class MediaFile:
    name: str
    path: str          # Filesystem path, or display path on an MTP device
    size: int          # 0 when an MTP device does not report it
    kind: str
    date: datetime
    object_id: str = ''  # WPD object id; empty for filesystem files


def media_type(name):
    """Return PHOTO, VIDEO, RAW, or None for anything that is not backed up."""
    if name.startswith('._'):  # macOS resource forks, not real pictures
        return None
    return _TYPE_BY_EXTENSION.get(os.path.splitext(name)[1].lower())


def _make_date(*parts):
    try:
        date = datetime(*map(int, parts))
    except ValueError:
        return None
    return date if 1990 <= date.year <= 2100 else None


def date_from_path(path):
    """Date from a YYYY-MM-DD folder, as used by Sony cameras over MTP."""
    match = re.search(r'(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)', path)
    return _make_date(*match.groups()) if match else None


def date_from_name(name):
    """Date from names such as DJI_20250102153000_0001_D.MP4 or IMG_20250102_153000.jpg."""
    match = re.search(r'(?<!\d)(\d{4})(\d{2})(\d{2})[_-]?(\d{2})(\d{2})(\d{2})(?!\d)', name)
    if match:
        return _make_date(*match.groups())
    match = re.search(r'(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)', name)
    return _make_date(*match.groups()) if match else None


def safe_filename(name):
    """Make a device-supplied name safe to use as a single Windows file name."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name).rstrip(' .')
    if not name or os.path.splitext(name)[0].upper() in _RESERVED:
        name = '_' + name
    return name


def destination_path(file, base):
    """<base>/Photos_2025/01/02/<name>. This layout matches earlier versions."""
    return os.path.join(base, f'{_FOLDERS[file.kind]}_{file.date:%Y}',
                        f'{file.date:%m}', f'{file.date:%d}', safe_filename(file.name))


def format_size(size):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024:
            return f'{size:.0f} {unit}' if unit in ('B', 'KB') else f'{size:.1f} {unit}'
        size /= 1024
    return f'{size:.2f} TB'
