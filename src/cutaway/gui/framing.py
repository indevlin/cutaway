'''Framing by eye: click to aim, scroll to zoom, Shift-drag a box round a person.'''

from __future__ import annotations

import math
import re
from pathlib import Path

import yaml
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QScrollArea, QSizePolicy, QSlider, QVBoxLayout, QWidget

from .. import edit
from ..camera import MOVES
from ..model import Scene, SceneError, pictures
from indevlin.appkit.gui import threads
from .filepage import small
from indevlin.appkit.gui.style import ACCENT
from .widgets import button, field, label, warn


class Stage(QWidget):
    '''The whole picture, with the frame on it.'''

    changed = Signal()

    def __init__(self):
        super().__init__()
        self.picture = QPixmap()
        self.out = (1920, 1080)
        self.at, self.zoom, self.roll = [50.0, 50.0], 1.0, 0.0
        self.box: list[float] | None = None
        self.start: QPointF | None = None
        self.setMinimumSize(300, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setCursor(Qt.CrossCursor)

    def shown(self) -> QRectF:
        size = QSize(self.picture.size()).scaled(self.size(), Qt.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())

    def geometry_of(self) -> tuple[float, float, float]:
        '''Scale, and the frame's middle in the picture's pixels, as camera.matrix works them out.'''
        w, h = max(1, self.picture.width()), max(1, self.picture.height())
        W, H = self.out
        scale = max(W / w, H / h) * self.zoom
        a = abs(math.radians(self.roll))
        hw, hh = (W * math.cos(a) + H * math.sin(a)) / (2 * scale), (H * math.cos(a) + W * math.sin(a)) / (2 * scale)
        cx, cy = w * self.at[0] / 100, h * self.at[1] / 100
        return scale, min(max(cx, hw), w - hw) if hw * 2 <= w else w / 2, min(max(cy, hh), h - hh) if hh * 2 <= h else h / 2

    def paintEvent(self, _e) -> None:  # noqa: N802
        if self.picture.isNull():
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = self.shown()
        p.drawPixmap(r, self.picture, QRectF(self.picture.rect()))
        k = r.width() / self.picture.width()
        scale, cx, cy = self.geometry_of()
        t = QTransform().translate(r.x() + cx * k, r.y() + cy * k).rotate(self.roll)
        w, h = self.out[0] / scale * k, self.out[1] / scale * k
        frame = QPainterPath()
        frame.addPolygon(t.map(corners(w, h)))
        frame.closeSubpath()
        whole = QPainterPath()
        whole.addRect(r)
        p.fillPath(whole.subtracted(frame), QColor(0, 0, 0, 120))
        p.setPen(QPen(QColor(ACCENT), 2))
        p.drawPath(frame)
        if self.box:
            x0, y0, x1, y1 = self.box
            p.setPen(QPen(QColor('#7fe0ff'), 2, Qt.DashLine))
            p.drawRect(QRectF(r.x() + x0 / 100 * r.width(), r.y() + y0 / 100 * r.height(), (x1 - x0) / 100 * r.width(), (y1 - y0) / 100 * r.height()))

    def percent(self, pos) -> list[float]:
        r = self.shown()
        return [min(100.0, max(0.0, v)) for v in ((pos.x() - r.x()) / max(1, r.width()) * 100, (pos.y() - r.y()) / max(1, r.height()) * 100)]

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.modifiers() & Qt.ShiftModifier:
            self.start = e.position()
        else:
            self.start = None
            self.at = self.percent(e.position())
        self.tell()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self.start is not None:
            a, b = self.percent(self.start), self.percent(e.position())
            self.box = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
        else:
            self.at = self.percent(e.position())
        self.tell()

    def mouseReleaseEvent(self, _e) -> None:  # noqa: N802
        if self.start is not None and self.box and (self.box[2] - self.box[0] < 2 or self.box[3] - self.box[1] < 2):
            self.box = None
        self.start = None
        self.tell()

    def wheelEvent(self, e) -> None:  # noqa: N802
        self.zoom = min(6.0, max(1.0, self.zoom * (1.06 if e.angleDelta().y() > 0 else 1 / 1.06)))
        self.tell()

    def tell(self) -> None:
        self.update()
        self.changed.emit()


def corners(w: float, h: float) -> QPolygonF:
    return QPolygonF([QPointF(-w / 2, -h / 2), QPointF(w / 2, -h / 2), QPointF(w / 2, h / 2), QPointF(-w / 2, h / 2)])


class Framing(QWidget):
    saved = Signal()

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.ep: Scene | None = None
        self.filling = False
        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setMovement(QListView.Static)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setIconSize(QSize(150, 90))
        self.list.setGridSize(QSize(164, 122))
        self.list.setFixedWidth(190)
        self.list.currentItemChanged.connect(lambda item, _: self.open(item))
        self.listed: list[tuple[str, int]] = []
        self.thumbs: dict[tuple[str, int], QIcon] = {}
        self.staged: tuple[str, int] = ('', 0)
        self.stage = Stage()
        self.stage.changed.connect(self.changed)
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setFixedSize(300, 300)
        self.views = QComboBox()
        self.views.currentIndexChanged.connect(lambda _: self.load_view())
        self.name = QLineEdit()
        self.who = QLineEdit()
        self.who.setPlaceholderText('nobody')
        self.zoom, self.roll = QSlider(Qt.Horizontal), QSlider(Qt.Horizontal)
        self.zoom.setRange(100, 600)
        self.roll.setRange(-60, 60)
        self.zoom_label, self.roll_label = label(), label()
        self.move_ = QComboBox()
        self.move_.addItem('Chosen for me', '')
        for m in MOVES:
            self.move_.addItem(m, m)
        self.zoom.valueChanged.connect(self.sliders)
        self.roll.valueChanged.connect(self.sliders)
        self.no_box = button('Clear the cut-out box', 'close', on_click=self.clear_box)
        self.put = button('Put it in the scene', 'check', 'primary', on_click=self.save)
        self.said = label('', 'hint', True)
        side = QWidget()
        side.setFixedWidth(312)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        sl.addWidget(self.view)
        sl.addWidget(field('View', self.views))
        sl.addWidget(field('Name', self.name))
        sl.addWidget(field('Who is in it', self.who, 'Names from the cast, with commas. Empty for objects and places'))
        sl.addWidget(self.zoom_label)
        sl.addWidget(self.zoom)
        sl.addWidget(self.roll_label)
        sl.addWidget(self.roll)
        sl.addWidget(field('Move', self.move_))
        sl.addWidget(self.no_box)
        sl.addWidget(self.put)
        sl.addWidget(self.said)
        sl.addStretch(1)
        mid = QVBoxLayout()
        mid.addWidget(self.stage, 1)
        mid.addWidget(label('Click to aim. Scroll to zoom. Hold Shift and drag round a person to lift them off the background.', 'hint', True))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(self.list)
        lay.addLayout(mid, 1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setFixedWidth(328)
        area.setWidget(side)
        lay.addWidget(area)

    def show_scene(self, ep: Scene) -> None:
        keep = self.views.currentData()
        self.ep = ep
        self.filling = True
        self.fill([p for folder in ep.shots for p in pictures(folder)])
        self.views.clear()
        self.views.addItem('A new one', '')
        for name in ep.views:
            self.views.addItem(name, name)
        self.views.setCurrentIndex(max(0, self.views.findData(keep)))
        self.stage.out = ep.size
        self.filling = False
        self.load_view()
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self.setEnabled(bool(self.list.count()))
        tall = f' Only its framing for {ep.shape} films is changed.' if ep.shape != 'wide' else ''
        self.said.setText('' if self.list.count() else f'No pictures yet: put them in {ep.shots[0]}')
        self.put.setToolTip(f'Writes it under views in scene.yaml.{tall}')

    def fill(self, paths: list[Path]) -> None:
        '''Lists the pictures. Small ones are read off the window's thread, and each is read once.'''
        want = [(str(p), p.stat().st_mtime_ns) for p in paths]
        if want == self.listed:
            return
        self.listed = want
        self.list.clear()
        blank = QPixmap(150, 84)
        blank.fill(Qt.transparent)
        for path, key in zip(paths, want):
            item = QListWidgetItem(self.thumbs.get(key) or QIcon(blank), path.stem)
            item.setToolTip(path.name)
            item.setData(Qt.UserRole, str(path))
            self.list.addItem(item)
        missing = [k for k in want if k not in self.thumbs]
        if not missing:
            return
        got: dict[str, QImage] = {}

        def work(job) -> None:
            for path, _ in missing:
                if self.listed is not want:
                    return
                got[path] = small(Path(path), 300, 180)
                job.line.emit(path)

        def ready(path: str) -> None:
            im = got.pop(path)
            if im.isNull():
                return
            pm = QPixmap.fromImage(im)
            icon = QIcon(pm)
            icon.addPixmap(pm, QIcon.Selected)
            self.thumbs[next(k for k in want if k[0] == path)] = icon
            if self.listed is want:
                self.list.item([k[0] for k in want].index(path)).setIcon(icon)

        threads.start(self, work, on_line=ready)

    def open(self, item) -> None:
        if item is None:
            return
        self.look()
        if not self.filling:
            self.stage.at, self.stage.zoom, self.stage.roll, self.stage.box = [50.0, 50.0], 1.0, 0.0, None
            self.changed()
        self.stage.update()

    def look(self) -> None:
        '''Puts the picture picked on the stage, once there is someone to see it.'''
        item = self.list.currentItem()
        if item is None or not self.isVisible():
            return
        path = Path(item.data(Qt.UserRole))
        key = (str(path), path.stat().st_mtime_ns if path.is_file() else 0)
        if key != self.staged:
            self.staged, self.stage.picture = key, QPixmap(str(path))

    def showEvent(self, e) -> None:  # noqa: N802
        super().showEvent(e)
        self.look()
        self.changed()

    def choose(self, path: Path) -> None:
        '''Starts a new view of this picture.'''
        self.views.setCurrentIndex(0)
        for n in range(self.list.count()):
            if self.list.item(n).data(Qt.UserRole) == str(path):
                self.list.setCurrentRow(n)

    def load_view(self) -> None:
        '''Shows a view that is in the scene already.'''
        if self.filling or self.ep is None:
            return
        name = self.views.currentData()
        if not name:
            self.name.setText('view')
            return
        v = self.ep.views[name]
        self.filling = True
        self.name.setText(name)
        self.who.setText(', '.join(v.who))
        self.move_.setCurrentIndex(max(0, self.move_.findData(v.move if isinstance(v.move, str) else '')))
        try:
            path = str(self.ep.picture(v.shot))
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.UserRole) == path:
                    self.list.setCurrentRow(i)
        except SceneError as exc:
            self.said.setText(str(exc))
        self.stage.at, self.stage.zoom, self.stage.roll = [float(n) for n in v.focus], float(v.zoom), float(v.roll)
        self.stage.box = [float(n) for n in v.cutout.box] if v.cutout and v.cutout.box else None
        self.filling = False
        self.changed()

    def sliders(self) -> None:
        if not self.filling:
            self.stage.zoom, self.stage.roll = self.zoom.value() / 100, self.roll.value() / 2
            self.stage.tell()

    def clear_box(self) -> None:
        self.stage.box = None
        self.stage.tell()

    def changed(self) -> None:
        s = self.stage
        self.filling, was = True, self.filling
        self.zoom.setValue(round(s.zoom * 100))
        self.roll.setValue(round(s.roll * 2))
        self.filling = was
        self.zoom_label.setText(f'Zoom {s.zoom:.2f}')
        self.roll_label.setText(f'Roll {s.roll:g}°')
        self.no_box.setEnabled(bool(s.box))
        self.paint_view()

    def paint_view(self) -> None:
        '''What the camera sees.'''
        s = self.stage
        if s.picture.isNull():
            return
        size = QSize(*s.out).scaled(300, 240, Qt.KeepAspectRatio)
        pm = QPixmap(size)
        pm.fill(Qt.black)
        scale, cx, cy = s.geometry_of()
        k = size.width() / s.out[0]
        p = QPainter(pm)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.translate(size.width() / 2, size.height() / 2)
        p.rotate(-s.roll)
        p.scale(scale * k, scale * k)
        p.drawPixmap(QPointF(-cx, -cy), s.picture)
        p.end()
        self.view.setPixmap(pm)
        self.view.setFixedHeight(size.height())

    def spec(self) -> dict:
        s = self.stage
        out: dict = {'shot': Path(self.list.currentItem().data(Qt.UserRole)).name}
        who = [w.strip() for w in self.who.text().split(',') if w.strip()]
        if who:
            out['who'] = who[0] if len(who) == 1 else who
        out.update({'focus': [round(n, 1) for n in s.at], 'zoom': round(s.zoom, 2)})
        if s.roll:
            out['roll'] = s.roll
        if self.move_.currentData():
            out['move'] = self.move_.currentData()
        if s.box:
            out['cutout'] = {'box': [round(n, 1) for n in s.box]}
        return out

    def save(self) -> None:
        if self.list.currentItem() is None or not self.window_.settle():
            return
        name = re.sub(r'\s+', '-', self.name.text().strip())
        path = self.ep.path
        text = path.read_text(encoding='utf-8')
        old = ((yaml.safe_load(text) or {}).get('views') or {}).get(name)
        spec = self.spec()
        if isinstance(old, dict):
            # what this panel does not show is kept
            spec = {**{k: v for k, v in old.items() if k not in ('shot', 'who', 'focus', 'zoom', 'roll', 'cutout') and not (k == 'move' and isinstance(v, str))}, **spec}
            if isinstance(old.get('cutout'), dict) and 'cutout' in spec:
                spec['cutout'] = {**old['cutout'], **spec['cutout']}
        try:
            path.write_text(edit.put_view(text, name, spec, self.ep.shape if old else 'wide'), encoding='utf-8')
        except SceneError as exc:
            warn(self, 'Not written', str(exc))
            return
        self.saved.emit()
        self.views.setCurrentIndex(max(0, self.views.findData(name)))
        self.said.setText(f'{name} is in the scene.')


__all__ = ['Framing', 'Stage']
