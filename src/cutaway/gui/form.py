"""project.yaml and scene.yaml as forms: a field for every setting, nested parts that fold away."""

from __future__ import annotations

import re
from typing import Any, Callable, Optional

import yaml
from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import forms
from ..forms import OMIT, Choice, Curve, Flag, Group, Items, Known, Named, Number, Numbers, Text, Value, Variant, Yaml, empty
from ..identity import NAME
from indevlin.appkit.gui.style import INK, icon
from .widgets import Script, button, confirm, label

ORG = 'Indevlin'


def number(text: str, whole: bool = False) -> Any:
    """A number from what was typed; None when it isn't one."""
    text = text.strip()
    if re.fullmatch(r'[-+]?\d+', text):
        return int(text)
    if whole:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def mark(w: QWidget, bad: bool) -> None:
    w.setProperty('bad', bad)
    w.setStyleSheet('border-color: #d9534f;' if bad else '')


def tool(glyph: str = '', tip: str = '', arrow: Any = None, on_click: Optional[Callable] = None) -> QToolButton:
    b = QToolButton()
    if arrow is not None:
        b.setArrowType(arrow)
    elif glyph:
        b.setIcon(icon(glyph, INK, 16))
    b.setToolTip(tip)
    b.setAutoRaise(True)
    b.setFocusPolicy(Qt.TabFocus)
    if on_click:
        b.clicked.connect(lambda _=False: on_click())
    return b


def inline(node: Any) -> bool:
    """Shown on one row beside its name, rather than as a section of its own."""
    if isinstance(node, (Text, Number, Choice, Flag, Numbers, Curve, Yaml, Value, Variant)):
        return True
    if isinstance(node, Items):
        return inline(node.item) and not isinstance(node.item, Variant)
    return False


class Editor(QWidget):
    """One field. set() and get() speak the file's values; get() is OMIT for none."""

    changed = Signal()

    def __init__(self, node: Any, known: Known):
        super().__init__()
        self.node, self.known = node, known

    def set(self, value: Any) -> None:
        raise NotImplementedError

    def get(self) -> Any:
        raise NotImplementedError

    def problems(self, where: str) -> list[str]:
        return []

    def tell(self, *_) -> None:
        self.changed.emit()


# ── single values ───────────────────────────────────────────────────────────────────────


class TextEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if getattr(node, 'long', False):
            self.w = QPlainTextEdit()
            self.w.setTabChangesFocus(True)
            self.w.setFixedHeight(self.w.fontMetrics().lineSpacing() * 3 + 16)
            self.w.textChanged.connect(self.tell)
        else:
            self.w = QLineEdit()
            self.w.textEdited.connect(self.tell)
        self.w.setPlaceholderText('none')
        lay.addWidget(self.w)

    def text(self) -> str:
        return self.w.toPlainText() if isinstance(self.w, QPlainTextEdit) else self.w.text()

    def set(self, value):
        shown = '' if empty(value) else value if isinstance(value, str) else forms.scalar(value)
        self.w.blockSignals(True)
        self.w.setPlainText(shown) if isinstance(self.w, QPlainTextEdit) else self.w.setText(shown)
        self.w.blockSignals(False)

    def get(self):
        t = self.text()
        if not t.strip():
            return OMIT
        if isinstance(self.node, Value):
            try:
                v = yaml.safe_load(t)
            except yaml.YAMLError:
                return t
            return v if isinstance(v, (int, float, bool, list, dict)) else t
        return t


class NumberEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.w = QLineEdit()
        self.w.setPlaceholderText('none')
        self.w.setMaximumWidth(150)
        self.w.textEdited.connect(self.typed)
        lay.addWidget(self.w)
        lay.addStretch(1)

    def typed(self, *_):
        mark(self.w, bool(self.w.text().strip()) and number(self.w.text(), self.node.whole) is None)
        self.tell()

    def set(self, value):
        self.w.setText('' if empty(value) else forms.scalar(value))
        mark(self.w, False)

    def get(self):
        t = self.w.text().strip()
        if not t:
            return OMIT
        n = number(t, self.node.whole)
        return t if n is None else n

    def problems(self, where):
        t = self.w.text().strip()
        return [f'{where}: {t!r} is not a {"whole " if self.node.whole else ""}number'] if t and number(t, self.node.whole) is None else []


class Combo(QComboBox):
    """A dropdown that lists what there is each time it opens or is reached."""

    def __init__(self, fill: Callable[[], None]):
        super().__init__()
        self.fill = fill
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(14)
        self.setFocusPolicy(Qt.StrongFocus)

    def showPopup(self) -> None:  # noqa: N802
        self.fill()
        super().showPopup()

    def focusInEvent(self, e) -> None:  # noqa: N802
        if e.reason() != Qt.PopupFocusReason:
            self.fill()
        super().focusInEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


SAYS = {'rooms': {'none': 'none (silence)'}, forms.CAPTIONS: {'none': 'none (no captions)'}}


class ChoiceEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.w = Combo(self.refill)
        self.w.setEditable(node.free)
        if node.free:
            self.w.lineEdit().setPlaceholderText('none')
            self.w.lineEdit().textEdited.connect(self.tell)
        self.w.activated.connect(self.tell)
        self.value: Any = OMIT
        lay.addWidget(self.w, 1)
        self.filled = False
        self.w.addItem('none', OMIT)

    def options(self) -> list[str]:
        o = self.node.options
        return list(self.known.options(o)) if isinstance(o, str) else [str(x) for x in o]

    def refill(self) -> None:
        self.filled = True
        now = self.get()
        says = SAYS.get(self.node.options, {})
        self.w.blockSignals(True)
        self.w.clear()
        self.w.addItem('none', OMIT)
        opts = self.options()
        if not empty(now) and str(now) not in opts:
            opts.append(str(now))
        for o in opts:
            self.w.addItem(says.get(o, o), o)
        self.put(now)
        self.w.blockSignals(False)

    def put(self, value) -> None:
        if empty(value):
            self.w.setCurrentIndex(0)
            if self.node.free:
                self.w.setEditText('')
            return
        n = self.w.findData(str(value))
        if n < 0:
            self.w.addItem(str(value), str(value))
            n = self.w.count() - 1
        self.w.setCurrentIndex(n)

    def set(self, value):
        self.value = value
        self.w.blockSignals(True)
        if isinstance(self.node.options, str):
            self.put(value)
        else:
            self.refill()
        self.w.blockSignals(False)

    def get(self):
        if self.node.free:
            t = self.w.currentText().strip()
            if self.w.currentIndex() > 0 and t == self.w.itemText(self.w.currentIndex()):
                return self.w.currentData()
            return OMIT if t in ('', 'none') else t
        data = self.w.currentData()
        return OMIT if data is OMIT or data is None else data


class FlagEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.w = Combo(lambda: None)
        for text, v in (('none', OMIT), ('yes', True), ('no', False)):
            self.w.addItem(text, v)
        self.w.setMinimumContentsLength(6)
        self.w.activated.connect(self.tell)
        lay.addWidget(self.w)
        lay.addStretch(1)

    def set(self, value):
        self.w.setCurrentIndex(0 if empty(value) else 1 if value else 2)

    def get(self):
        return [OMIT, True, False][max(0, self.w.currentIndex())]


class NumbersEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ws = []
        for name in node.names:
            w = QLineEdit()
            w.setPlaceholderText(name)
            w.setToolTip(name)
            w.setMaximumWidth(96)
            w.textEdited.connect(self.typed)
            self.ws.append(w)
            lay.addWidget(w)
        lay.addStretch(1)

    def typed(self, *_):
        for w in self.ws:
            mark(w, bool(w.text().strip()) and number(w.text()) is None)
        self.tell()

    def set(self, value):
        values = list(value) if isinstance(value, (list, tuple)) else []
        for n, w in enumerate(self.ws):
            w.setText(forms.scalar(values[n]) if n < len(values) else '')
            mark(w, False)

    def get(self):
        texts = [w.text().strip() for w in self.ws]
        if not any(texts):
            return OMIT
        return [number(t) if number(t) is not None else t for t in texts]

    def problems(self, where):
        texts = [w.text().strip() for w in self.ws]
        if any(texts) and not all(t and number(t) is not None for t in texts):
            return [f'{where}: give {", ".join(self.node.names)} as numbers']
        return []


class YamlEd(Editor):
    def __init__(self, node, known):
        super().__init__(node, known)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.w = QPlainTextEdit()
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.w.setFont(font)
        self.w.setTabChangesFocus(True)
        self.w.setPlaceholderText('none')
        self.w.textChanged.connect(self.typed)
        lay.addWidget(self.w)
        self.fit()

    def fit(self) -> None:
        n = max(2, min(12, self.w.document().blockCount()))
        self.w.setFixedHeight(self.w.fontMetrics().lineSpacing() * n + 16)

    def typed(self):
        self.fit()
        mark(self.w, bool(self.problems('')))
        self.tell()

    def set(self, value):
        self.w.blockSignals(True)
        self.w.setPlainText('' if empty(value) else forms.dump(value).rstrip() if isinstance(value, dict) else forms.flow(value))
        self.w.blockSignals(False)
        self.fit()

    def get(self):
        t = self.w.toPlainText()
        if not t.strip():
            return OMIT
        try:
            return yaml.safe_load(t)
        except yaml.YAMLError:
            return t

    def problems(self, where):
        t = self.w.toPlainText()
        try:
            yaml.safe_load(t)
        except yaml.YAMLError as exc:
            return [f'{where}: {str(exc).splitlines()[0]}']
        return []


class CurveEd(Editor):
    """[time, value] pairs."""

    def __init__(self, node, known):
        super().__init__(node, known)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(4)
        self.rows: list[tuple[QWidget, QLineEdit, QLineEdit]] = []
        self.add_btn = button('Add a point', 'plus', on_click=lambda: (self.add('', ''), self.tell()))
        self.lay.addLayout(self._row(self.add_btn))

    @staticmethod
    def _row(w) -> QHBoxLayout:
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(w)
        h.addStretch(1)
        return h

    def add(self, at: Any, value: Any) -> None:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        t, v = QLineEdit(forms.scalar(at) if at != '' else ''), QLineEdit(forms.scalar(value) if value != '' else '')
        t.setPlaceholderText('at')
        t.setToolTip('Seconds; end-0.5 is half a second before the end')
        v.setPlaceholderText('value')
        for w in (t, v):
            w.setMaximumWidth(110)
            w.textEdited.connect(self.tell)
        h.addWidget(t)
        h.addWidget(v)
        entry = (row, t, v)
        h.addWidget(tool('close', 'Remove this point', on_click=lambda: self.remove(entry)))
        h.addStretch(1)
        self.rows.append(entry)
        self.lay.insertWidget(len(self.rows) - 1, row)

    def remove(self, entry) -> None:
        self.rows.remove(entry)
        entry[0].deleteLater()
        self.tell()

    def set(self, value):
        for row, *_ in self.rows:
            row.deleteLater()
        self.rows = []
        if empty(value):
            return
        pairs = value if isinstance(value, list) else [[0, value]]
        for p in pairs:
            if isinstance(p, (list, tuple)) and len(p) == 2:
                self.add(*p)

    @staticmethod
    def when(text: str) -> Any:
        n = number(text)
        return n if n is not None else text.strip()

    def get(self):
        out = [
            [self.when(t.text()), number(v.text()) if number(v.text()) is not None else v.text().strip()]
            for _, t, v in self.rows
            if t.text().strip() or v.text().strip()
        ]
        return out or OMIT

    def problems(self, where):
        for _, t, v in self.rows:
            if not (t.text().strip() or v.text().strip()):
                continue
            if number(t.text()) is None and not re.fullmatch(r'\s*end\s*(-\s*[\d.]+)?\s*', t.text()):
                return [f'{where}: {t.text()!r} is not a time']
            if number(v.text()) is None:
                return [f'{where}: {v.text()!r} is not a number']
        return []


# ── sections that fold ──────────────────────────────────────────────────────────────────


class Section(QFrame):
    """A heading that opens to its editor, which is made when it is first opened."""

    toggled = Signal(bool)

    def __init__(self, title: str, make: Callable[[], Editor], value: Any = OMIT, opened: bool = False, tools: tuple = (), boxed: bool = True):
        super().__init__()
        self.make, self.value, self.editor, self.opened = make, value, None, False
        if boxed:
            self.setProperty('role', 'card')
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(2)
        head = QHBoxLayout()
        head.setSpacing(2)
        self.arrow = QToolButton()
        self.arrow.setAutoRaise(True)
        self.arrow.setArrowType(Qt.RightArrow)
        self.arrow.setFocusPolicy(Qt.NoFocus)
        self.head = QPushButton()
        self.head.setFlat(True)
        self.head.setCursor(Qt.PointingHandCursor)
        self.head.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.head.setStyleSheet('QPushButton { text-align: left; font-weight: 600; border: none; padding: 3px 2px; background: transparent; }')
        for b in (self.arrow, self.head):
            b.clicked.connect(lambda _=False: self.open(not self.is_open()))
        head.addWidget(self.arrow)
        head.addWidget(self.head, 1)
        for t in tools:
            head.addWidget(t)
        lay.addLayout(head)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(18, 2, 2, 6)
        self.body.hide()
        lay.addWidget(self.body)
        self.title(title)
        if opened:
            self.open(True)

    def title(self, text: str) -> None:
        self.head.setText(text)
        self.head.setAccessibleName(text)

    def is_open(self) -> bool:
        return self.opened

    def built(self) -> Editor:
        if self.editor is None:
            self.editor = self.make()
            self.editor.set(self.value)
            self.body_lay.addWidget(self.editor)
        return self.editor

    def open(self, yes: bool) -> None:
        if yes:
            self.built()
        self.opened = yes
        self.body.setVisible(yes)
        self.arrow.setArrowType(Qt.DownArrow if yes else Qt.RightArrow)
        self.head.setAccessibleDescription('open' if yes else 'folded')
        self.toggled.emit(yes)

    def set(self, value: Any) -> None:
        self.value = value
        if self.editor is not None:
            self.editor.set(value)

    def get(self) -> Any:
        return self.editor.get() if self.editor is not None else self.value

    def problems(self, where: str) -> list[str]:
        return self.editor.problems(where) if self.editor is not None else []


def count(value: Any) -> str:
    n = len(value) if isinstance(value, (list, dict)) else 0
    return f'   {n}' if n else ''


# ── groups, lists, named lists and kinds ────────────────────────────────────────────────


class GroupEd(Editor):
    """Named fields; nested ones fold. What the form doesn't know is kept, under Other settings."""

    def __init__(self, node: Group, known: Known, top: bool = False):
        super().__init__(node, known)
        self.top = top
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.written: list = []
        self.fields: dict[str, Any] = {}
        self.nodes: dict[str, Any] = {}
        self.more: tuple = ()
        self.more_widgets: list[QWidget] = []
        self.more_value: Any = OMIT
        self.other: Optional[Section] = None
        self.build(node.fields)

    def build(self, fields) -> list[QWidget]:
        made, grid = [], None
        for key, node in fields:
            self.nodes[key] = node
            if inline(node):
                if grid is None:
                    box = QWidget()
                    grid = QGridLayout(box)
                    grid.setContentsMargins(0, 0, 0, 0)
                    grid.setHorizontalSpacing(12)
                    grid.setVerticalSpacing(5)
                    grid.setColumnMinimumWidth(0, 120)
                    grid.setColumnStretch(1, 3)
                    grid.setColumnStretch(2, 2)
                    self.lay.addWidget(box)
                    made.append(box)
                ed = make(node, self.known)
                ed.changed.connect(self.tell)
                name = label(node.label)
                name.setToolTip(node.hint)
                ed.setToolTip(node.hint)
                ed.setAccessibleName(node.label)
                ed.setAccessibleDescription(node.hint)
                r = grid.rowCount()
                grid.addWidget(name, r, 0, Qt.AlignTop | Qt.AlignLeft)
                grid.addWidget(ed, r, 1)
                if node.hint:
                    grid.addWidget(label(node.hint, 'hint', True), r, 2, Qt.AlignTop)
                self.fields[key] = ed
            else:
                grid = None
                sec = Section(node.label, lambda n=node: self.nested(n), OMIT, opened=self.top and getattr(node, 'open', False), boxed=not self.top)
                sec.setToolTip(node.hint)
                sec.toggled.connect(lambda _o, s=sec, n=node: s.title(self.heading(n, s.get())))
                self.lay.addWidget(sec)
                made.append(sec)
                self.fields[key] = sec
        return made

    def nested(self, node) -> Editor:
        ed = make(node, self.known)
        ed.changed.connect(self.tell)
        return ed

    @staticmethod
    def heading(node, value) -> str:
        return node.label + count(value)

    def tell(self, *_):
        for key, w in self.fields.items():
            if isinstance(w, Section) and w is not self.other:
                w.title(self.heading(self.nodes[key], w.get()))
        if self.node.more and self.node.more_from in self.fields and self.fields[self.node.more_from].get() != self.more_value:
            values = self.form_values()
            self.rebuild_more(values)
            for key, _ in self.more:
                self.fields[key].set(values.get(key, OMIT))
            self.fill_other(values)
        self.changed.emit()

    def rebuild_more(self, values: dict) -> None:
        """Fields that depend on another, such as a card style's settings."""
        for key, _ in self.more:
            self.fields.pop(key, None)
            self.nodes.pop(key, None)
        for w in self.more_widgets:
            w.setParent(None)
            w.deleteLater()
        self.more_value = values.get(self.node.more_from, OMIT)
        self.more = tuple((k, n) for k, n in self.node.more(values, self.known) if k not in self.node.keys())
        self.more_widgets = self.build(self.more)
        if self.other is not None:
            self.lay.removeWidget(self.other)
            self.lay.addWidget(self.other)

    def form_values(self) -> dict:
        out = {k: w.get() for k, w in self.fields.items()}
        if self.other is not None:
            got = self.other.get()
            if isinstance(got, dict):
                out.update({k: v for k, v in got.items() if k not in out})
        return {k: v for k, v in out.items() if not empty(v)}

    def fill_other(self, values: dict) -> None:
        extra = {k: v for k, v in values.items() if k not in self.fields}
        if self.other is None:
            node = Yaml('Other settings', 'Settings this form has no field for, kept as they are')
            self.other = Section('Other settings', lambda: self.nested(node), OMIT, opened=False)
            self.lay.addWidget(self.other)
        self.other.set(extra or OMIT)
        self.other.setVisible(bool(extra))
        if extra:
            self.other.open(True)

    def set(self, value):
        value = self.node.to_form(value)
        self.set_form(value if isinstance(value, dict) else {})

    def set_form(self, value: dict) -> None:
        self.written = list(value)
        if self.node.more:
            self.rebuild_more(value)
        for key, w in self.fields.items():
            w.set(value.get(key, OMIT))
            if isinstance(w, Section):
                w.title(self.heading(self.nodes[key], value.get(key)))
        self.fill_other(value)

    def get(self):
        values = forms.ordered(self.written, [*self.node.keys(), *(k for k, _ in self.more)], self.form_values())
        out = self.node.from_form(values)
        return OMIT if empty(out) and not self.top else out

    def problems(self, where):
        out = []
        for key, w in self.fields.items():
            out += w.problems(f'{where} › {self.nodes[key].label or key}'.lstrip(' ›'))
        if self.other is not None:
            out += self.other.problems(f'{where} › Other settings'.lstrip(' ›'))
        return out


def item_label(node) -> str:
    return getattr(node, 'label', '') or 'item'


class ItemsEd(Editor):
    """A list: add, remove and move. Items with fields of their own fold."""

    def __init__(self, node: Items, known: Known):
        super().__init__(node, known)
        self.small = inline(node.item) and not isinstance(node.item, Variant)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(4)
        self.entries: list[Any] = []
        self.add_btn = button(node.add, 'plus', on_click=self.add)
        row = QHBoxLayout()
        row.addWidget(self.add_btn)
        row.addStretch(1)
        self.lay.addLayout(row)

    def summary(self, value, n) -> str:
        return (self.node.summary or (lambda v, i: f'{i + 1}. {forms.clip(v)}'))(value, n)

    def entry(self, value: Any, opened: bool = False) -> Any:
        if self.small:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            ed = make(self.node.item, self.known)
            ed.set(value)
            ed.changed.connect(self.tell)
            h.addWidget(ed, 1)
            row.get, row.set, row.problems = ed.get, ed.set, ed.problems
            box = row
        else:
            box = Section('', lambda: self.nested(), value, opened=False)
            box.toggled.connect(lambda _o: self.retitle())
        for glyph, tip, arrow, fn in (
            ('', 'Move up', Qt.UpArrow, lambda b=box: self.move(b, -1)),
            ('', 'Move down', Qt.DownArrow, lambda b=box: self.move(b, 1)),
            ('trash', 'Remove', None, lambda b=box: self.remove(b)),
        ):
            t = tool(glyph, tip, arrow, fn)
            (box.layout().itemAt(0).layout() if isinstance(box, Section) else box.layout()).addWidget(t)
        self.entries.append(box)
        self.lay.insertWidget(len(self.entries) - 1, box)
        if opened and isinstance(box, Section):
            box.open(True)
        return box

    def nested(self) -> Editor:
        ed = make(self.node.item, self.known)
        ed.changed.connect(self.tell)
        return ed

    def retitle(self) -> None:
        for n, b in enumerate(self.entries):
            if isinstance(b, Section):
                b.title(self.summary(b.get(), n))

    def tell(self, *_):
        self.retitle()
        self.changed.emit()

    def add(self) -> None:
        so_far = [v for v in (b.get() for b in self.entries)]
        new = self.node.new(so_far) if self.node.new else ({} if not self.small else OMIT)
        box = self.entry(new, opened=True)
        self.retitle()
        if isinstance(box, Section) and box.editor is not None:
            box.editor.setFocus()
        self.tell()

    def remove(self, box) -> None:
        self.entries.remove(box)
        box.setParent(None)
        box.deleteLater()
        self.tell()

    def move(self, box, by: int) -> None:
        n = self.entries.index(box)
        m = n + by
        if not 0 <= m < len(self.entries):
            return
        self.entries[n], self.entries[m] = self.entries[m], self.entries[n]
        self.lay.removeWidget(box)
        self.lay.insertWidget(m, box)
        self.tell()

    def set(self, value):
        for b in self.entries:
            b.setParent(None)
            b.deleteLater()
        self.entries = []
        for v in self.node.to_form(value):
            self.entry(v)
        self.retitle()

    def get(self):
        out = [v for v in (b.get() for b in self.entries) if not empty(v)]
        return self.node.from_form(out) if out else OMIT

    def problems(self, where):
        out = []
        for n, b in enumerate(self.entries):
            out += b.problems(f'{where} {n + 1}')
        return out

    def find(self, test: Callable[[Any], bool]) -> Optional[Section]:
        return next((b for b in self.entries if isinstance(b, Section) and test(b.get())), None)


class NamedEd(Editor):
    """A mapping: each entry a name and its settings."""

    def __init__(self, node: Named, known: Known):
        super().__init__(node, known)
        self.small = inline(node.item) and not isinstance(node.item, Variant)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(4)
        self.entries: list[tuple[Any, Any]] = []  # (name widget, value holder)
        row = QHBoxLayout()
        row.addWidget(button(node.add, 'plus', on_click=self.add))
        row.addStretch(1)
        self.lay.addLayout(row)

    def name_box(self, name: str) -> QComboBox:
        box = Combo(lambda: None)
        box.setEditable(True)
        box.lineEdit().setPlaceholderText('name')
        names = self.node.names
        opts = self.known.options(names) if isinstance(names, str) else list(names)
        for o in opts:
            box.addItem(o)
        box.setEditText(name)
        box.setMinimumContentsLength(12)
        box.editTextChanged.connect(self.tell)
        return box

    def summary(self, name: str, value: Any) -> str:
        return (self.node.summary or (lambda n, v: n))(name, value) if name else '(no name yet)'

    def entry(self, name: str, value: Any, opened: bool = False) -> None:
        name_w = self.name_box(name)
        if self.small:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            name_w.setMaximumWidth(220)
            h.addWidget(name_w)
            ed = make(self.node.item, self.known)
            ed.set(value)
            ed.changed.connect(self.tell)
            h.addWidget(ed, 1)
            holder = row
            row.get, row.problems = ed.get, ed.problems
            h.addWidget(tool('trash', 'Remove', None, lambda: self.remove(holder)))
        else:

            def body(name_w=name_w):
                ed = make(self.node.item, self.known)
                ed.changed.connect(self.tell)
                wrap = Editor(self.node.item, self.known)
                lay = QVBoxLayout(wrap)
                lay.setContentsMargins(0, 0, 0, 0)
                top = QHBoxLayout()
                top.addWidget(label('Name'))
                top.addWidget(name_w, 1)
                lay.addLayout(top)
                lay.addWidget(ed)
                wrap.set, wrap.get, wrap.problems = ed.set, ed.get, ed.problems
                return wrap

            holder = Section('', body, value, opened=False)
            holder.toggled.connect(lambda _o: self.retitle())
            holder.layout().itemAt(0).layout().addWidget(tool('trash', 'Remove', None, lambda: self.remove(holder)))
        holder.name_w = name_w
        self.entries.append((name_w, holder))
        self.lay.insertWidget(len(self.entries) - 1, holder)
        if opened and isinstance(holder, Section):
            holder.open(True)

    def retitle(self) -> None:
        for name_w, h in self.entries:
            if isinstance(h, Section):
                h.title(self.summary(name_w.currentText().strip(), h.get()))

    def tell(self, *_):
        self.retitle()
        self.changed.emit()

    def add(self) -> None:
        taken = {w.currentText().strip() for w, _ in self.entries}
        base = 'new'
        name, n = base, 2
        while name in taken:
            name, n = f'{base}-{n}', n + 1
        value = self.node.new(name) if self.node.new else OMIT
        self.entry(name, value, opened=True)
        self.entries[-1][0].setFocus()
        self.entries[-1][0].lineEdit().selectAll()
        self.tell()

    def remove(self, holder) -> None:
        self.entries = [(w, h) for w, h in self.entries if h is not holder]
        holder.setParent(None)
        holder.deleteLater()
        self.tell()

    def set(self, value):
        for _, h in self.entries:
            h.setParent(None)
            h.deleteLater()
        self.entries = []
        for name, v in self.node.to_form(value).items():
            self.entry(str(name), OMIT if v is None else v)
        self.retitle()

    def get(self):
        out = {}
        for w, h in self.entries:
            name = w.currentText().strip()
            if name:
                v = h.get()
                out[name] = None if empty(v) else v
        return self.node.from_form(out) if out else OMIT

    def problems(self, where):
        out, seen = [], set()
        for w, h in self.entries:
            name = w.currentText().strip()
            if not name:
                out.append(f'{where}: one has no name')
            elif name in seen:
                out.append(f'{where}: two are called {name}')
            seen.add(name)
            out += h.problems(f'{where} › {name}')
        return out


class VariantEd(Editor):
    """A dropdown of kinds, and the fields of the one picked."""

    def __init__(self, node: Variant, known: Known):
        super().__init__(node, known)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.kind = Combo(lambda: None)
        self.kind.setMinimumContentsLength(10)
        self.kind.setAccessibleName(f'{node.label}: kind')
        for k in node.kinds:
            self.kind.addItem(k.name)
        self.kind.activated.connect(self.switch)
        top.addWidget(self.kind)
        self.side = QHBoxLayout()
        top.addLayout(self.side, 1)
        lay.addLayout(top)
        self.below = QVBoxLayout()
        lay.addLayout(self.below)
        self.ed: Optional[Editor] = None
        self.at = -1

    def show_kind(self, n: int) -> None:
        if self.ed is not None:
            self.ed.setParent(None)
            self.ed.deleteLater()
            self.ed = None
        self.at = n
        self.kind.setCurrentIndex(n)
        node = self.node.kinds[n].node
        if node is None:
            return
        self.ed = make(node, self.known)
        self.ed.changed.connect(self.tell)
        (self.side if inline(node) else self.below).addWidget(self.ed)

    def switch(self, n: int) -> None:
        if n == self.at:
            return
        kept = self.ed.form_values() if isinstance(self.ed, GroupEd) else {}
        self.show_kind(n)
        if isinstance(self.ed, GroupEd):
            keys = set(self.ed.node.keys())
            self.ed.set_form({k: v for k, v in kept.items() if k in keys})
        self.tell()

    def set(self, value):
        k = self.node.kind_of(value)
        self.show_kind(self.node.kinds.index(k))
        if self.ed is not None:
            self.ed.set(value)

    def get(self):
        if self.ed is None:
            kind = self.node.kinds[max(self.at, 0)]
            return False if kind.name == 'Leave them out' else OMIT
        return self.ed.get()

    def problems(self, where):
        return self.ed.problems(where) if self.ed is not None else []


def make(node: Any, known: Known) -> Editor:
    for cls, ed in (
        (Group, GroupEd),
        (Items, ItemsEd),
        (Named, NamedEd),
        (Variant, VariantEd),
        (Choice, ChoiceEd),
        (Flag, FlagEd),
        (Numbers, NumbersEd),
        (Number, NumberEd),
        (Curve, CurveEd),
        (Yaml, YamlEd),
        (Text, TextEd),
        (Value, TextEd),
    ):
        if isinstance(node, cls):
            return ed(node, known)
    raise TypeError(node)


# ── the whole file ──────────────────────────────────────────────────────────────────────


class Form(QScrollArea):
    changed = Signal()

    def __init__(self, schema: Group, known: Known):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.known = known
        known.current = self.get
        self.top: Optional[GroupEd] = None
        self.top = GroupEd(schema, known, top=True)
        self.top.changed.connect(self.changed)
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 6, 14, 6)
        lay.addWidget(self.top)
        lay.addStretch(1)
        self.setWidget(page)

    def set(self, data: dict) -> None:
        self.top.set(data)

    def get(self) -> dict:
        if self.top is None:
            return {}
        got = self.top.get()
        return got if isinstance(got, dict) else {}

    def problems(self) -> list[str]:
        return self.top.problems('')

    def reveal_part(self, name: str) -> bool:
        sec = self.top.fields.get('parts')
        if not isinstance(sec, Section):
            return False
        sec.open(True)
        items = sec.editor
        found = (
            items.find(lambda v: isinstance(v, dict) and v.get('name') == name or v == name.removesuffix('-card'))
            if isinstance(items, ItemsEd)
            else None
        )
        if found is None:
            return False
        found.open(True)
        self.ensureWidgetVisible(found, 0, 40)
        return True


class FormScript(Script):
    """A YAML file as a form, or as text for those who want it."""

    def __init__(self, window, reader, known: Callable[[], Known]):
        super().__init__(window, reader)
        self.known_for = known
        self.form: Optional[Form] = None
        self.form_dirty = False
        self.warned = False
        self.notes = 0
        self.note = label('', 'hint', True)
        self.note.hide()
        self.stack = QStackedWidget()
        lay = self.layout()
        lay.removeWidget(self.text)
        self.stack.addWidget(self.text)
        lay.insertWidget(0, self.note)
        lay.insertWidget(1, self.stack, 1)
        self.toggle = button('Edit as text', 'edit', tip='The file as YAML; comments are kept', on_click=lambda: self.use_text(not self.as_text()))
        lay.itemAt(lay.count() - 1).layout().insertWidget(0, self.toggle)
        self.text_mode = QSettings(ORG, NAME).value('edit_as_text', False, type=bool)

    def as_text(self) -> bool:
        return self.stack.currentWidget() is self.text

    @property
    def dirty(self) -> bool:
        return self.text.document().isModified() or self.form_dirty

    def schema(self) -> Group:
        return forms.SCHEMAS[self.path.name]

    def open(self, path, force: bool = False) -> None:
        if self.path == path and self.dirty and not force:
            return
        same = self.path == path and self.form is not None and not force
        if not same:
            self.form_dirty = False
        if same:
            try:
                if path.read_text(encoding='utf-8') == self.text.toPlainText():
                    self.read_at = path.stat().st_mtime
                    self.check()
                    return
            except OSError:
                pass
        super().open(path, force)
        self.form_dirty = False
        self.warned = False
        self.build_form()
        self.show_mode()

    def build_form(self, loud: bool = False) -> bool:
        """A form for the text; False when the text can't be one."""
        try:
            data = yaml.safe_load(self.text.toPlainText()) or {}
        except yaml.YAMLError as exc:
            self.form_failed(str(exc).splitlines()[0], loud)
            return False
        if not isinstance(data, dict):
            self.form_failed('it is not a mapping of settings', loud)
            return False
        if self.form is not None:
            self.stack.removeWidget(self.form)
            self.form.deleteLater()
        self.form = Form(self.schema(), self.known_for())
        self.form.set(data)
        self.form.changed.connect(self.edited)
        self.stack.addWidget(self.form)
        self.notes = forms.comments(self.text.toPlainText())
        return True

    def form_failed(self, why: str, loud: bool = False) -> None:
        if self.form is not None:
            self.stack.removeWidget(self.form)
            self.form.deleteLater()
            self.form = None
        if loud or not self.text_mode:
            self.say(f'Shown as text: it cannot be a form until it reads as YAML ({why})', True)

    def show_mode(self) -> None:
        text = self.text_mode or self.form is None
        self.stack.setCurrentWidget(self.text if text else self.form)
        self.toggle.setText('Edit as form' if text else 'Edit as text')
        self.toggle.setEnabled(self.form is not None or not text or self.path is not None)
        self.note.setText(
            f'This file has {self.notes} comment{"s" * (self.notes != 1)}. Saving from the form leaves them out; Edit as text keeps them.'
            if self.notes and not text
            else ''
        )
        self.note.setVisible(bool(self.note.text()))

    def edited(self) -> None:
        self.form_dirty = True
        self.typed()

    def use_text(self, yes: bool) -> None:
        if yes and self.form is not None and self.form_dirty:
            bad = self.form.problems()
            if bad:
                self.say(bad[0], True)
                return
            self.text.setPlainText(forms.dump(self.form.get()))
            self.text.document().setModified(True)
            self.form_dirty = False
        elif not yes and self.as_text():
            if not self.build_form(loud=True):
                return
            self.form_dirty = self.text.document().isModified()
        self.text_mode = yes
        QSettings(ORG, NAME).setValue('edit_as_text', yes)
        self.show_mode()

    def save(self) -> None:
        if self.as_text() or self.form is None:
            self.form_dirty = False
            super().save()
            if not self.dirty:
                self.build_form()
                self.show_mode()
            return
        if self.path is None or not self.dirty:
            return
        bad = self.form.problems()
        if bad:
            self.say(bad[0], True)
            return
        if self.notes and not self.warned:
            if not confirm(
                self,
                'Comments',
                f'{self.path.name} has {self.notes} comment{"s" * (self.notes != 1)}. Saving from the form leaves them out.\n\nEdit as text keeps them.',
                'Save without them',
            ):
                return
            self.warned = True
        if self.path.stat().st_mtime != self.read_at and not confirm(
            self, 'Changed elsewhere', f'{self.path.name} was changed outside this window. Save over that?', 'Save over it'
        ):
            return
        text = forms.dump(self.form.get())
        self.path.write_text(text, encoding='utf-8')
        self.read_at = self.path.stat().st_mtime
        self.text.blockSignals(True)
        self.text.setPlainText(text)
        self.text.blockSignals(False)
        self.text.document().setModified(False)
        self.form_dirty = False
        self.notes = 0
        self.show_mode()
        self.check()
        self.window_.reread()

    def find(self, words: str) -> None:
        if not self.as_text() and self.form is not None and words.startswith('name: '):
            if self.form.reveal_part(words.removeprefix('name: ')):
                return
        super().find(words)
