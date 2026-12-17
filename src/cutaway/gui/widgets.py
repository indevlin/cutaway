'''Building blocks the panels share.'''

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QFile, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase, QPixmap, QTextCursor
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .. import targets, voices
from ..config import ConfigError
from ..layout import LayoutError
from ..model import SceneError
from ..styles import StyleError
from .style import INK, ON_ACCENT, icon


def label(text: str = '', role: str = '', wrap: bool = False) -> QLabel:
    w = QLabel(text)
    if role:
        w.setProperty('role', role)
    w.setWordWrap(wrap)
    if wrap:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return w


def button(text: str = '', glyph: str = '', role: str = '', tip: str = '', on_click: Optional[Callable] = None) -> QPushButton:
    b = QPushButton(text)
    if glyph:
        b.setIcon(icon(glyph, ON_ACCENT if role == 'primary' else INK))
        b.setIconSize(QSize(18, 18))
    if role:
        b.setProperty('role', role)
    if tip:
        b.setToolTip(tip)
    if on_click:
        b.clicked.connect(lambda _=False: on_click())
    return b


def hbox(*items, spacing: int = 8) -> QHBoxLayout:
    '''None is a stretch, a number a gap.'''
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(0, 0, 0, 0)
    for w in items:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, int):
            lay.addSpacing(w)
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return lay


def field(title: str, w: QWidget, hint: str = '') -> QWidget:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 4)
    lay.setSpacing(3)
    head = label(title)
    head.setStyleSheet('font-weight: 600;')
    lay.addWidget(head)
    lay.addWidget(w)
    if hint:
        lay.addWidget(label(hint, 'hint', True))
    return box


def mono(w: QPlainTextEdit) -> QPlainTextEdit:
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setPointSizeF(10.5)
    w.setFont(font)
    w.setLineWrapMode(QPlainTextEdit.NoWrap)
    w.setTabStopDistance(w.fontMetrics().horizontalAdvance(' ') * 2)
    return w


def confirm(parent, title: str, text: str, yes: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    ok = box.addButton(yes, QMessageBox.AcceptRole)
    box.addButton('Cancel', QMessageBox.RejectRole)
    box.exec()
    return box.clickedButton() is ok


def warn(parent, title: str, text: str) -> None:
    QMessageBox.warning(parent, title, text)


def discard(path: Path) -> bool:
    '''Puts a file or folder in the desktop's wastebasket; False where there is none.'''
    done = QFile.moveToTrash(str(path))
    return done[0] if isinstance(done, tuple) else bool(done)


def ask(parent, title: str, fields: list[tuple[str, QWidget, str]], yes: str = 'OK') -> bool:
    '''A small form. (title, input, hint) for each.'''
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(460)
    lay = QVBoxLayout(dlg)
    for name, w, hint in fields:
        lay.addWidget(field(name, w, hint))
        if isinstance(w, QLineEdit):
            w.returnPressed.connect(dlg.accept)
    lay.addLayout(hbox(None, button('Cancel', on_click=dlg.reject), button(yes, 'check', 'primary', on_click=dlg.accept)))
    return bool(dlg.exec())


def card() -> QFrame:
    f = QFrame()
    f.setProperty('role', 'card')
    return f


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
