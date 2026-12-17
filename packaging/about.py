'''What scripts/build.py builds.'''

import shutil
import tomllib
from pathlib import Path

PROJECT = tomllib.loads((Path(__file__).resolve().parent.parent / 'pyproject.toml').read_text(encoding='utf-8'))['project']
NAME = 'Cutaway'
COMMAND = 'cutaway'
ID = 'com.indevlin.cutaway'
SUMMARY = 'Films made from still pictures'
CATEGORIES = 'AudioVideo;Video;'
OPENS = 'gui'  # what the menu entry runs the command with
ICON = ''
SPEC = 'packaging/app.spec'
VERSION_ARGS = ['--version']
REQUIRES = ['pyinstaller>=6.6', 'pytest>=8.0', *PROJECT['dependencies'], *(d for part in ('gui', 'tui') for d in PROJECT['optional-dependencies'][part])]
MODULES = ['numpy', 'scipy', 'cv2', 'PIL', 'yaml', 'rich', 'markdown_it', 'textual', 'PySide6']
INCLUDE = ['README.md', 'CHANGELOG.md', 'LICENSE', 'licenses']


def check() -> str:
    '''What else stops a build, if anything.'''
    return '' if shutil.which('ffmpeg') else 'ffmpeg is not on PATH; films are made with it'
