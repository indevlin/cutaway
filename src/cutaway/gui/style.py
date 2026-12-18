'''The window's look: dark by default, so that pictures are judged against something neutral, or light.

The colours are chosen once, when the application starts, before the rest of the window is imported.
'''

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

ICONS = Path(__file__).resolve().parent / 'icons'
DARK = dict(
    INK='#e9eeec', MUTED='#a9b8b4', ACCENT='#f5a43a', ON_ACCENT='#17201f', ACCENT_HOVER='#ffb65a',
    PAGE='#1d2423', SIDE='#161c1b', RAISED='#283331', LINE='#3a4947', PICKED='#54431f',
    ACCENT_SOFT='#54431f', HOVER='#283331',
    BAD='#ff8f80', GOOD='#8fd6a2', DISABLED='#6b7a76', PLACEHOLDER='#7d8d89', SCROLL='#4b5c59', SCROLL_HOVER='#62756f',
)
LIGHT = dict(
    INK='#1b2423', MUTED='#4f5e5a', ACCENT='#9a5600', ON_ACCENT='#ffffff', ACCENT_HOVER='#b26500',
    PAGE='#f3f5f4', SIDE='#e7ecea', RAISED='#ffffff', LINE='#c4cfcc', PICKED='#f6dfb8',
    ACCENT_SOFT='#f6dfb8', HOVER='#ffffff',
    BAD='#b3261e', GOOD='#1e6b3a', DISABLED='#8c9a96', PLACEHOLDER='#7a8884', SCROLL='#b3bfbc', SCROLL_HOVER='#94a3a0',
)
THEMES = {'dark': DARK, 'light': LIGHT}
SCHEME = 'dark'
INK, MUTED, ACCENT, ON_ACCENT, ACCENT_HOVER = (DARK[k] for k in ('INK', 'MUTED', 'ACCENT', 'ON_ACCENT', 'ACCENT_HOVER'))
PAGE, SIDE, RAISED, LINE, PICKED = (DARK[k] for k in ('PAGE', 'SIDE', 'RAISED', 'LINE', 'PICKED'))
BAD, GOOD, DISABLED, PLACEHOLDER, SCROLL, SCROLL_HOVER = (DARK[k] for k in ('BAD', 'GOOD', 'DISABLED', 'PLACEHOLDER', 'SCROLL', 'SCROLL_HOVER'))
ACCENT_SOFT, HOVER = DARK['ACCENT_SOFT'], DARK['HOVER']

def sheet() -> str:
    return f'''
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
QPushButton:disabled {{ color: {DISABLED}; }}
QPushButton[role="primary"] {{ background: {ACCENT}; color: {ON_ACCENT}; border-color: {ACCENT}; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: {ACCENT_HOVER}; }}
QPushButton[role="primary"]:disabled {{ background: {RAISED}; color: {DISABLED}; border-color: {LINE}; }}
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
QMenu::item:disabled {{ color: {DISABLED}; }}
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
QScrollBar::handle {{ background: {SCROLL}; border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {SCROLL_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
'''


STYLESHEET = sheet()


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


def apply(scheme: str) -> None:
    """Make ``scheme`` (dark or light) the colours every module reads from here."""
    global SCHEME, STYLESHEET
    SCHEME = scheme if scheme in THEMES else 'dark'
    globals().update(THEMES[SCHEME])
    STYLESHEET = sheet()
    icon.cache_clear()


def chosen() -> str:
    """system, light or dark: $CUTAWAY_THEME, then the choice saved from the View menu."""
    from PySide6.QtCore import QSettings

    from ..identity import ENV_PREFIX, NAME, ORG

    given = os.environ.get(f'{ENV_PREFIX}_THEME', '').strip().lower()
    if given in ('system', 'light', 'dark'):
        return given
    value = str(QSettings(ORG, NAME).value('theme', 'system')).lower()
    return value if value in ('system', 'light', 'dark') else 'system'


def remember(choice: str) -> None:
    from PySide6.QtCore import QSettings

    from ..identity import NAME, ORG

    QSettings(ORG, NAME).setValue('theme', choice)


def resolve(choice: str, app=None) -> str:
    """``system`` becomes what the desktop uses, or dark when it says nothing."""
    if choice in THEMES:
        return choice
    try:
        hints = (app or QApplication.instance()).styleHints()
        return 'light' if hints.colorScheme() == Qt.ColorScheme.Light else 'dark'
    except Exception:
        return 'dark'


def start(argv: list[str], name: str) -> QApplication:
    first = QApplication.instance() is None
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName(name)
    app.setApplicationDisplayName(name)
    app.setStyle('Fusion')
    if first:
        apply(resolve(chosen(), app))
    p = QPalette()
    for role, value in (
        (QPalette.Window, PAGE), (QPalette.WindowText, INK), (QPalette.Base, SIDE), (QPalette.AlternateBase, PAGE), (QPalette.Text, INK), (QPalette.Button, RAISED),
        (QPalette.ButtonText, INK), (QPalette.Highlight, ACCENT), (QPalette.HighlightedText, ON_ACCENT), (QPalette.PlaceholderText, PLACEHOLDER), (QPalette.Link, ACCENT),
    ):
        p.setColor(role, QColor(value))
    from .. import debuglog

    debuglog.watch_window(app)
    app.setPalette(p)
    app.setStyleSheet(STYLESHEET)
    return app
