# -*- mode: python ; coding: utf-8 -*-
'''PyInstaller's instructions. scripts/build.sh and scripts/build.ps1 use them.'''

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
SRC = ROOT / 'src'
PACKAGE = SRC / 'cutaway'
sys.path.insert(0, str(SRC))

# Sources go in as files too: a render remembers which code drew it, and the voice environment runs voice_worker.py.
datas = [(str(p), str(Path('cutaway') / p.parent.relative_to(PACKAGE))) for p in PACKAGE.rglob('*') if p.is_file() and p.suffix != '.pyc' and (p.suffix != '.py' or p.parent == PACKAGE)]
datas += [(str(ROOT / 'version'), 'cutaway'), (str(ROOT / 'docs'), 'cutaway/docs')]
hidden = ['PySide6.QtSvg', *collect_submodules('cutaway'), *collect_submodules('rich')]
more_datas, binaries, more_hidden = collect_all('textual')

a = Analysis(
    [str(ROOT / 'packaging' / 'entry.py')], pathex=[str(SRC)], binaries=binaries, datas=datas + more_datas, hiddenimports=hidden + more_hidden,
    excludes=['tkinter', 'pytest', 'IPython', 'matplotlib', 'torch', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtQuick'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='Cutaway', console=True, upx=False)
