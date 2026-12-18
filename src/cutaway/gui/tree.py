'''The tree beside every page: folders that open, files and records, what state each is in.

The same file is in Cutaway, Pressroom and Proprietor (through Pressroom); only the import below differs.
'''

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PySide6.QtWidgets import QAbstractItemView, QFrame, QMenu, QStyle, QStyledItemDelegate, QTreeWidget, QTreeWidgetItem

from . import style
from .style import icon

ROW = Qt.UserRole + 1
STEP = 15


@dataclass
class Row:
    '''One line. Rows come parents first; ``parent`` is the key of the row it is under.'''

    key: str
    title: str
    sub: str = ''  # a second line
    note: str = ''  # at the right, shown only when the title fits
    glyph: str = ''
    parent: str = ''
    item: object = None  # what picking it opens
    folder: bool = False
    open: bool = False  # at first
    dim: bool = False
    strong: bool = False
    section: bool = False  # a heading
    picks: bool = False  # can be picked with no item
    moves: bool = False  # can be dragged
    tip: str = ''


def _chevron(down: bool):
    if not down:
        return icon('chevron-right', style.MUTED, 12)
    got = icon('chevron-down', style.MUTED, 12)
    return got if not got.isNull() else icon('chevron', style.MUTED, 12)


class Painter(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        row: Row = index.data(ROW)
        return QSize(60, 36 if row.section else 48 if row.sub else 29)

    def paint(self, p: QPainter, option, index) -> None:
        row: Row = index.data(ROW)
        r = option.rect.adjusted(0, 0, -8, 0)
        p.save()
        x = r.left() + 2
        picked = bool(option.state & QStyle.State_Selected)
        ink = QColor(style.MUTED if row.dim else style.INK)
        if row.glyph:
            glyph = 'folder-open' if row.glyph == 'folder' and self.parent().isExpanded(index) else row.glyph
            colour = style.ACCENT if row.strong else style.MUTED if row.folder or row.dim else style.INK
            icon(glyph, colour, 16).paint(p, QRect(x, r.center().y() - 7 if not row.sub else r.top() + 7, 16, 16))
            x += 23
        base = QFont(option.font)
        if row.section:
            r = r.adjusted(0, 7, 0, 0)
            ink = QColor(style.INK if picked else style.MUTED)
            base.setCapitalization(QFont.AllUppercase)
            base.setLetterSpacing(QFont.PercentageSpacing, 108)
            base.setPointSizeF(max(7.5, base.pointSizeF() - 1.5))
            base.setWeight(QFont.DemiBold)
        small = QFont(base)
        small.setPointSizeF(max(7.5, base.pointSizeF() - 1.5))
        room = r.right() - x
        if picked or row.strong or row.folder and row.item is None and not self.parent().pick_all:
            base.setWeight(QFont.DemiBold)
        line = QRect(x, r.top(), room, r.height()) if not row.sub else QRect(x, r.top() + 4, room, 21)
        p.setFont(base)
        free = room - p.fontMetrics().horizontalAdvance(row.title) - 12  # the name comes first
        if row.note and free > 16:
            p.setFont(small)
            width = min(p.fontMetrics().horizontalAdvance(row.note) + 2, free)
            p.setPen(QColor(style.MUTED))
            p.drawText(QRect(r.right() - width, line.top(), width, line.height()), Qt.AlignVCenter | Qt.AlignRight, p.fontMetrics().elidedText(row.note, Qt.ElideRight, width))
            room -= width + 10
        p.setFont(base)
        p.setPen(ink)
        p.drawText(QRect(x, line.top(), room, line.height()), Qt.AlignVCenter | Qt.AlignLeft, p.fontMetrics().elidedText(row.title, Qt.ElideRight, room))
        if row.sub:
            p.setFont(small)
            p.setPen(QColor(style.MUTED))
            whole = r.right() - x
            p.drawText(QRect(x, r.top() + 25, whole, 18), Qt.AlignVCenter | Qt.AlignLeft, p.fontMetrics().elidedText(row.sub, Qt.ElideRight, whole))
        p.restore()


class Tree(QTreeWidget):
    picked = Signal(str)
    dropped = Signal(str, str)  # what, and the row it was let go on ('' for the empty space below)
    rename = Signal(str)
    remove = Signal(str)
    opened = Signal(str)  # double-clicked
    brought = Signal(list, str)  # files from outside, and the row they were let go on

    def __init__(self, parent=None, pick_all: bool = False, takes_files: bool = False):
        '''``pick_all``: every row can be picked, not only those with an item. ``takes_files``: files can be dropped on it from outside.'''
        super().__init__(parent)
        self.pick_all = pick_all
        self.takes_files = takes_files
        self.setObjectName('files')
        self.setProperty('role', 'files')
        self.setHeaderHidden(True)
        self.setIndentation(STEP)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setItemDelegate(Painter(self))
        look = self.palette()
        look.setColor(QPalette.Highlight, Qt.transparent)  # drawRow marks the row picked
        self.setPalette(look)
        self.setMouseTracking(True)
        self.setAutoExpandDelay(500)
        self.setExpandsOnDoubleClick(False)
        self.header().setStretchLastSection(True)
        self.nodes: dict[str, QTreeWidgetItem] = {}
        self.shut: dict[str, bool] = {}  # what was opened or closed by hand
        self.searching = False
        self.can_drop: Callable[[str, str], bool] = lambda what, where: True
        self.menu_for: Callable[[str], list] = lambda key: []
        self.over = ''
        self._drags(takes_files)
        self.currentItemChanged.connect(lambda now, _: self.picked.emit(self.key(now)) if now is not None else None)
        self.itemExpanded.connect(lambda node: self._kept(node, False))
        self.itemCollapsed.connect(lambda node: self._kept(node, True))
        self.itemDoubleClicked.connect(self._double)
        self.itemClicked.connect(self._clicked)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def _drags(self, on: bool) -> None:
        self.setDragEnabled(on)
        self.setAcceptDrops(on or self.takes_files)
        self.setDragDropMode(QAbstractItemView.DragDrop if on or self.takes_files else QAbstractItemView.NoDragDrop)

    # ── filling ──────────────────────────────────────────────────────────────────────────

    def pickable(self, row: Row) -> bool:
        return self.pick_all or row.item is not None or row.picks

    def fill(self, rows: list[Row], keep: str = '', searching: bool = False) -> None:
        '''Shows these rows, with the same folders open, the same place and ``keep`` picked. Says nothing about it.'''
        self.blockSignals(True)
        at = self.verticalScrollBar().value()
        self.searching = searching
        self.clear()
        self.nodes = {}
        for row in rows:
            node = QTreeWidgetItem()
            node.setData(0, ROW, row)
            node.setData(0, Qt.DisplayRole, row.title)  # for typing to find it, and for screen readers
            if row.tip:
                node.setToolTip(0, row.tip)
            flags = Qt.ItemIsEnabled | Qt.ItemIsDropEnabled
            if self.pickable(row):
                flags |= Qt.ItemIsSelectable
            if row.moves:
                flags |= Qt.ItemIsDragEnabled
            node.setFlags(flags)
            above = self.nodes.get(row.parent)
            above.addChild(node) if above is not None else self.addTopLevelItem(node)
            self.nodes[row.key] = node
        self.setRootIsDecorated(any(r.parent in self.nodes or r.folder for r in rows))
        self._drags(any(r.moves for r in rows))
        for row in rows:
            self.nodes[row.key].setExpanded(searching or not self.shut.get(row.key, not row.open))
        if keep in self.nodes:
            self.reveal(keep)
            self.setCurrentItem(self.nodes[keep])
        self.verticalScrollBar().setValue(at)
        if keep in self.nodes:
            self.scrollToItem(self.nodes[keep])
        self.blockSignals(False)

    def reveal(self, key: str) -> None:
        node = self.nodes[key].parent()
        while node is not None:
            node.setExpanded(True)
            node = node.parent()

    @staticmethod
    def key(node: Optional[QTreeWidgetItem]) -> str:
        return node.data(0, ROW).key if node is not None else ''

    def row(self, key: str = '') -> Optional[Row]:
        node = self.nodes.get(key) if key else self.currentItem()
        return node.data(0, ROW) if node is not None else None

    def select(self, key: str) -> bool:
        if key not in self.nodes:
            return False
        self.reveal(key)
        self.setCurrentItem(self.nodes[key])
        self.scrollToItem(self.nodes[key])
        return True

    def mark(self, key: str) -> None:
        '''Shows a row as the one picked, without opening it.'''
        self.blockSignals(True)
        if not self.select(key):
            self.setCurrentItem(None)
        self.blockSignals(False)
        self.viewport().update()

    def _kept(self, node: QTreeWidgetItem, shut: bool) -> None:
        if not self.searching:
            self.shut[self.key(node)] = shut

    # ── the mouse and the keyboard ───────────────────────────────────────────────────────

    def _clicked(self, node: QTreeWidgetItem, _column: int) -> None:
        if not node.flags() & Qt.ItemIsSelectable:
            node.setExpanded(not node.isExpanded())

    def _double(self, node: QTreeWidgetItem, _column: int) -> None:
        if node.childCount() and node.flags() & Qt.ItemIsSelectable:
            node.setExpanded(not node.isExpanded())
        self.opened.emit(self.key(node))

    def _menu(self, pos) -> None:
        node = self.itemAt(pos)
        if node is not None and node.flags() & Qt.ItemIsSelectable:
            self.setCurrentItem(node)
        entries = self.menu_for(self.key(node))
        if not entries:
            return
        menu = QMenu(self)
        for entry in entries:
            if entry is None:
                menu.addSeparator()
                continue
            text, glyph, fn, *off = entry
            action = menu.addAction(icon(glyph, style.INK, 18), text, fn) if glyph else menu.addAction(text, fn)
            action.setEnabled(not off or not off[0])
        menu.exec(self.viewport().mapToGlobal(pos))

    def keyPressEvent(self, e) -> None:  # noqa: N802
        key = self.key(self.currentItem())
        if key and e.key() == Qt.Key_F2:
            self.rename.emit(key)
        elif key and e.key() == Qt.Key_Delete:
            self.remove.emit(key)
        elif key and e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.opened.emit(key)
        else:
            super().keyPressEvent(e)

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        outside = self.takes_files and e.mimeData().hasUrls()
        if outside or e.source() is self:
            e.acceptProposedAction()
        super().dragEnterEvent(e)
        if outside:
            e.acceptProposedAction()

    def _fits(self, e, where: str) -> bool:
        if e.source() is self:
            return self.can_drop(self.key(self.currentItem()), where)
        return self.takes_files and bool(where) and e.mimeData().hasUrls()

    def dragMoveEvent(self, e) -> None:  # noqa: N802
        super().dragMoveEvent(e)
        self.over = self.key(self.itemAt(e.position().toPoint()))
        if self._fits(e, self.over):
            if e.source() is not self:
                e.setDropAction(Qt.CopyAction)
            e.accept()
        else:
            self.over = ''
            e.ignore()
        self.viewport().update()

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        super().dragLeaveEvent(e)
        self.over = ''
        self.viewport().update()

    def dropEvent(self, e) -> None:  # noqa: N802
        where, self.over = self.key(self.itemAt(e.position().toPoint())), ''
        self.viewport().update()
        if not self._fits(e, where):
            e.ignore()
            return
        if e.source() is self:
            what = self.key(self.currentItem())
            e.setDropAction(Qt.IgnoreAction)
            e.accept()
            QTimer.singleShot(0, self, lambda: self.dropped.emit(what, where))
        else:
            given = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.setDropAction(Qt.CopyAction)
            e.accept()
            QTimer.singleShot(0, self, lambda: self.brought.emit(given, where))

    # ── drawing ──────────────────────────────────────────────────────────────────────────

    def drawRow(self, p: QPainter, option, index) -> None:  # noqa: N802
        gap = 7 if index.data(ROW).section else 0
        r = QRect(3, option.rect.top() + 1 + gap, self.viewport().width() - 6, option.rect.height() - 2 - gap)
        picked = self.selectionModel().isSelected(index)
        under = self.viewport().mapFromGlobal(self.cursor().pos())
        hover = self.viewport().underMouse() and option.rect.top() <= under.y() <= option.rect.bottom()
        target = bool(self.over) and index.data(ROW).key == self.over
        if picked or hover or target:
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(style.ACCENT), 1.5) if target else Qt.NoPen)
            p.setBrush(QColor(style.ACCENT_SOFT if picked or target else style.HOVER))
            p.drawRoundedRect(r, 5, 5)
            p.restore()
        super().drawRow(p, option, index)

    def drawBranches(self, p: QPainter, rect, index) -> None:  # noqa: N802
        if self.model().hasChildren(index):
            at = QRect(rect.right() - STEP + 3, rect.center().y() - (3 if index.data(ROW).section else 6), 13, 13)
            _chevron(self.isExpanded(index)).paint(p, at)


__all__ = ['Row', 'Tree']
