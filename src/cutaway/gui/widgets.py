'''Cutaway's own building blocks, with the shared ones.'''

from __future__ import annotations

from pathlib import Path
from typing import Optional

from indevlin.appkit.gui.widgets import ask, button, card, confirm, discard, empty, field, hbox, label, mono, warn
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap, QTextCursor
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from .. import targets, voices
from ..config import ConfigError
from ..layout import LayoutError
from ..model import SceneError
from ..styles import StyleError

__all__ = ['ERRORS', 'Picture', 'Script', 'ask', 'button', 'card', 'confirm', 'discard', 'empty', 'field', 'hbox', 'label', 'mono', 'warn']


ERRORS = (LayoutError, SceneError, StyleError, ConfigError, targets.TargetError, voices.VoiceError, OSError)


class Picture(QLabel):
    '''A picture fitted to the room there is.'''

    def __init__(self, text: str = ''):
        super().__init__(text)
        self.whole = QPixmap()
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumSize(320, 200)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def put(self, pm: QPixmap) -> None:
        self.whole = pm
        self.fit()

    def fit(self) -> None:
        if not self.whole.isNull():
            self.setPixmap(self.whole.scaled(self.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self.fit()


class Script(QWidget):
    '''A YAML file as text, checked each time it is saved.'''

    def __init__(self, window, reader):
        super().__init__()
        self.window_, self.reader = window, reader
        self.path: Optional[Path] = None
        self.read_at = 0.0
        self.text = mono(QPlainTextEdit())
        self.text.textChanged.connect(self.typed)
        self.said = label('', 'hint', True)
        self.save_btn = button('Save', 'save', 'primary', 'Ctrl+S', on_click=self.save)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(self.text, 1)
        row = hbox(button('Open in your editor', 'edit', on_click=self.outside))
        row.addWidget(self.said, 1)
        row.addWidget(self.save_btn)
        lay.addLayout(row)

    @property
    def dirty(self) -> bool:
        return self.text.document().isModified()

    def open(self, path: Path, force: bool = False) -> None:
        if self.path == path and self.dirty and not force:
            return
        at = self.text.textCursor().position() if path == self.path else 0
        scroll = self.text.verticalScrollBar().value() if path == self.path else 0
        self.path = path
        self.read_at = path.stat().st_mtime
        self.text.setPlainText(path.read_text(encoding='utf-8'))
        self.text.document().setModified(False)
        cursor = self.text.textCursor()
        cursor.setPosition(min(at, self.text.document().characterCount() - 1))
        self.text.setTextCursor(cursor)
        self.text.verticalScrollBar().setValue(scroll)
        self.check()

    def typed(self) -> None:
        self.save_btn.setEnabled(self.dirty)
        if self.dirty:
            self.say('Unsaved changes')

    def say(self, text: str, bad: bool = False) -> None:
        self.said.setText(text)
        self.said.setProperty('role', 'bad' if bad else 'hint')
        self.said.style().polish(self.said)

    def check(self) -> bool:
        self.save_btn.setEnabled(self.dirty)
        try:
            self.reader(self.path)
        except ERRORS as exc:
            self.say(str(exc).removeprefix(f'{self.path}: '), True)
            return False
        self.say('Nothing wrong with what it says' if self.path.suffix in ('.yaml', '.yml') else '')
        return True

    def save(self) -> None:
        if self.path is None or not self.dirty:
            return
        if self.path.stat().st_mtime != self.read_at and not confirm(self, 'Changed elsewhere', f'{self.path.name} was changed outside this window. Save over that?', 'Save over it'):
            return
        self.path.write_text(self.text.toPlainText(), encoding='utf-8')
        self.read_at = self.path.stat().st_mtime
        self.text.document().setModified(False)
        self.check()
        self.window_.reread()

    def outside(self) -> None:
        if self.path and self.window_.settle():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))

    def find(self, words: str) -> None:
        '''Puts the cursor at a line that has these words.'''
        text = self.text.toPlainText()
        n = text.find(words)
        if n >= 0:
            cursor = self.text.textCursor()
            cursor.setPosition(n)
            cursor.movePosition(QTextCursor.EndOfLine, QTextCursor.KeepAnchor)
            self.text.setTextCursor(cursor)
            self.text.centerCursor()
