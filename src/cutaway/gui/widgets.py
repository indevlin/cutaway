'''Building blocks the panels share.'''

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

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
