'''What scripts/build.py builds.'''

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
#: What moves the application's own files, and commands the finished binary has to manage. {tmp} is an empty folder.
HOME = 'CUTAWAY_HOME'
TRIES = [['config', 'set', 'root', '{tmp}/work'], ['new', 'dockside/ds0001', 'The night shift'], ['plan', 'ds0001'], ['card', 'show', 'series', '--project', 'dockside', '--out', '{tmp}/card.png'], ['help', 'start']]
INCLUDE = ['README.md', 'CHANGELOG.md', 'LICENSE', 'THIRD-PARTY-NOTICES.md', 'licenses']


def check() -> str:
    '''What else stops a build, if anything.'''
    for kit in ('indevlin-appkit', 'indevlin-conduits'):
        if not (Path(__file__).resolve().parent.parent / 'vendor' / kit / 'src' / 'indevlin').is_dir():
            return f'vendor/{kit} is empty: git submodule update --init'
    return ''
