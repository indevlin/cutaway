'''The program that plays sound: chosen the first time something is played, then remembered.
View > Audio player changes it.'''

from __future__ import annotations

import shlex
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout

from .. import NAME
from ..identity import ORG

AUDIO = {'.wav', '.flac', '.mp3', '.ogg', '.opus', '.m4a', '.aac'}
KEY = 'audio_player'
#: the desktop's own choice
DEFAULT = 'default'
#: name: the command, played file last
KNOWN = {
    'ffplay': 'ffplay -nodisp -autoexit -loglevel error',
    'mpv': 'mpv --force-window=yes',
    'vlc': 'vlc --play-and-exit',
    'audacious': 'audacious',
    'celluloid': 'celluloid',
    'totem': 'totem',
    'strawberry': 'strawberry',
    'audacity': 'audacity',
    'afplay': 'afplay',
}


def settings() -> QSettings:
    return QSettings(ORG, NAME)


def chosen() -> str:
    '''The command, DEFAULT, or '' before one is chosen.'''
    return str(settings().value(KEY, '') or '')


def remember(command: str) -> None:
    settings().setValue(KEY, command)


def found() -> dict[str, str]:
    return {name: cmd for name, cmd in KNOWN.items() if shutil.which(cmd.split()[0])}


def start(command: str, path: Path) -> bool:
    if command == DEFAULT:
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    parts = shlex.split(command, posix=sys.platform != 'win32')
    return bool(parts) and QProcess.startDetached(parts[0], [*parts[1:], str(path)])[0]


def play(parent, path: Path) -> None:
    '''Plays a sound with the chosen program, asking for one the first time.'''
    command = chosen()
    if not command:
        command = choose(parent, first=True)
        if not command:
            return
    if not start(command, path):
        from .widgets import warn

        warn(parent, 'It did not play', f'{command} could not be started. View > Audio player picks another.')


def open_file(parent, path: Path) -> None:
    '''Sound to the chosen player, anything else to the desktop.'''
    if path.suffix.lower() in AUDIO:
        play(parent, path)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def choose(parent, first: bool = False) -> str:
    '''Asks which program plays sound and remembers it. The command, or '' when cancelled.'''
    d = QDialog(parent)
    d.setWindowTitle('Audio player')
    lay = QVBoxLayout(d)
    lay.addWidget(QLabel('Which program plays auditions and lines?' + (' You can change this later in View > Audio player.' if first else '')))
    options = QListWidget()
    now = chosen() or DEFAULT
    for title, command in (("The desktop's default", DEFAULT), *found().items()):
        item = QListWidgetItem(title)
        item.setData(256, command)
        options.addItem(item)
        if command == now:
            options.setCurrentItem(item)
    line = QLineEdit(now if now != DEFAULT else '')
    line.setPlaceholderText('or a command; the file is added at the end')
    options.currentItemChanged.connect(lambda item, _old: item and line.setText('' if item.data(256) == DEFAULT else item.data(256)))
    other = QPushButton('Another program…')

    def browse() -> None:
        path, _ = QFileDialog.getOpenFileName(d, 'The program that plays sound')
        if path:
            line.setText(shlex.quote(path) if sys.platform != 'win32' else f'"{path}"')

    other.clicked.connect(browse)
    lay.addWidget(options)
    lay.addWidget(line)
    lay.addWidget(other)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    lay.addWidget(buttons)
    if d.exec() != QDialog.Accepted:
        return ''
    command = line.text().strip() or DEFAULT
    remember(command)
    return command

