# -*- coding: utf-8 -*-
"""Colours and stylesheet. Large type and strong contrast for older users."""

import os
import sys

from PyQt5.QtGui import QColor, QFont, QPalette


def asset_path(name):
    base = getattr(sys, '_MEIPASS', None) or os.path.abspath(
        os.path.join(os.path.dirname(__file__), '..', '..', '..'))
    return os.path.join(base, 'assets', name).replace('\\', '/')


INK = '#17212B'
MUTED = '#52606D'
PAGE = '#EEF2F5'
CARD = '#FFFFFF'
LINE = '#CBD5DE'
ACCENT = '#0B5FA5'
ACCENT_DARK = '#084A82'
SUCCESS = '#1B7A43'
WARNING = '#9A5200'
DANGER = '#B3261E'

# One fixed colour per drive letter, so a disk always looks the same.
DRIVE_COLORS = ['#0B5FA5', '#1B7A43', '#9A5200', '#7A3E9D', '#A6305A', '#0F6E74']

STYLESHEET = f"""
* {{ color: {INK}; }}
QMainWindow, QScrollArea, #page {{ background: {PAGE}; border: none; }}
#card, #actionBar {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
#actionBar {{ border-radius: 0; border-width: 1px 0 0 0; }}
QLabel {{ background: transparent; border: none; }}
#title {{ font-size: 26px; font-weight: bold; }}
#stepNumber {{ background: {INK}; color: white; border-radius: 17px;
               font-size: 18px; font-weight: bold; }}
#stepTitle {{ font-size: 21px; font-weight: bold; }}
#deviceName {{ font-size: 23px; font-weight: bold; }}
#body {{ font-size: 17px; }}
#hint {{ font-size: 16px; color: {MUTED}; }}
#countValue {{ font-size: 25px; font-weight: bold; }}
#countName {{ font-size: 15px; color: {MUTED}; }}
#deviceIcon {{ font-family: "Segoe UI Emoji"; font-size: 44px; }}
#resultTitle {{ font-size: 22px; font-weight: bold; }}
[tone="success"] {{ color: {SUCCESS}; }}
[tone="warning"] {{ color: {WARNING}; }}
[tone="danger"] {{ color: {DANGER}; }}

QPushButton {{ background: {CARD}; border: 2px solid {LINE}; border-radius: 10px;
               padding: 9px 18px; font-size: 16px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:pressed {{ background: {PAGE}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #7B8794; background: {PAGE}; border-color: {LINE}; }}
#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white;
            font-size: 24px; font-weight: bold; padding: 14px 40px; }}
#primary:hover, #primary:pressed {{ background: {ACCENT_DARK}; }}
#primary:focus {{ border-color: {INK}; }}
#primary:disabled {{ background: #DCE3E9; border-color: #DCE3E9; color: #5F6C78; }}

#drive {{ text-align: left; padding: 0; border-radius: 12px; }}
#drive:checked {{ border: 3px solid {ACCENT}; background: #EAF3FB; }}
#driveName {{ font-size: 18px; font-weight: bold; }}
#driveSpace {{ font-size: 15px; color: {MUTED}; }}
#driveCheck {{ font-size: 24px; font-weight: bold; color: {ACCENT}; }}

QProgressBar {{ background: #DCE3E9; border: none; border-radius: 6px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}
QComboBox {{ background: {CARD}; border: 2px solid {LINE}; border-radius: 10px;
             padding: 8px 14px; font-size: 17px; }}
QComboBox::drop-down {{ border: none; width: 40px; }}
QComboBox::down-arrow {{ image: url("{asset_path('arrow.png')}"); width: 16px; height: 16px; }}
QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {CARD}; font-size: 16px;
             selection-background-color: {ACCENT}; selection-color: white; }}
QMessageBox, QMessageBox QLabel {{ background: {CARD}; font-size: 17px; }}
QScrollBar:vertical {{ background: transparent; width: 14px; }}
QScrollBar::handle:vertical {{ background: #A9B5C0; min-height: 40px; border-radius: 7px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def apply(app):
    """Use one look everywhere, whatever the Windows theme or dark mode is."""
    app.setStyle('Fusion')
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(PAGE))
    palette.setColor(QPalette.Base, QColor(CARD))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        palette.setColor(role, QColor(INK))
    app.setPalette(palette)
    app.setFont(QFont('Microsoft JhengHei UI', 12))
    app.setStyleSheet(STYLESHEET)


def set_tone(widget, tone=''):
    """Recolour a label: '', 'success', 'warning' or 'danger'."""
    if widget.property('tone') != tone:
        widget.setProperty('tone', tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
