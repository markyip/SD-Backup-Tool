import os
import shutil
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from helpers import DJI_ID, dji_camera, file, folder, wait_until

from sd_backup_tool.core import backup_worker, device_detector as dd, file_scanner, media, winutil, wpd
from sd_backup_tool.core.backup_worker import BackupWorker
from sd_backup_tool.core.device_detector import DeviceDetector, Source, describe_portable_device
from sd_backup_tool.core.file_scanner import FileScanner
from sd_backup_tool.locales import TEXTS

DJI = Source(DJI_ID, 'DJI Osmo Action 4', dd.ACTION_CAMERA, is_mtp=True)


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)
        self.src = os.path.join(self.temp, 'src')
        self.dst = os.path.join(self.temp, 'dst')
        os.mkdir(self.src)
        os.mkdir(self.dst)

    def write(self, path, data=b'data', when=datetime(2025, 1, 2, 3, 4)):
        path = os.path.join(self.src, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)
        os.utime(path, (when.timestamp(),) * 2)
        return path

    def scan(self, source):
        scanner, done = FileScanner(), []
        scanner.completed.connect(lambda files, unreadable: done.append(files))
        scanner.failed.connect(done.append)
        scanner.start(source)
        wait_until(lambda: done)
        scanner.shutdown()
        return done[0]

    def backup(self, source, files, on_progress=None):
        worker, done = BackupWorker(source, files, self.dst), []
        worker.completed.connect(done.append)
        if on_progress:
            worker.progress.connect(lambda p: on_progress(worker, p))
        worker.start()
        wait_until(lambda: done)
        worker.wait()
        return done[0]

    def backed_up(self):
        return {os.path.relpath(os.path.join(d, f), self.dst).replace('\\', '/')
                for d, _, names in os.walk(self.dst) for f in names}

    def use_camera(self, camera):
        patcher = mock.patch.object(wpd, 'Device', camera)
        patcher.start()
        self.addCleanup(patcher.stop)


class MediaTest(unittest.TestCase):
    def test_types(self):
        for name, kind in {'a.JPG': 'photo', 'a.heic': 'photo', 'a.CR3': 'raw', 'a.mts': 'video',
                           'CAM_1.OSV': 'video', 'GX01.360': 'video', 'a.LRF': None, 'a.LRV': None,
                           '._a.jpg': None, 'a.txt': None}.items():
            self.assertEqual(media.media_type(name), kind, name)

    def test_dates(self):
        self.assertEqual(media.date_from_name('DJI_20250304102030_0001_D.MP4'),
                         datetime(2025, 3, 4, 10, 20, 30))
        self.assertEqual(media.date_from_name('IMG_20250304_102030.jpg'),
                         datetime(2025, 3, 4, 10, 20, 30))
        self.assertIsNone(media.date_from_name('DSC00001.JPG'))
        self.assertIsNone(media.date_from_name('99999999.JPG'))
        self.assertEqual(media.date_from_path('Media\\2025-06-03'), datetime(2025, 6, 3))

    def test_device_names_cannot_escape_the_destination(self):
        self.assertEqual(media.safe_filename('..\\..\\evil.jpg'), '.._.._evil.jpg')
        self.assertEqual(media.safe_filename('con.jpg'), '_con.jpg')
        self.assertEqual(media.safe_filename('..'), '_')


class LocaleTest(unittest.TestCase):
    def test_languages_match(self):
        import string
        fields = lambda text: [f[1] for f in string.Formatter().parse(text) if f[1] is not None]
        for language, texts in TEXTS.items():
            self.assertEqual(set(texts), set(TEXTS['en']), language)
            for key, text in texts.items():
                self.assertEqual(fields(text), fields(TEXTS['en'][key]), key)


class FolderBackupTest(TempDirTest):
    def test_copies_once_and_keeps_same_named_files(self):
        self.write('DCIM/100/IMG_1.JPG', b'first')
        self.write('DCIM/101/IMG_1.JPG', b'other')  # Same name, date and size
        self.write('DCIM/100/CLIP.MTS', b'v' * 3_000_000)
        self.write('$RECYCLE.BIN/old.jpg')
        source = Source(self.src, '', dd.FOLDER, roots=(self.src,))
        files = self.scan(source)
        self.assertEqual(len(files), 3)
        result = self.backup(source, files)
        self.assertEqual((result.copied, result.skipped, result.failed, result.error), (3, 0, [], ''))
        expected = {'Photos_2025/01/02/IMG_1.JPG', 'Photos_2025/01/02/IMG_1 (2).JPG',
                    'Videos_2025/01/02/CLIP.MTS'}
        self.assertEqual(self.backed_up(), expected)
        copied = os.path.join(self.dst, 'Videos_2025', '01', '02', 'CLIP.MTS')
        self.assertEqual(os.path.getmtime(copied), datetime(2025, 1, 2, 3, 4).timestamp())
        again = self.backup(source, self.scan(source))
        self.assertEqual((again.copied, again.skipped), (0, 3))
        self.assertEqual(self.backed_up(), expected)

    def test_incomplete_old_copy_is_not_trusted(self):
        self.write('A.JPG', b'complete')
        source = Source(self.src, '', dd.FOLDER, roots=(self.src,))
        target = os.path.join(self.dst, 'Photos_2025', '01', '02')
        os.makedirs(target)
        with open(os.path.join(target, 'A.JPG'), 'wb') as f:
            f.write(b'comp')
        self.assertEqual(self.backup(source, self.scan(source)).copied, 1)
        with open(os.path.join(target, 'A (2).JPG'), 'rb') as f:
            self.assertEqual(f.read(), b'complete')

    def test_cancel_leaves_no_partial_file(self):
        self.write('BIG.MP4', os.urandom(20_000_000))
        source = Source(self.src, '', dd.FOLDER, roots=(self.src,))
        files = self.scan(source)
        worker = BackupWorker(source, files, self.dst)
        done = []
        worker.completed.connect(done.append)
        read = worker._read

        def stop_after_first(f):
            for chunk in read(f):
                yield chunk
                worker.stop()
        worker._read = stop_after_first
        worker.start()
        wait_until(lambda: done)
        self.assertTrue(done[0].cancelled)
        self.assertEqual(self.backed_up(), set())

    def test_unreadable_file_is_reported_and_others_continue(self):
        self.write('A.JPG', b'a')
        gone = self.write('B.JPG', b'b')
        source = Source(self.src, '', dd.FOLDER, roots=(self.src,))
        files = self.scan(source)
        os.remove(gone)
        result = self.backup(source, files)
        self.assertEqual((result.copied, result.failed, result.error), (1, ['B.JPG'], ''))

    def test_space_check_ignores_files_already_backed_up(self):
        self.write('A.JPG', b'a' * 1000)
        source = Source(self.src, '', dd.FOLDER, roots=(self.src,))
        files = self.scan(source)
        self.backup(source, files)
        usage = mock.Mock(free=10)
        with mock.patch.object(backup_worker.shutil, 'disk_usage', return_value=usage):
            self.assertEqual(self.backup(source, files).error, '')
            self.write('B.JPG', b'b')
            result = self.backup(source, self.scan(source))
        self.assertEqual((result.error, result.copied), ('error_insufficient_space', 0))


class MtpTest(TempDirTest):
    def test_action_camera_backup(self):
        self.use_camera(dji_camera())
        files = self.scan(DJI)
        self.assertEqual(len(files), 3)  # The .LRF preview is left out
        result = self.backup(DJI, files)
        self.assertEqual((result.copied, result.failed, result.error), (3, [], ''))
        self.assertEqual(self.backed_up(), {
            'Videos_2025/03/04/DJI_20250304102030_0001_D.MP4',
            'Videos_2025/03/04/DJI_20250304102030_0001_D (2).MP4',
            'Photos_2025/03/05/DJI_20250305110000_0002_D.JPG'})  # Date from the name
        self.assertEqual(self.backup(DJI, self.scan(DJI)).skipped, 3)

    def test_sony_camera(self):
        taken = datetime(2025, 6, 3, 14, 5, 6)
        camera = dji_camera()
        camera.root = folder('', folder(
            'Storage Media',
            folder('2025-06-03', file('DSC00519.ARW', b'raw', taken), file('DSC00519.HIF', b'heif', taken),
                   file('DSC00520.JPG', b'jpg', datetime(2025, 6, 9))),
            folder('THMBNL', file('C0001T01.JPG', b'thumb', taken))))
        self.use_camera(camera)
        sony = Source(DJI_ID.replace('2ca3', '054c'), 'Sony ILCE-7M5', dd.CAMERA, is_mtp=True)
        files = self.scan(sony)
        self.assertEqual({f.name: f.date for f in files}, {
            'DSC00519.ARW': taken, 'DSC00519.HIF': taken, 'DSC00520.JPG': datetime(2025, 6, 3)})
        self.assertEqual(self.backup(sony, files).copied, 3)
        self.assertEqual(self.backed_up(), {
            'Raw_2025/06/03/DSC00519.ARW', 'Photos_2025/06/03/DSC00519.HIF',
            'Photos_2025/06/03/DSC00520.JPG'})

    def test_unplugged_during_copy(self):
        camera = dji_camera()
        self.use_camera(camera)
        files = self.scan(DJI)
        camera.fail_after_chunks = 2
        result = self.backup(DJI, files)
        self.assertEqual(result.error, 'error_source_disconnected')
        self.assertFalse([f for f in self.backed_up() if f.endswith('.part')])
        for name in self.backed_up():  # Whatever has its final name is complete
            self.assertIn(os.path.getsize(os.path.join(self.dst, name)), (700, 4000, 5500))

    def test_short_read_is_a_failure(self):
        camera = dji_camera()
        camera.root = folder('', folder('SD', file('A.MP4', b'half', datetime(2025, 1, 1), size=8)))
        self.use_camera(camera)
        result = self.backup(DJI, self.scan(DJI))
        self.assertEqual((result.copied, result.failed), (0, ['A.MP4']))
        self.assertEqual(self.backed_up(), set())

    def test_waits_until_file_transfer_is_allowed(self):
        camera = dji_camera()
        camera.open_errors = 1
        self.use_camera(camera)
        scanner, events = FileScanner(), []
        scanner.waiting_for_access.connect(lambda: events.append('waiting'))
        scanner.completed.connect(lambda files, unreadable: events.append(len(files)))
        scanner.start(DJI)
        wait_until(lambda: len(events) == 2)
        scanner.shutdown()
        self.assertEqual(events, ['waiting', 3])


class DetectorTest(TempDirTest):
    def test_names_and_kinds(self):
        usb = r'\\?\usb#vid_{}&pid_0001#1#x'.format
        for pnp_id, name, maker, expected in [
                (DJI_ID, 'Osmo Action 4', 'DJI', ('DJI Osmo Action 4', dd.ACTION_CAMERA)),
                (DJI_ID, 'MTP USB Device', '', ('DJI', dd.ACTION_CAMERA)),
                (DJI_ID, '', '', ('DJI', dd.ACTION_CAMERA)),
                (usb('1234'), 'OsmoAction', '', ('OsmoAction', dd.ACTION_CAMERA)),
                (usb('05ac'), 'Apple iPhone', 'Apple Inc.', ('Apple iPhone', dd.PHONE)),
                (usb('1234'), 'Thing', 'Maker', ('Thing', dd.PORTABLE))]:
            source = describe_portable_device(pnp_id, name, maker)
            self.assertEqual((source.name, source.kind), expected)

    def test_mtp_camera_is_reported_once_and_survives_hiccups(self):
        """Regression: MTP devices were 'removed' a second after being found."""
        manager = mock.Mock()
        manager.device_ids.return_value = [DJI_ID, r'\\?\swd#wpdbusenum#{x}#y']
        manager.name.return_value = 'Osmo Action 4'
        manager.manufacturer.return_value = 'DJI'
        detector, events = DeviceDetector(), []
        detector.source_connected.connect(lambda s: events.append(('+', s.name)))
        detector.source_removed.connect(lambda i: events.append(('-', i)))
        with mock.patch.object(winutil, 'logical_drives', return_value=[]):
            detector._poll(manager)
            detector._poll(manager)
            manager.device_ids.side_effect = OSError('busy')
            detector._poll(manager)
            detector.refresh()
            detector._poll(manager)
            self.assertEqual(events, [('+', 'DJI Osmo Action 4')])
            manager.device_ids.side_effect = None
            manager.device_ids.return_value = []
            detector._poll(manager)
        self.assertEqual(events[1:], [('-', DJI_ID)])

    def test_background_thread_can_list_devices(self):
        """Uses the real Windows service from the real thread."""
        listed = []
        original = wpd.DeviceManager.device_ids

        def spy(manager):
            listed.append(original(manager))
            return listed[-1]
        with mock.patch.object(wpd.DeviceManager, 'device_ids', spy):
            detector = DeviceDetector()
            detector.start()
            wait_until(lambda: listed)
            detector.stop()

    def test_cards(self):
        def check(kind, filesystem, dcim=True, root='X:\\'):
            with mock.patch.object(winutil, 'drive_type', return_value=kind), \
                    mock.patch.object(dd.os.path, 'isdir', return_value=dcim):
                return dd.is_card(root, filesystem)
        self.assertTrue(check(winutil.DRIVE_REMOVABLE, 'EXFAT', dcim=False))
        self.assertTrue(check(winutil.DRIVE_FIXED, 'EXFAT'))
        self.assertFalse(check(winutil.DRIVE_FIXED, 'NTFS'))
        self.assertFalse(check(winutil.DRIVE_FIXED, 'EXFAT', dcim=False))

    def test_swapped_card_is_new(self):
        detector, events = DeviceDetector(), []
        detector.source_connected.connect(lambda s: events.append('+'))
        detector.source_removed.connect(lambda i: events.append('-'))
        with mock.patch.object(winutil, 'logical_drives', return_value=['X:\\']), \
                mock.patch.object(winutil, 'drive_type', return_value=winutil.DRIVE_REMOVABLE), \
                mock.patch.object(winutil, 'volume_info') as info:
            for value in [('', 1, 'EXFAT'), ('', 1, 'EXFAT'), ('', 2, 'EXFAT'), None]:
                info.return_value = value
                detector._poll(None)
        self.assertEqual(events, ['+', '-', '+', '-'])


class OsmoDriveTest(TempDirTest):
    """An Osmo in File Transfer mode: two drives, one USB device."""
    USB = 'USB\\VID_2CA3&PID_0020\\123456'

    def poll(self, detector, drives, usb=USB, kind=winutil.DRIVE_FIXED):
        """drives: root -> volume info"""
        with mock.patch.object(winutil, 'logical_drives', return_value=list(drives)), \
                mock.patch.object(winutil, 'drive_type', return_value=kind), \
                mock.patch.object(winutil, 'volume_info', drives.get), \
                mock.patch.object(winutil, 'usb_device_of_drive',
                                  **({'side_effect': usb} if callable(usb) else {'return_value': usb})), \
                mock.patch.object(dd.shutil, 'disk_usage', return_value=mock.Mock(total=9, free=5)):
            detector._poll(None)

    def detector(self):
        detector, events, disks = DeviceDetector(), [], []
        detector.source_connected.connect(lambda s: events.append(s.roots))
        detector.source_removed.connect(lambda i: events.append('-'))
        detector.destinations_changed.connect(lambda d: disks.append([x.root for x in d]))
        return detector, events, disks

    def test_both_storages_are_one_source_and_never_a_destination(self):
        internal, card = ('InternalStorage', 1, 'EXFAT'), ('SD_Card', 2, 'EXFAT')
        for kind in (winutil.DRIVE_FIXED, winutil.DRIVE_REMOVABLE):
            detector, events, disks = self.detector()
            self.poll(detector, {'X:\\': internal, 'Y:\\': card}, kind=kind)
            self.assertEqual(events, [('X:\\', 'Y:\\')])
            self.assertEqual(disks[-1], [])
            source = detector._sources[self.USB]
            self.assertEqual((source.brand, source.kind), ('DJI', dd.ACTION_CAMERA))

    def test_recognised_without_the_dji_vendor_id(self):
        usb = 'USB\\VID_1234&PID_0001\\1'
        for first, second in (('InternalStorage', 'SD_Card'), ('OsmoAction', '')):
            detector, events, _ = self.detector()
            self.poll(detector, {'X:\\': (first, 1, 'EXFAT'), 'Y:\\': (second, 2, 'EXFAT')},
                      usb=usb, kind=winutil.DRIVE_REMOVABLE)
            self.assertEqual(events, [('X:\\', 'Y:\\')])
            self.assertEqual(detector._sources[usb].kind, dd.ACTION_CAMERA)

    def test_pocket_and_action_connected_together(self):
        """An Osmo Pocket (card only) and an Action 5 Pro (internal storage and card)."""
        pocket, action = 'USB\\VID_2CA3&PID_0001\\P', 'USB\\VID_2CA3&PID_0002\\A'
        detector, events, disks = self.detector()
        drives = {'X:\\': ('', 1, 'EXFAT'), 'Y:\\': ('', 2, 'EXFAT'), 'Z:\\': ('SD_Card', 3, 'EXFAT')}
        self.poll(detector, drives, usb=lambda root: pocket if root == 'X:\\' else action,
                  kind=winutil.DRIVE_REMOVABLE)
        self.assertEqual({i: s.roots for i, s in detector._sources.items()},
                         {pocket: ('X:\\',), action: ('Y:\\', 'Z:\\')})
        self.assertEqual(disks[-1], [])

    def test_two_cards_in_one_reader_stay_separate(self):
        detector, events, _ = self.detector()
        self.poll(detector, {'X:\\': ('', 1, 'EXFAT'), 'Y:\\': ('EOS', 2, 'EXFAT')},
                  usb='USB\\VID_1234&PID_0001\\1', kind=winutil.DRIVE_REMOVABLE)
        self.assertEqual(sorted(events), [('X:\\',), ('Y:\\',)])

    def test_storage_that_appears_later_is_added(self):
        detector, events, _ = self.detector()
        internal, card = ('InternalStorage', 1, 'EXFAT'), ('SD_Card', 2, 'EXFAT')
        self.poll(detector, {'X:\\': internal})
        self.poll(detector, {'X:\\': internal, 'Y:\\': card})
        self.assertEqual(events, [('X:\\',), '-', ('X:\\', 'Y:\\')])

    def test_ordinary_usb_disk_stays_a_destination(self):
        detector, events, disks = self.detector()
        self.poll(detector, {'X:\\': ('Backup', 1, 'EXFAT')}, usb='USB\\VID_1058&PID_0001\\1')
        self.assertEqual((events, disks[-1]), ([], ['X:\\']))

    def test_both_storages_are_backed_up(self):
        self.write('internal/DCIM/DJI_001/DJI_20250102030400_0001_D.MP4', b'one')
        self.write('internal/DCIM/DJI_001/DJI_20250102030400_0001_D.LRF', b'low')
        self.write('card/DCIM/DJI_001/DJI_20250102040400_0001_D.MP4', b'two')
        roots = tuple(os.path.join(self.src, n) for n in ('internal', 'card'))
        osmo = Source(self.USB, '', dd.ACTION_CAMERA, roots=roots, brand='DJI', usb_id=self.USB)
        result = self.backup(osmo, self.scan(osmo))
        self.assertEqual((result.copied, result.error), (2, ''))
        self.assertEqual(self.backed_up(), {
            'Videos_2025/01/02/DJI_20250102030400_0001_D.MP4',
            'Videos_2025/01/02/DJI_20250102040400_0001_D.MP4'})
        shutil.rmtree(roots[1])  # The camera is switched off
        worker = BackupWorker(osmo, [], self.dst)
        with self.assertRaises(backup_worker.BackupAborted):
            worker._raise_if_disconnected()


if __name__ == '__main__':
    unittest.main()
