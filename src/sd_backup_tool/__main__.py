# -*- coding: utf-8 -*-
"""Program entry point."""

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from . import __version__
from .core import winutil
from .locales import TEXTS
from .ui import theme
from .ui.main_window import MainWindow

MUTEX_NAME = 'SDBackupTool_Running'  # Also in installer.iss (AppMutex)
LOG_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')),
                       'SDBackupTool', 'logs')


def setup_logging():
    handlers = []
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handlers.append(RotatingFileHandler(
            os.path.join(LOG_DIR, 'backup.log'), maxBytes=1_000_000, backupCount=2,
            encoding='utf-8'))
    except OSError:
        pass  # Backups matter more than logs
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format='%(asctime)s %(levelname)s %(name)s: %(message)s')
    sys.excepthook = lambda *exc: logging.critical('Unhandled error', exc_info=exc)


def main():
    requested = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('SD_BACKUP_LANG')
    language = requested if requested in TEXTS else None

    mutex = winutil.acquire_single_instance(MUTEX_NAME)
    if mutex is None:
        winutil.activate_window([texts['window_title'] for texts in TEXTS.values()])
        return 0

    setup_logging()
    logging.info('Starting version %s', __version__)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationVersion(__version__)
    theme.apply(app)

    window = MainWindow(language)
    window.showMaximized()
    window.start()
    return app.exec_()


if __name__ == '__main__':
    sys.exit(main())
