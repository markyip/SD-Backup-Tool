# -*- coding: utf-8 -*-
"""Launcher for running from source and for the packaged executable."""

import os
import sys

if not getattr(sys, 'frozen', False):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src'))


def show_startup_error():
    """There is no console in the packaged app, so show a message box."""
    import ctypes
    import traceback
    ctypes.windll.user32.MessageBoxW(
        None, traceback.format_exc()[-1500:],
        '相片影片備份工具無法啟動 / The backup tool could not start', 0x10)


if __name__ == '__main__':
    try:
        from sd_backup_tool.__main__ import main
        exit_code = main()
    except Exception:
        show_startup_error()
        exit_code = 1
    sys.exit(exit_code)
