# -*- mode: python ; coding: utf-8 -*-
"""
Builds, under the chosen dist folder:
  SD_Backup_Tool.exe   portable single file
  SD_Backup_Tool/      folder version used by the installer (starts faster)
"""

import os
import re

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
    VSVersionInfo)

NAME = 'SD_Backup_Tool'
ICON = os.path.join(SPECPATH, 'assets', 'icon.ico')

with open(os.path.join(SPECPATH, 'src', 'sd_backup_tool', '__init__.py')) as f:
    version = re.search(r"__version__ = '(.+)'", f.read()).group(1)
numbers = tuple(map(int, version.split('.'))) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Photo Video Backup Tool'),
            StringStruct('ProductName', 'Photo Video Backup Tool'),
            StringStruct('FileVersion', version),
            StringStruct('ProductVersion', version),
        ])]),
        VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),
    ])

a = Analysis(
    ['main.py'],
    pathex=['src'],
    datas=[(ICON, 'assets'), (os.path.join(SPECPATH, 'assets', 'arrow.png'), 'assets')],
    excludes=['tkinter', 'unittest', 'pydoc', 'PIL', 'numpy'],
)

# Qt parts this program never uses: OpenGL fallbacks, QML, extra formats, translations.
UNUSED = re.compile(
    r'opengl32sw|d3dcompiler|libEGL|libGLESv2|Qt5(Quick|Qml|Network|WebSockets|DBus|Svg)'
    r'|imageformats.(?!qico)|iconengines|platforms.(?!qwindows)|Qt5.translations',
    re.IGNORECASE)
a.binaries = [item for item in a.binaries if not UNUSED.search(item[0])]
a.datas = [item for item in a.datas if not UNUSED.search(item[0])]

pyz = PYZ(a.pure)
options = dict(name=NAME, icon=ICON, version=version_info, console=False, upx=False)

portable = EXE(pyz, a.scripts, a.binaries, a.datas, **options)
folder_exe = EXE(pyz, a.scripts, exclude_binaries=True, **options)
COLLECT(folder_exe, a.binaries, a.datas, name=NAME, upx=False)
