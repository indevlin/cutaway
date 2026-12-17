'''The window's look: dark, so that pictures are judged against something neutral.'''

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ICONS = Path(__file__).resolve().parent / 'icons'
INK, MUTED, ACCENT, ON_ACCENT = '#e9eeec', '#a9b8b4', '#f5a43a', '#17201f'
PAGE, SIDE, RAISED, LINE = '#1d2423', '#161c1b', '#283331', '#3a4947'
PICKED = '#54431f'
BAD, GOOD = '#ff8f80', '#8fd6a2'

STYLESHEET = f'''
* {{ font-size: 10.5pt; }}
QMainWindow, QDialog, QMessageBox, QWidget#page {{ background: {PAGE}; color: {INK}; }}
QWidget#side {{ background: {SIDE}; }}
QLabel {{ color: {INK}; }}
QLabel[role="title"] {{ font-size: 16pt; font-weight: 600; }}
QLabel[role="section"] {{ font-size: 11.5pt; font-weight: 600; qproperty-indent: 0; padding-top: 8px; }}
QLabel[role="hint"] {{ color: {MUTED}; font-size: 9.5pt; }}
QLabel[role="bad"] {{ color: {BAD}; }}
QFrame[role="card"] {{ background: {SIDE}; border: 1px solid {LINE}; border-radius: 8px; }}
QPushButton {{ background: {RAISED}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 13px; color: {INK}; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #6b7a76; }}
QPushButton[role="primary"] {{ background: {ACCENT}; color: {ON_ACCENT}; border-color: {ACCENT}; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: #ffb65a; }}
QPushButton[role="primary"]:disabled {{ background: {RAISED}; color: #6b7a76; border-color: {LINE}; }}
QPushButton[role="tool"] {{ padding: 5px 7px; }}
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {SIDE}; color: {INK}; border: 1px solid {LINE}; border-radius: 6px; padding: 5px 7px; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{(ICONS / 'chevron.svg').as_posix()}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {RAISED}; color: {INK}; selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; border: 1px solid {LINE}; }}
QTreeWidget, QListWidget, QTableWidget {{ background: {SIDE}; color: {INK}; border: 1px solid {LINE}; border-radius: 6px; padding: 3px; outline: none; gridline-color: {LINE}; }}
QWidget#side QTreeWidget {{ border: none; }}
QTreeWidget#files::item, QTreeWidget#files::item:hover, QTreeWidget#files::item:selected {{ background: transparent; padding: 0; border: none; }}
QTreeWidget#files::branch, QTreeWidget#files::branch:hover, QTreeWidget#files::branch:selected {{ background: transparent; }}
QTreeWidget::item, QListWidget::item {{ padding: 5px 4px; border-radius: 5px; color: {INK}; }}
QTableWidget::item {{ padding: 3px 8px; }}
QTreeWidget::item:hover, QListWidget::item:hover {{ background: {RAISED}; }}
QTreeWidget::item:selected, QListWidget::item:selected, QTableWidget::item:selected {{ background: {PICKED}; color: {INK}; }}
QTreeWidget {{ show-decoration-selected: 0; }}
QTreeView::branch:selected, QTreeView::branch:hover {{ background: {SIDE}; }}
QHeaderView {{ background: {SIDE}; }}
QHeaderView::section {{ background: {SIDE}; color: {MUTED}; border: none; border-bottom: 1px solid {LINE}; padding: 6px 8px; font-weight: 600; text-align: left; }}
QCheckBox {{ spacing: 8px; color: {INK}; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {MUTED}; border-radius: 3px; background: {SIDE}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url("{(ICONS / 'tick.svg').as_posix()}"); }}
QAbstractSpinBox {{ qproperty-buttonSymbols: NoButtons; }}
QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 8px 14px; border-bottom: 2px solid transparent; }}
QTabBar::tab:hover {{ color: {INK}; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom-color: {ACCENT}; font-weight: 600; }}
QMenuBar {{ background: {SIDE}; color: {INK}; border-bottom: 1px solid {LINE}; padding: 2px 4px; }}
QMenuBar::item {{ padding: 5px 10px; border-radius: 5px; background: transparent; }}
QMenuBar::item:selected {{ background: {RAISED}; }}
QMenu {{ background: {RAISED}; color: {INK}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 28px 6px 10px; border-radius: 5px; }}
QMenu::item:selected {{ background: {PICKED}; }}
QMenu::item:disabled {{ color: #6b7a76; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QSplitter#panes::handle {{ background: {LINE}; }}
QToolTip {{ background: {INK}; color: {PAGE}; border: none; padding: 4px 8px; }}
QStatusBar {{ color: {MUTED}; }}
QSlider::groove:horizontal {{ background: {LINE}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {ACCENT}; width: 14px; margin: -6px 0; border-radius: 7px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: #4b5c59; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: #62756f; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
'''


@lru_cache(maxsize=None)
def icon(name: str, color: str = INK, size: int = 18) -> QIcon:
    path = ICONS / f'{name}.svg'
    if not path.is_file():
        return QIcon()
    renderer = QSvgRenderer(QByteArray(path.read_text(encoding='utf-8').replace('currentColor', color).encode()))
    out = QIcon()
    for scale in (1, 2):
        pm = QPixmap(QSize(size * scale, size * scale))
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        renderer.render(painter)
        painter.end()
        pm.setDevicePixelRatio(scale)
        out.addPixmap(pm)
    return out


def start(argv: list[str], name: str) -> QApplication:
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(name)
    app.setApplicationDisplayName(name)
    app.setStyle('Fusion')
    p = QPalette()
    for role, value in (
        (QPalette.Window, PAGE), (QPalette.WindowText, INK), (QPalette.Base, SIDE), (QPalette.AlternateBase, PAGE), (QPalette.Text, INK), (QPalette.Button, RAISED),
        (QPalette.ButtonText, INK), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, ON_ACCENT), (QPalette.PlaceholderText, '#7d8d89'), (QPalette.Link, ACCENT),
    ):
        p.setColor(role, QColor(value))
    app.setPalette(p)
    app.setStyleSheet(STYLESHEET)
    return app
