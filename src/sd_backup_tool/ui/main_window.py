# -*- coding: utf-8 -*-
"""
Main window: 1. copy from, 2. back up to, 3. start.

All state lives in a few attributes; every change ends in _render(), which is the
only place that decides what is shown.
"""

import logging
import os
from enum import Enum, auto

from PyQt5.QtCore import QSettings, Qt
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..core import device_detector as devices
from ..core.backup_worker import SPACE_RESERVE, BackupWorker
from ..core.device_detector import DeviceDetector, Source
from ..core.file_scanner import FileScanner
from ..core.media import PHOTO, RAW, VIDEO, format_size
from ..locales import LanguageManager
from . import theme
from .drive_tile_widget import DriveSelectionWidget

log = logging.getLogger(__name__)

CONTENT_WIDTH = 1080
_ICONS = {devices.CARD: '💾', devices.ACTION_CAMERA: '🎥', devices.CAMERA: '📷',
          devices.PHONE: '📱', devices.PORTABLE: '🔌', devices.FOLDER: '📁'}


class State(Enum):
    NO_SOURCE = auto()
    SCANNING = auto()
    WAITING = auto()      # Device is locked or in charge-only mode
    SCAN_FAILED = auto()
    READY = auto()
    BACKING_UP = auto()
    FINISHED = auto()


def _label(name, wrap=False):
    label = QLabel()
    label.setObjectName(name)
    label.setWordWrap(wrap)
    label.setTextFormat(Qt.PlainText)  # Device and file names are not markup
    return label


class MainWindow(QMainWindow):
    def __init__(self, language=None):
        super().__init__()
        self.settings = QSettings('SDBackupTool', 'PhotoVideoBackupTool')
        self.lang = LanguageManager(language or self.settings.value('language', ''))

        self.state = State.NO_SOURCE
        self.sources = {}          # id -> Source, in order of connection
        self.source = None
        self.files = []
        self.unreadable = 0
        self.scan_count = 0
        self.scan_error = ''
        self.destinations = []
        self.destination = ''
        self.result = None
        self.worker = None

        self._build()
        self._retranslate()

        self.scanner = FileScanner(self)
        self.scanner.progress.connect(self._on_scan_progress)
        self.scanner.waiting_for_access.connect(self._on_waiting)
        self.scanner.completed.connect(self._on_scan_completed)
        self.scanner.failed.connect(self._on_scan_failed)

        self.detector = DeviceDetector(self)
        self.detector.source_connected.connect(self._on_source_connected)
        self.detector.source_removed.connect(self._on_source_removed)
        self.detector.destinations_changed.connect(self._on_destinations_changed)

    def start(self):
        """Begin watching for devices."""
        self.detector.start()

    # -- Layout ------------------------------------------------------------

    def _build(self):
        self.setWindowIcon(QIcon(theme.asset_path('icon.ico')))
        self.setMinimumSize(760, 600)
        self.resize(1120, 800)

        page = QWidget()
        page.setObjectName('page')
        content = QWidget()
        content.setObjectName('page')
        content.setMaximumWidth(CONTENT_WIDTH)
        content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        centered = QHBoxLayout(page)
        centered.setContentsMargins(24, 20, 24, 20)
        centered.addStretch()
        centered.addWidget(content, 100)
        centered.addStretch()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(18)

        self.title = _label('title')
        self.refresh_button = QPushButton(clicked=self._on_refresh)
        self.language_button = QPushButton(clicked=self._on_switch_language)
        header = QHBoxLayout()
        header.addWidget(self.title)
        header.addStretch()
        header.addWidget(self.refresh_button)
        header.addWidget(self.language_button)
        column.addLayout(header)
        column.addWidget(self._build_source_card())
        column.addWidget(self._build_destination_card())
        column.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(page)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(scroll, 1)
        layout.addWidget(self._build_action_bar())
        self.setCentralWidget(body)

    def _card(self, number):
        card = QFrame()
        card.setObjectName('card')
        layout = QVBoxLayout(card)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(16)
        step = _label('stepNumber')
        step.setText(str(number))
        step.setFixedSize(34, 34)
        step.setAlignment(Qt.AlignCenter)
        title = _label('stepTitle')
        header = QHBoxLayout()
        header.setSpacing(12)
        header.addWidget(step)
        header.addWidget(title)
        header.addStretch()
        layout.addLayout(header)
        return card, layout, header, title

    def _build_source_card(self):
        card, layout, header, self.source_title = self._card(1)
        self.source_selector = QComboBox()
        self.source_selector.activated.connect(self._on_source_chosen)
        self.rescan_button = QPushButton(clicked=self._scan)
        self.folder_button = QPushButton(clicked=self._on_choose_folder)
        header.addWidget(self.rescan_button)
        header.addWidget(self.folder_button)
        layout.addWidget(self.source_selector)

        self.device_icon = _label('deviceIcon')
        self.device_icon.setFixedWidth(72)
        self.device_icon.setAlignment(Qt.AlignCenter)
        self.device_name = _label('deviceName', wrap=True)
        self.device_status = _label('body', wrap=True)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(self.device_name)
        text.addWidget(self.device_status)
        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(self.device_icon)
        row.addLayout(text, 1)
        layout.addLayout(row)

        self.counts = QWidget()
        counts = QHBoxLayout(self.counts)
        counts.setContentsMargins(88, 0, 0, 0)
        self.count_values, self.count_names = {}, {}
        for key in ('photos', 'videos', 'raw_files', 'total_size'):
            value, name = _label('countValue'), _label('countName')
            self.count_values[key], self.count_names[key] = value, name
            cell = QVBoxLayout()
            cell.setSpacing(0)
            cell.addWidget(value)
            cell.addWidget(name)
            counts.addLayout(cell, 1)
        layout.addWidget(self.counts)
        return card

    def _build_destination_card(self):
        card, layout, _, self.destination_title = self._card(2)
        self.drives = DriveSelectionWidget(self.lang)
        self.drives.drive_selected.connect(self._on_drive_selected)
        layout.addWidget(self.drives)
        self.destination_card = card
        return card

    def _build_action_bar(self):
        bar = QFrame()
        bar.setObjectName('actionBar')
        outer = QHBoxLayout(bar)
        outer.setContentsMargins(24, 16, 24, 18)
        outer.addStretch()
        content = QWidget()
        content.setMaximumWidth(CONTENT_WIDTH)
        outer.addWidget(content, 100)
        outer.addStretch()

        self.action_title = _label('resultTitle', wrap=True)
        self.action_text = _label('body', wrap=True)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(14)
        self.progress_detail = _label('hint')
        text = QVBoxLayout()
        text.setSpacing(6)
        text.addStretch()
        for widget in (self.action_title, self.action_text, self.progress_bar, self.progress_detail):
            text.addWidget(widget)
        text.addStretch()

        self.open_button = QPushButton(clicked=self._on_open_folder)
        self.cancel_button = QPushButton(clicked=self._on_cancel)
        self.start_button = QPushButton(clicked=self._on_start)
        self.start_button.setObjectName('primary')
        row = QHBoxLayout(content)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        row.addLayout(text, 1)
        for button in (self.open_button, self.cancel_button, self.start_button):
            button.setMinimumHeight(64)
            row.addWidget(button)
        bar.setMinimumHeight(118)
        return bar

    def _retranslate(self):
        get = self.lang.get
        self.setWindowTitle(get('window_title'))
        self.title.setText(get('window_title'))
        self.refresh_button.setText(get('refresh'))
        self.language_button.setText(LanguageManager(self.lang.next_language()).get('language_name'))
        self.source_title.setText(get('source_title'))
        self.source_selector.setAccessibleName(get('choose_source'))
        self.rescan_button.setText(get('rescan'))
        self.folder_button.setText(get('choose_folder'))
        for key, label in self.count_names.items():
            label.setText(get(key))
        self.destination_title.setText(get('destination_title'))
        self.open_button.setText(get('open_folder'))
        self.cancel_button.setText(get('cancel'))
        self._render()

    # -- Rendering ---------------------------------------------------------

    def _set_state(self, state):
        self.state = state
        self._render()

    def _render(self):
        busy = self.state == State.BACKING_UP
        self.refresh_button.setEnabled(not busy)
        self.language_button.setEnabled(not busy)
        self.folder_button.setEnabled(not busy)
        self.source_selector.setEnabled(not busy)
        self.destination_card.setEnabled(not busy)
        self.rescan_button.setVisible(
            self.state in (State.SCAN_FAILED, State.READY, State.FINISHED) and self.source is not None)
        self._render_source()
        self._render_drives()
        self._render_action(busy)

    def _source_name(self, source):
        kind = self.lang.get(f'kind_{source.kind}')
        if source.is_mtp:
            return source.name or kind
        if source.kind == devices.FOLDER:
            return source.id
        name = f'{source.brand} {kind}' if source.brand else source.name or kind
        return f'{name} ({" ".join(root[:2] for root in source.roots)})'

    def _render_source(self):
        get = self.lang.get
        self.source_selector.setVisible(len(self.sources) > 1)
        self.source_selector.clear()
        for source in self.sources.values():
            self.source_selector.addItem(
                f'{get("kind_" + source.kind)}: {self._source_name(source)}', source.id)
        if self.source:
            self.source_selector.setCurrentIndex(self.source_selector.findData(self.source.id))

        self.device_icon.setText(_ICONS[self.source.kind] if self.source else '🔍')
        self.device_name.setText(self._source_name(self.source) if self.source else get('no_source'))

        text, tone = '', ''
        if self.state == State.NO_SOURCE:
            text = get('no_source_hint')
        elif self.state == State.SCANNING:
            text = get('scanning', self.scan_count)
        elif self.state == State.WAITING:
            kind = self.source.kind if self.source.kind in (devices.ACTION_CAMERA, devices.PHONE) else 'other'
            text, tone = get(f'waiting_{kind}'), 'warning'
        elif self.state == State.SCAN_FAILED:
            text, tone = get(self.scan_error), 'danger'
        elif self.unreadable:
            text, tone = get('found_unreadable', len(self.files), self.unreadable), 'warning'
        elif self.files:
            text = get('found', len(self.files))
        elif self.source:
            text = get('nothing_found')
        self.device_status.setText(text)
        theme.set_tone(self.device_status, tone)

        self.counts.setVisible(bool(self.files))
        kinds = [file.kind for file in self.files]
        for key, kind in (('photos', PHOTO), ('videos', VIDEO), ('raw_files', RAW)):
            self.count_values[key].setText(f'{kinds.count(kind):,}')
        self.count_values['total_size'].setText(format_size(self._total_size()))

    def _total_size(self):
        return sum(file.size for file in self.files)

    def _render_drives(self):
        required = self._total_size() + SPACE_RESERVE if self.files else 0
        self.drives.show_drives(self.destinations, self.destination, required)

    def _render_action(self, busy):
        get = self.lang.get
        finished = self.state == State.FINISHED
        self.progress_bar.setVisible(busy)
        self.progress_detail.setVisible(busy)
        self.cancel_button.setVisible(busy)
        self.start_button.setVisible(not busy)
        self.open_button.setVisible(finished and self.result.copied + self.result.skipped > 0)
        self.action_title.setVisible(finished)
        if busy:
            return

        ready = bool(self.state in (State.READY, State.FINISHED) and self.files and self.destination)
        # After a complete backup, "Open folder" is the natural next step.
        self.start_button.setVisible(not finished or not self._succeeded())
        self.start_button.setEnabled(ready)
        self.start_button.setText(
            get('start_backup_count', f'{len(self.files):,}') if self.files else get('start_backup'))
        if finished:
            title, tone, text = self._describe_result()
            self.action_title.setText(title)
            theme.set_tone(self.action_title, tone)
            self.action_text.setText(text)
        elif self.state in (State.SCANNING, State.WAITING):
            self.action_text.setText(get('hint_scanning'))
        elif not self.files:
            self.action_text.setText(get('hint_connect'))
        else:
            self.action_text.setText(get('hint_ready' if self.destination else 'hint_destination'))

    def _succeeded(self):
        return not (self.result.error or self.result.cancelled or self.result.failed)

    def _describe_result(self):
        get, result = self.lang.get, self.result
        counts = []
        if result.copied:
            counts.append(get('done_copied', result.copied))
        if result.skipped:
            counts.append(get('done_skipped', result.skipped))
        if result.error:
            text = [get(result.error, *result.error_args)] + counts
            if result.error != 'error_insufficient_space':
                text.append(get('error_resume'))
            return get('error_title'), 'danger', ' '.join(text)
        if result.cancelled:
            return get('cancelled_title'), 'warning', ' '.join(counts + [get('error_resume')])
        if result.failed:
            names = ', '.join(result.failed[:3]) + ('…' if len(result.failed) > 3 else '')
            counts.append(get('partial_failed', len(result.failed), names))
            return get('partial_title'), 'danger', ' '.join(counts)
        if not result.copied:
            counts = [get('done_nothing_new')]
        if self.source and self.source.kind != devices.FOLDER:
            counts.append(get('done_unplug'))
        return get('done_title'), 'success', ' '.join(counts)

    # -- Sources -----------------------------------------------------------

    def _on_source_connected(self, source):
        self.sources[source.id] = source
        if self.state == State.BACKING_UP:
            self._render()  # Offer it afterwards; never disturb a running backup
        else:
            self._use_source(source)

    def _on_source_removed(self, source_id):
        self.sources.pop(source_id, None)
        if self.state == State.BACKING_UP or not self.source or self.source.id != source_id:
            self._render()
            return
        self._source_gone()

    def _source_gone(self):
        """The active source was unplugged while no backup was running."""
        self.scanner.cancel()
        self.source = None
        self.files, self.unreadable = [], 0
        if self.state == State.FINISHED:
            self._render()  # Keep the result visible after unplugging
        elif self.sources:
            self._use_source(list(self.sources.values())[-1])
        else:
            self._set_state(State.NO_SOURCE)

    def _use_source(self, source):
        self.source = source
        self._scan()

    def _on_source_chosen(self, index):
        source = self.sources.get(self.source_selector.itemData(index))
        if source and source != self.source:
            self._use_source(source)

    def _on_choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, self.lang.get('choose_folder'))
        if not path or self.state == State.BACKING_UP:
            return
        path = os.path.normpath(path)
        source = self.sources.get(path) or Source(path, '', devices.FOLDER, roots=(path,))
        self.sources[path] = source
        self._use_source(source)

    def _scan(self):
        self.files, self.unreadable, self.scan_count = [], 0, 0
        self.result = None
        self.source = self.sources.get(self.source.id, self.source)
        self._set_state(State.SCANNING)
        self.scanner.start(self.source)

    def _on_scan_progress(self, count, _size):
        self.scan_count = count
        if self.state != State.SCANNING:
            self._set_state(State.SCANNING)
        else:
            self.device_status.setText(self.lang.get('scanning', count))

    def _on_waiting(self):
        self._set_state(State.WAITING)

    def _on_scan_completed(self, files, unreadable):
        self.files, self.unreadable = files, unreadable
        self._pick_destination()
        self._set_state(State.READY)

    def _on_scan_failed(self, error):
        self.scan_error = error
        self._set_state(State.SCAN_FAILED)

    # -- Destinations ------------------------------------------------------

    def _on_destinations_changed(self, destinations):
        self.destinations = destinations
        if self.state != State.BACKING_UP:
            self._pick_destination()
        self._render()

    def _pick_destination(self):
        """Keep the current or last used disk; otherwise choose a sensible one."""
        available = {d.root: d for d in self.destinations
                     if not (self.source and d.root in self.source.roots)}
        if self.destination in available:
            return
        last = self.settings.value('last_destination', '')
        if last in available:
            self.destination = last
            return
        # Prefer a disk other than Windows' own, with room, and the most free space.
        system = os.environ.get('SystemDrive', 'C:')[0].upper()
        needed = self._total_size() + SPACE_RESERVE
        best = max(available.values(), default=None,
                   key=lambda d: (d.free >= needed, d.root[0] != system, d.free))
        self.destination = best.root if best else ''

    def _on_drive_selected(self, root):
        self.destination = root
        self.settings.setValue('last_destination', root)
        if self.state == State.FINISHED:
            self._set_state(State.READY if self.files else State.NO_SOURCE)
        else:
            self._render()

    # -- Backup ------------------------------------------------------------

    def _on_start(self):
        if self.state not in (State.READY, State.FINISHED) or not (self.files and self.destination):
            return
        self.settings.setValue('last_destination', self.destination)
        self.result = None
        self.progress_bar.setRange(0, 0)  # Busy indicator until copying starts
        self.action_text.setText(self.lang.get('preparing'))
        self.progress_detail.setText('')
        self.cancel_button.setText(self.lang.get('cancel'))
        self.cancel_button.setEnabled(True)
        self.worker = BackupWorker(self.source, self.files, self.destination, self)
        self.worker.progress.connect(self._on_backup_progress)
        self.worker.completed.connect(self._on_backup_completed)
        self.worker.finished.connect(self.worker.deleteLater)
        self._set_state(State.BACKING_UP)
        self.worker.start()

    def _on_backup_progress(self, p):
        get = self.lang.get
        self.progress_bar.setRange(0, 1000)
        self.progress_bar.setValue(round(1000 * p.bytes_done / p.bytes_total) if p.bytes_total else 0)
        self.action_text.setText(get('progress', p.files_done + 1, p.files_total, p.file_name))
        if p.speed and p.bytes_total:
            seconds = max(0, p.bytes_total - p.bytes_done) / p.speed
            left = get('seconds_left') if seconds < 60 else get('minutes_left', round(seconds / 60))
            self.progress_detail.setText(get(
                'progress_speed', format_size(p.bytes_done), format_size(p.bytes_total),
                format_size(p.speed), left))

    def _on_cancel(self):
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText(self.lang.get('cancelling'))
        if self.worker:
            self.worker.stop()

    def _on_backup_completed(self, result):
        self.worker = None
        self.result = result
        self._set_state(State.FINISHED)
        if self.source and self.source.id not in self.sources:
            self._source_gone()  # It was unplugged during the backup
        elif self.source and set(self.sources[self.source.id].roots) > set(self.source.roots):
            # The camera's second storage appeared meanwhile: it still needs a backup.
            self._use_source(self.sources[self.source.id])
        self.detector.refresh()  # Update free space
        QApplication.alert(self)  # Flash the taskbar if another window is in use

    def _on_open_folder(self):
        try:
            os.startfile(self.result.folder)
        except OSError:
            log.exception('Could not open %s', self.result.folder)

    # -- Window ------------------------------------------------------------

    def _on_refresh(self):
        self.detector.refresh()

    def _on_switch_language(self):
        self.lang.current = self.lang.next_language()
        self.settings.setValue('language', self.lang.current)
        self._retranslate()

    def closeEvent(self, event):
        if self.worker:
            box = QMessageBox(QMessageBox.Warning, self.lang.get('close_title'),
                              self.lang.get('close_message'), parent=self)
            stop = box.addButton(self.lang.get('close_stop'), QMessageBox.DestructiveRole)
            keep = box.addButton(self.lang.get('close_continue'), QMessageBox.RejectRole)
            box.setDefaultButton(keep)
            box.setEscapeButton(keep)
            box.exec_()
            if box.clickedButton() is not stop:
                event.ignore()
                return
            if self.worker:  # It may have finished while the question was open
                self.worker.stop()
                self.worker.wait()
        self.scanner.shutdown()
        self.detector.stop()
        event.accept()
