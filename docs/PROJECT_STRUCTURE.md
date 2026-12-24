# Project Structure

```
main.py                      Launcher (source and packaged program)
SD_Backup_Tool.spec          PyInstaller: portable exe and folder version
requirements.txt             Runtime dependencies
requirements-build.txt       Build dependencies
assets/                      Icons
build_config/
  build.py                   Builds the program and the installer
  installer.iss              Inno Setup script (installer and uninstaller)
  ChineseTraditional.isl     Chinese installer texts
scripts/                     Double-click helpers for building and running
src/sd_backup_tool/
  __init__.py                Version number (used everywhere)
  __main__.py                Start-up, logging, single instance
  core/
    device_detector.py       Watches for cards, cameras, phones and disks
    wpd.py                   MTP/PTP access (Windows Portable Devices, ctypes)
    file_scanner.py          Finds photos and videos
    backup_worker.py         Plans, copies and verifies
    media.py                 File types, dates and destination folders
    winutil.py               Win32 helpers
  ui/
    main_window.py           Main window and its states
    drive_tile_widget.py     Choice of destination disk
    theme.py                 Colours and stylesheet
  locales/translations.py    All texts, per language
tests/                       Run with: python tests/test_core.py (and test_window.py)
```

## How it works

1. `DeviceDetector` polls every 1.5 s on its own thread and reports changes. USB disks
   also appear as WPD devices; those are skipped because they have a drive letter.
2. `FileScanner` scans the new source on another thread. If an MTP device shows no
   storage yet, it waits while the window tells the user what to do.
3. `BackupWorker` leaves out files already backed up, checks free space, then writes each
   file to `<name>.part`, checks its size and renames it.

COM objects are never shared: every thread initialises COM and opens its own device.

## Adding a camera brand

Add its USB vendor id to `_VENDORS` in `device_detector.py`. Unknown MTP devices still
work; they are just shown as "Portable device".
