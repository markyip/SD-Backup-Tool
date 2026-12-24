import os
import shutil
import tempfile
import unittest
from unittest import mock

from helpers import DJI_ID, dji_camera, wait_until

from PyQt5.QtCore import QSettings

from sd_backup_tool.core import device_detector as dd, wpd
from sd_backup_tool.core.device_detector import Destination, Source
from sd_backup_tool.ui import main_window
from sd_backup_tool.ui.main_window import MainWindow, State

GB = 1024 ** 3
DJI = Source(DJI_ID, 'DJI Osmo Action 4', dd.ACTION_CAMERA, is_mtp=True)


class WindowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        ini = os.path.join(self.temp, 'settings.ini')
        self.camera = dji_camera()
        for patcher in (
                mock.patch.object(main_window, 'QSettings',
                                  lambda *a: QSettings(ini, QSettings.IniFormat)),
                mock.patch.object(wpd, 'Device', self.camera)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.window = MainWindow()
        self.addCleanup(self.window.scanner.shutdown)

    def connect_camera(self):
        self.window._on_destinations_changed([Destination(self.temp, 'Backup', 100 * GB, 50 * GB)])
        self.window._on_source_connected(DJI)
        wait_until(lambda: self.window.state == State.READY)

    def test_plug_in_back_up_unplug(self):
        w = self.window
        self.assertFalse(w.start_button.isEnabled())
        self.connect_camera()
        self.assertTrue(w.start_button.isEnabled())
        w._on_start()
        w._on_source_connected(Source('X:\\', '', dd.CARD, roots=('X:\\',)))  # Must not disturb the backup
        self.assertEqual(w.source, DJI)
        wait_until(lambda: w.state == State.FINISHED)
        self.assertEqual((w.result.copied, w.result.error), (3, ''))
        self.assertIn('已複製 3 個檔案', w.action_text.text())
        w._on_source_removed(DJI_ID)
        self.assertEqual(w.state, State.FINISHED)  # The result stays readable
        self.assertIsNone(w.source)

    def test_unplug_during_scan(self):
        self.window._on_source_connected(DJI)
        self.window._on_source_removed(DJI_ID)
        self.assertEqual(self.window.state, State.NO_SOURCE)
        self.assertFalse(self.window.start_button.isEnabled())

    def test_every_state_renders_in_every_language(self):
        self.connect_camera()
        w = self.window
        w.scan_error = 'scan_failed_no_access'
        for _ in range(2):
            w._on_switch_language()
            for state in State:
                if state != State.FINISHED:
                    w._set_state(state)
        for result in (dict(copied=2, skipped=1), dict(cancelled=True), dict(failed=['a', 'b']),
                       dict(error='error_insufficient_space', error_args=('2 GB', '1 GB')),
                       *(dict(error=f'error_{e}') for e in (
                           'unexpected', 'disk_full', 'source_disconnected', 'destination_disconnected'))):
            w.result = main_window_result(**result)
            w._set_state(State.FINISHED)


def main_window_result(**values):
    from sd_backup_tool.core.backup_worker import BackupResult
    return BackupResult(**values)


if __name__ == '__main__':
    unittest.main()
