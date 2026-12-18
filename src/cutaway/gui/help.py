'''The Help window: every page of the documentation, with search.'''

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QKeySequence, QShortcut, QTextDocument
from PySide6.QtWidgets import QDialog, QLineEdit, QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..helpdocs import Book, Page
from .style import ACCENT, INK, LINE, MUTED, RAISED
from .widgets import button, hbox


def render(text: str) -> str:
    '''Markdown with tables, and an id on each heading for links to it.'''
    from markdown_it import MarkdownIt

    md = MarkdownIt('commonmark', {'html': False}).enable('table')
    tokens = md.parse(text)
    for n, t in enumerate(tokens):
        if t.type == 'heading_open':
            t.attrSet('id', re.sub(r'\s', '-', re.sub(r'[^\w\- ]', '', tokens[n + 1].content.lower()).strip()))
    return md.renderer.render(tokens, md.options, {})


#: Pixels a picture can take up.
WIDE = 680

CSS = f'''
body {{ color: {INK}; font-size: 11pt; }}
h1 {{ font-size: 20pt; font-weight: 600; }} h2 {{ font-size: 15pt; font-weight: 600; margin-top: 22px; }} h3 {{ font-size: 12pt; font-weight: 600; margin-top: 16px; }}
a {{ color: {ACCENT}; }} blockquote {{ color: {MUTED}; }}
code {{ background: {RAISED}; font-family: monospace; font-size: 10pt; }}
pre {{ background: {RAISED}; font-family: monospace; font-size: 10pt; padding: 10px; border: 1px solid {LINE}; }}
th {{ text-align: left; background: {RAISED}; }} td, th {{ padding: 5px 9px; }}
'''


class HelpWindow(QDialog):
    def __init__(self, books: list[Book], parent=None, title: str = 'Help'):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowMinMaxButtonsHint, True)
        self.resize(1040, 720)
        self.books = books
        self.at: Optional[tuple[Book, Page]] = None
        self.trail: list[tuple[Book, Page]] = []
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search the help…')
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.fill)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setWordWrap(True)
        self.tree.currentItemChanged.connect(lambda item, _: self.picked(item))
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self.follow)
        self.view.document().setDefaultStyleSheet(CSS)
        self.view.document().setDocumentMargin(26)
        self.back_btn = button('Back', 'arrow-left', on_click=self.back)
        side = QWidget()
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(self.search)
        sl.addWidget(self.tree, 1)
        split = QSplitter()
        split.addWidget(side)
        split.addWidget(self.view)
        split.setSizes([270, 770])
        lay = QVBoxLayout(self)
        lay.addLayout(hbox(self.back_btn, None))
        lay.addWidget(split, 1)
        QShortcut(QKeySequence.Find, self, activated=self.search.setFocus)
        QShortcut(QKeySequence('Alt+Left'), self, activated=self.back)
        self.fill()

    def fill(self, words: str = '') -> None:
        self.tree.blockSignals(True)
        self.tree.clear()
        for book in self.books:
            top = QTreeWidgetItem([book.title])
            top.setFlags(Qt.ItemIsEnabled)
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            rows = [(p, '', '') for p in book.pages()] if not words.strip() else [(p, h, line) for p, h, line in book.search(words)[:20]]
            for page, heading, line in rows:
                name = 'Contents' if page.name == 'index' else page.title
                item = QTreeWidgetItem([f'{name}: {heading}' if heading and heading != page.title else name])
                item.setData(0, Qt.UserRole, (book, page, heading))
                item.setToolTip(0, line)
                top.addChild(item)
            if rows or not words.strip():
                self.tree.addTopLevelItem(top)
        if not self.tree.topLevelItemCount():
            none = QTreeWidgetItem(['Nothing found'])
            none.setFlags(Qt.NoItemFlags)
            self.tree.addTopLevelItem(none)
        self.tree.expandAll()
        self.tree.blockSignals(False)
        if self.at is None and self.books and self.books[0].pages():
            self.show_page(self.books[0], self.books[0].pages()[0])

    def picked(self, item) -> None:
        data = item.data(0, Qt.UserRole) if item else None
        if data:
            self.show_page(*data)

    def open(self, name: str, book: int = 0) -> bool:
        '''Shows a page by its name.'''
        page = self.books[book].page(name) if book < len(self.books) else None
        if page:
            self.show_page(self.books[book], page)
        return bool(page)

    def show_page(self, book: Book, page: Page, heading: str = '', keep: bool = True) -> None:
        if keep and self.at and self.at != (book, page):
            self.trail.append(self.at)
        self.at = (book, page)
        self.view.setHtml(self.with_pictures(render(page.text), page.path.parent))
        self.back_btn.setEnabled(bool(self.trail))
        self.setWindowTitle(f'{page.title} — {book.title} help')
        if heading:
            self.view.find(heading)
            bar = self.view.verticalScrollBar()
            bar.setValue(min(bar.maximum(), bar.value() + self.view.cursorRect().top() - 20))
            cursor = self.view.textCursor()
            cursor.clearSelection()
            self.view.setTextCursor(cursor)

    def with_pictures(self, html: str, folder: Path) -> str:
        '''Gives the view each picture at the width it has room for.'''
        for name in set(re.findall(r'<img src="([^":]+)"', html)):
            image = QImage(str(folder / name))
            if image.width() > WIDE:
                image = image.scaledToWidth(WIDE, Qt.SmoothTransformation)
            self.view.document().addResource(QTextDocument.ImageResource, QUrl(name), image)
        return html

    def back(self) -> None:
        if self.trail:
            self.show_page(*self.trail.pop(), keep=False)

    def follow(self, url: QUrl) -> None:
        text = url.toString()
        if url.scheme() in ('http', 'https', 'mailto'):
            QDesktopServices.openUrl(url)
            return
        m = re.match(r'(?:\./)?([\w-]+\.md)?(?:#(.*))?$', text)
        if not m:
            return
        if m.group(1):
            page = self.at[0].page(m.group(1))
            if page:
                self.show_page(self.at[0], page)
        if m.group(2):
            self.view.scrollToAnchor(m.group(2))


__all__ = ['HelpWindow']
