# -*- coding: utf-8 -*-
"""
Builds the portable executable and, if Inno Setup 6 is installed, the installer.

    python build_config/build.py [--output DIR]
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def app_version():
    text = (ROOT / 'src' / 'sd_backup_tool' / '__init__.py').read_text(encoding='utf-8')
    return re.search(r"__version__ = '(.+)'", text).group(1)


def find_inno_setup():
    folders = [os.environ.get(name) for name in ('ProgramFiles(x86)', 'ProgramFiles')]
    folders.append(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs'))
    for folder in filter(None, folders):
        path = Path(folder) / 'Inno Setup 6' / 'ISCC.exe'
        if path.exists():
            return str(path)
    return shutil.which('ISCC')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    output = parser.parse_args().output.resolve()

    subprocess.run([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--log-level=WARN',
        f'--distpath={output}', f'--workpath={ROOT / "build"}',
        str(ROOT / 'SD_Backup_Tool.spec')], check=True, cwd=ROOT)
    print(f'Portable program: {output / "SD_Backup_Tool.exe"}')

    compiler = find_inno_setup()
    if not compiler:
        print('Installer skipped: install Inno Setup 6 from https://jrsoftware.org/isinfo.php')
        return
    version = app_version()
    subprocess.run([
        compiler, '/Q', f'/DAppVersion={version}', f'/DSourceDir={output / "SD_Backup_Tool"}',
        f'/O{output}', str(ROOT / 'build_config' / 'installer.iss')], check=True)
    print(f'Installer: {output / f"SD_Backup_Tool_Installer_v{version}.exe"}')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(f'Build failed: {error}')
