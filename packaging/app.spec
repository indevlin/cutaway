# -*- mode: python ; coding: utf-8 -*-
'''PyInstaller's instructions. scripts/build.sh and scripts/build.ps1 use them.'''

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / 'src'
PACKAGE = SRC / 'cutaway'
KIT = ROOT / 'vendor' / 'indevlin-appkit' / 'src'
CONDUITS = ROOT / 'vendor' / 'indevlin-conduits' / 'src'
NAME = 'Cutaway'
sys.path[:0] = [str(SRC), str(KIT), str(CONDUITS)]

# Sources go in as files too: a render remembers which code drew it, and the voice environment runs voice_worker.py.
datas = [(str(p), str(Path('cutaway') / p.parent.relative_to(PACKAGE))) for p in PACKAGE.rglob('*') if p.is_file() and p.suffix != '.pyc' and (p.suffix != '.py' or p.parent == PACKAGE)]
datas += [(str(ROOT / 'version'), 'cutaway'), (str(ROOT / 'docs'), 'cutaway/docs')]
datas += [(str(p), 'indevlin/appkit/gui/icons') for p in (KIT / 'indevlin' / 'appkit' / 'gui' / 'icons').glob('*.svg')]
hidden = ['PySide6.QtSvg', *collect_submodules('cutaway'), *collect_submodules('indevlin.appkit'), *collect_submodules('indevlin.conduits'), *collect_submodules('rich')]
more_datas, binaries, more_hidden = collect_all('textual')

a = Analysis(
    [str(ROOT / 'packaging' / 'entry.py')], pathex=[str(SRC), str(KIT), str(CONDUITS)], binaries=binaries, datas=datas + more_datas, hiddenimports=hidden + more_hidden,
    excludes=['tkinter', 'pytest', 'IPython', 'matplotlib', 'torch', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick'])

# On Linux fonts are found by the system's own libraries: older ones can't read a newer system's settings.
if sys.platform.startswith('linux'):
    a.binaries = [b for b in a.binaries if not Path(b[0]).name.startswith(('libfontconfig.so', 'libfreetype.so', 'libexpat.so'))]

pyz = PYZ(a.pure)
utf8 = [('X utf8', None, 'OPTION')]  # files and output are UTF-8, whatever the system's own encoding
if sys.platform == 'darwin':
    exe = EXE(pyz, a.scripts, utf8, exclude_binaries=True, name=NAME, console=False, upx=False)
    app = BUNDLE(
        COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False), name=f'{NAME}.app', icon=None, bundle_identifier=f'com.indevlin.{NAME.lower()}',
        info_plist={'CFBundleDisplayName': NAME, 'CFBundleShortVersionString': (ROOT / 'version').read_text().strip(), 'NSHighResolutionCapable': True})
else:
    # On Windows the console goes away when nobody opened one: a double-click shows the window alone.
    exe = EXE(
        pyz, a.scripts, utf8, a.binaries, a.datas, [], name=NAME, icon=None, upx=False, console=True,
        hide_console='hide-early' if sys.platform == 'win32' else None)
