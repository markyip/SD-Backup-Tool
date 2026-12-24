# -*- coding: utf-8 -*-
"""Visual selection of the disk to back up to."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton,
    QVBoxLayout, QWidget)

from ..core.media import format_size
from . import theme

TILE_WIDTH = 320


class DriveTile(QPushButton):
    def __init__(self, drive, lang, required, parent=None):
        super().__init__(parent)
        self.root = drive.root
        self.setObjectName('drive')
        self.setCheckable(True)
        self.setMinimumHeight(96)
        self.setCursor(Qt.PointingHandCursor)

        letter = drive.root[0]
        color = theme.DRIVE_COLORS[ord(letter) % len(theme.DRIVE_COLORS)]
        badge = QLabel(letter)
        badge.setFixedSize(52, 52)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(f'background: {color}; color: white; border-radius: 10px;'
                            'font-size: 26px; font-weight: bold;')

        label = drive.label or lang.get('local_disk')
        name = QLabel(f'{label} ({letter}:)')
        name.setObjectName('driveName')
        enough = drive.free >= required
        space = lang.get('free_space', format_size(drive.free))
        if not enough:
            space += ' · ' + lang.get('space_may_be_short')
        space_label = QLabel(space)
        space_label.setObjectName('driveSpace')
        theme.set_tone(space_label, '' if enough else 'danger')
        if not enough:
            space_label.setStyleSheet(f'color: {theme.DANGER};')
        usage = QProgressBar()
        usage.setTextVisible(False)
        usage.setFixedHeight(8)
        usage.setRange(0, 1000)
        usage.setValue(round(1000 * (drive.total - drive.free) / drive.total) if drive.total else 0)
        usage.setStyleSheet('QProgressBar, QProgressBar::chunk { border-radius: 4px; }'
                            f'QProgressBar::chunk {{ background: {color}; }}')

        self._check = QLabel()
        self._check.setObjectName('driveCheck')
        self._check.setFixedWidth(28)
        self.toggled.connect(lambda on: self._check.setText('✓' if on else ''))

        text = QVBoxLayout()
        text.setSpacing(5)
        text.addWidget(name)
        text.addWidget(space_label)
        text.addWidget(usage)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 12, 12)
        layout.setSpacing(14)
        layout.addWidget(badge)
        layout.addLayout(text, 1)
        layout.addWidget(self._check)
        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAccessibleName(f'{name.text()}, {space}')


class DriveSelectionWidget(QWidget):
    drive_selected = pyqtSignal(str)  # Only when the user picks a disk

    def __init__(self, lang, parent=None):
        super().__init__(parent)
        self.lang = lang
        self.selected = ''
        self._drives = []
        self._required = 0
        self._tiles = []
        self._columns = 0
        self._layout = QGridLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(12)
        self._group = QButtonGroup(self)
        self._group.buttonClicked.connect(self._on_clicked)
        self._empty = QLabel()
        self._empty.setObjectName('body')

    def show_drives(self, drives, selected, required):
        """Show the disks; `required` is the number of bytes about to be copied."""
        state = (drives, required, self.lang.current)
        if state != (self._drives, self._required, getattr(self, '_language', None)):
            self._drives, self._required, self._language = state
            for tile in self._tiles:
                self._group.removeButton(tile)
                self._layout.removeWidget(tile)
                tile.hide()
                tile.deleteLater()
            self._tiles = [DriveTile(drive, self.lang, required, self) for drive in drives]
            for tile in self._tiles:
                self._group.addButton(tile)
            self._empty.setText('' if drives else self.lang.get('no_destination'))
            self._columns = 0
            self._arrange()
        self.selected = selected
        self._group.setExclusive(False)
        for tile in self._tiles:
            tile.setChecked(tile.root == selected)
        self._group.setExclusive(True)

    def _on_clicked(self, tile):
        self.selected = tile.root
        self.drive_selected.emit(tile.root)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self):
        columns = max(1, self.width() // TILE_WIDTH)
        if columns == self._columns:
            return
        for column in range(self._layout.columnCount()):
            self._layout.setColumnStretch(column, 0)
        self._columns = columns
        for index, tile in enumerate(self._tiles):
            self._layout.addWidget(tile, index // columns, index % columns)
        for column in range(columns):
            self._layout.setColumnStretch(column, 1)
        self._empty.setVisible(not self._tiles)
        if not self._tiles:
            self._layout.addWidget(self._empty, 0, 0)
