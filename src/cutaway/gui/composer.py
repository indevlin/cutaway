'''A comic page to arrange by hand: panels and bubbles are dragged, resized and retyped,
and the page is written back to its file.'''

from __future__ import annotations

import math
import re
import shutil
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QFileDialog, QGraphicsItem, QGraphicsRectItem, QGraphicsScene, QGraphicsView, QInputDialog, QVBoxLayout, QWidget,
)

from .. import comic
from ..model import IMAGES, SceneError
from .widgets import button, hbox, label, warn

HANDLE = 22


class Handle(QGraphicsRectItem):
    '''A corner to drag: the size of what it belongs to, or where a tail points.'''

    def __init__(self, parent, moved, round_: bool = False):
        super().__init__(-HANDLE / 2, -HANDLE / 2, HANDLE, HANDLE, parent)
        self.moved, self.round = moved, round_
        self.setBrush(QBrush(QColor('#2d7ff9')))
        self.setPen(QPen(QColor('white'), 3))
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemSendsGeometryChanges | QGraphicsItem.ItemIgnoresTransformations)
        self.setCursor(Qt.CrossCursor if round_ else Qt.SizeFDiagCursor)
        self.setZValue(10)

    def paint(self, p, option, widget=None):
        p.setPen(self.pen())
        p.setBrush(self.brush())
        (p.drawEllipse if self.round else p.drawRect)(self.rect())

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.moved(value)
        return super().itemChange(change, value)


class Box(QGraphicsItem):
    '''What panels and bubbles share: a box that moves and resizes, and marks the page changed.'''

    def __init__(self, composer, box):
        super().__init__()
        self.composer = composer
        self.w, self.h = max(20.0, box[2]), max(20.0, box[3])
        self.setPos(box[0], box[1])
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges)
        self.sizer = Handle(self, self.resized)
        self.sizer.setPos(self.w, self.h)
        self.sizer.setVisible(False)

    def resized(self, at: QPointF) -> None:
        self.prepareGeometryChange()
        self.w, self.h = max(20.0, at.x()), max(20.0, at.y())
        self.composer.changed()
        self.update()

    def box(self) -> list:
        return [round(self.pos().x()), round(self.pos().y()), round(self.w), round(self.h)]

    def rect(self) -> QRectF:
        return QRectF(0, 0, self.w, self.h)

    def boundingRect(self) -> QRectF:
        return self.rect().adjusted(-4, -4, 4, 4)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.composer.changed()
        elif change == QGraphicsItem.ItemSelectedHasChanged:
            self.sizer.setVisible(bool(value))
            for h in self.handles():
                h.setVisible(bool(value))
        return super().itemChange(change, value)

    def handles(self) -> list:
        return []

    def outline(self, p: QPainter) -> None:
        if self.isSelected():
            p.setPen(QPen(QColor('#2d7ff9'), 3, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.rect())


class PanelItem(Box):
    def __init__(self, composer, panel: comic.Panel):
        super().__init__(composer, panel.box)
        self.panel = panel
        self.pixmap = QPixmap(str(composer.page.file(panel.image)))
        self.setZValue(0)

    def paint(self, p: QPainter, option, widget=None) -> None:
        r = self.rect()
        if self.pixmap.isNull():
            p.fillRect(r, QColor('#888'))
            p.drawText(r, Qt.AlignCenter, f'{self.panel.image}\nnot found')
        else:
            pw, ph = self.pixmap.width(), self.pixmap.height()
            scale = max(r.width() / pw, r.height() / ph) * max(1.0, self.panel.zoom)
            fx, fy = (min(100, max(0, float(v))) / 100 for v in (self.panel.focus + [50, 50])[:2])
            left = min(max(0, fx * pw * scale - r.width() / 2), pw * scale - r.width())
            top = min(max(0, fy * ph * scale - r.height() / 2), ph * scale - r.height())
            p.drawPixmap(r, self.pixmap, QRectF(left / scale, top / scale, r.width() / scale, r.height() / scale))
        border = self.composer.page.border
        if border:
            p.setPen(QPen(QColor('black'), border))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r.adjusted(border / 2, border / 2, -border / 2, -border / 2))
        self.outline(p)

    def wheelEvent(self, event) -> None:
        '''With Ctrl, the wheel zooms the picture in its panel.'''
        if event.modifiers() & Qt.ControlModifier:
            self.panel.zoom = round(min(4.0, max(1.0, self.panel.zoom * (1.1 if event.delta() > 0 else 1 / 1.1))), 2)
            self.composer.changed()
            self.update()
            event.accept()
        else:
            event.ignore()

    def store(self) -> comic.Panel:
        self.panel.box = self.box()
        return self.panel


class BubbleItem(Box):
    def __init__(self, composer, bubble: comic.Bubble):
        super().__init__(composer, bubble.box)
        self.bubble = bubble
        self.setZValue(5)
        self.tail: Optional[Handle] = None
        if bubble.kind in ('speech', 'thought'):
            self.tail = Handle(self, self.tail_moved, True)
            tx, ty = bubble.tail or [bubble.box[0] + bubble.box[2] * 0.6, bubble.box[1] + bubble.box[3] * 1.6]
            self.tail.setPos(tx - bubble.box[0], ty - bubble.box[1])
            self.tail.setVisible(False)

    def handles(self) -> list:
        return [self.tail] if self.tail else []

    def tail_moved(self, at: QPointF) -> None:
        self.prepareGeometryChange()
        self.composer.changed()
        self.update()

    def boundingRect(self) -> QRectF:
        r = self.rect().adjusted(-8, -8, 8, 8)
        if self.tail:
            t = self.tail.pos()
            r = r.united(QRectF(t.x() - 12, t.y() - 12, 24, 24))
        if self.bubble.kind == 'sound':
            d = math.hypot(self.w, self.h)
            r = r.united(QRectF(self.w / 2 - d / 2, self.h / 2 - d / 2, d, d))
        return r

    def shape(self) -> QPainterPath:
        path = QPainterPath()
        path.addRect(self.rect())
        return path

    def paint(self, p: QPainter, option, widget=None) -> None:
        b, r = self.bubble, self.rect()
        p.setRenderHint(QPainter.Antialiasing)
        line = max(2, self.composer.page.border - 1)
        if b.kind == 'sound':
            p.save()
            p.translate(self.w / 2, self.h / 2)
            p.rotate(-b.turn)
            font = QFont('Sans', 10, QFont.Black)
            font.setPixelSize(max(12, int(fit(b.text.upper(), font, self.w, self.h, 160))))
            path = QPainterPath()
            m = QFontMetricsF(font)
            text = b.text.upper()
            path.addText(-m.horizontalAdvance(text) / 2, m.ascent() / 2 - m.descent() / 2, font, text)
            p.setPen(QPen(QColor('black'), max(3, font.pixelSize() / 12), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(QColor(250, 210, 40))
            p.drawPath(path)
            p.restore()
            self.outline(p)
            return
        fill = QColor(255, 246, 196) if b.kind == 'caption' else QColor('white')
        pen = QPen(QColor('black'), line)
        shape = QPainterPath()
        if b.kind == 'caption':
            shape.addRect(r)
        elif b.kind == 'thought':
            shape.addRoundedRect(r, min(self.w, self.h) / 2, min(self.w, self.h) / 2)
        else:
            shape.addEllipse(r)
        if self.tail and b.kind == 'speech':
            c, t = r.center(), self.tail.pos()
            ang = math.atan2(t.y() - c.y(), t.x() - c.x()) + math.pi / 2
            half = min(self.w, self.h) * 0.16
            tri = QPainterPath()
            tri.addPolygon(QPolygonF([QPointF(c.x() + math.cos(ang) * half, c.y() + math.sin(ang) * half), t,
                                      QPointF(c.x() - math.cos(ang) * half, c.y() - math.sin(ang) * half)]))
            shape = shape.united(tri)
        p.setPen(pen)
        p.setBrush(fill)
        p.drawPath(shape)
        if self.tail and b.kind == 'thought':
            c, t = r.center(), self.tail.pos()
            for k, rr in ((0.62, 0.09), (0.8, 0.06), (0.95, 0.035)):
                at = QPointF(c.x() + (t.x() - c.x()) * k, c.y() + (t.y() - c.y()) * k)
                size = min(self.w, self.h) * rr
                p.drawEllipse(at, size, size)
        pad = 0.08 if b.kind == 'caption' else 0.2
        inner = r.adjusted(self.w * pad, self.h * (0.1 if b.kind == 'caption' else 0.18), -self.w * pad, -self.h * (0.1 if b.kind == 'caption' else 0.18))
        font = QFont('Sans', 10, QFont.DemiBold)
        font.setPixelSize(max(10, int(fit(b.text, font, inner.width(), inner.height(), 48))))
        p.setFont(font)
        p.setPen(QColor(20, 20, 20))
        p.drawText(inner, (Qt.AlignLeft if b.kind == 'caption' else Qt.AlignHCenter) | Qt.AlignVCenter | Qt.TextWordWrap, b.text)
        self.outline(p)

    def mouseDoubleClickEvent(self, event) -> None:
        text, ok = QInputDialog.getMultiLineText(self.composer, 'What it says', 'Text', self.bubble.text)
        if ok:
            self.bubble.text = text.strip()
            self.composer.changed()
            self.update()

    def store(self) -> comic.Bubble:
        self.bubble.box = self.box()
        if self.tail:
            t = self.mapToScene(self.tail.pos())
            self.bubble.tail = [round(t.x()), round(t.y())]
        return self.bubble


def fit(text: str, font: QFont, w: float, h: float, top: int) -> float:
    '''The largest pixel size at which wrapped text fits a box.'''
    size = top
    while size > 10:
        font.setPixelSize(int(size))
        m = QFontMetricsF(font)
        used = m.boundingRect(QRectF(0, 0, max(1.0, w), 100000), Qt.TextWordWrap, text)
        if used.height() <= h and used.width() <= w + 1:
            break
        size -= 2
    return size


class Composer(QWidget):
    '''The page, with buttons to add to it, save it, and draw every page of its scene.'''

    saved = Signal(Path)

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.page: Optional[comic.Page] = None
        self.dirty = False
        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.view.setDragMode(QGraphicsView.RubberBandDrag)
        self.view.setBackgroundBrush(QColor('#3a3a3a'))
        self.status = label('', 'hint', True)
        self.save_btn = button('Save', 'save', 'primary', on_click=self.save)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(hbox(
            button('Panel…', 'image', tip='A picture, such as a screenshot, copied in beside the page', on_click=self.add_panel),
            button('Speech', 'chat', on_click=lambda: self.add_bubble('speech')),
            button('Thought', 'chat', on_click=lambda: self.add_bubble('thought')),
            button('Caption', 'file-text', on_click=lambda: self.add_bubble('caption')),
            button('Sound', 'sound', tip='A sound effect, lettered on the page', on_click=lambda: self.add_bubble('sound')),
            button('', 'trash', tip='Take out what is chosen', on_click=self.remove),
            None,
            button('Draw pages', 'refresh', tip="Draws every page of the scene for its website: Scene > Export to Pressroom site makes the episode", on_click=self.draw),
            self.save_btn,
        ))
        lay.addWidget(self.view, 1)
        lay.addWidget(self.status)

    def open(self, path: Path) -> None:
        if self.page and self.page.path == path and self.dirty:
            return
        try:
            self.page = comic.load(path)
        except SceneError as exc:
            self.page = None
            self.scene.clear()
            self.status.setText(str(exc))
            return
        self.build()

    def build(self) -> None:
        self.scene.clear()
        w, h = self.page.size
        ground = self.scene.addRect(0, 0, w, h, QPen(Qt.NoPen), QBrush(QColor(*comic.colour(self.page.background))))
        ground.setZValue(-1)
        for p in self.page.panels:
            self.scene.addItem(PanelItem(self, p))
        for b in self.page.bubbles:
            self.scene.addItem(BubbleItem(self, b))
        self.scene.setSceneRect(-40, -40, w + 80, h + 80)
        self.fit()
        self.dirty = False
        self.show_state()

    def fit(self) -> None:
        if self.page:
            self.view.fitInView(QRectF(0, 0, *self.page.size), Qt.KeepAspectRatio)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def changed(self) -> None:
        if not self.dirty:
            self.dirty = True
            self.show_state()

    def show_state(self) -> None:
        if not self.page:
            return
        self.save_btn.setEnabled(self.dirty)
        self.status.setText(('Unsaved changes. ' if self.dirty else '') + 'Drag to move; the blue corner resizes and the round one aims a tail. '
                            'Double-click a bubble to change its words; Ctrl and the wheel zoom a picture in its panel.')

    @property
    def path(self) -> Optional[Path]:
        return self.page.path if self.page else None

    def items_of(self, cls) -> list:
        return [i for i in self.scene.items(Qt.AscendingOrder) if isinstance(i, cls)]

    def save(self) -> bool:
        if not self.page:
            return False
        self.page.panels = [i.store() for i in self.items_of(PanelItem)]
        self.page.bubbles = [i.store() for i in self.items_of(BubbleItem)]
        self.page.save()
        self.dirty = False
        self.show_state()
        self.saved.emit(self.page.path)
        return True

    def add_panel(self) -> None:
        kinds = ' '.join(f'*{e}' for e in IMAGES)
        name, _ = QFileDialog.getOpenFileName(self, 'A picture for the panel', str(Path.home()), f'Pictures ({kinds})')
        if not name or not self.page:
            return
        src = Path(name)
        there = re.sub(r'[^\w.-]+', '-', src.name)
        if src.resolve() != (self.page.path.parent / there).resolve():
            shutil.copy2(src, self.page.path.parent / there)
        w, h = self.page.size
        item = PanelItem(self, comic.Panel(image=there, box=[w * 0.1, h * 0.1, w * 0.5, h * 0.3]))
        self.scene.addItem(item)
        self.changed()

    def add_bubble(self, kind: str) -> None:
        if not self.page:
            return
        w, h = self.page.size
        words = {'speech': 'Words.', 'thought': 'Thoughts.', 'caption': 'Meanwhile…', 'sound': 'BOOM'}[kind]
        box = [w * 0.3, h * 0.2, w * (0.4 if kind == 'sound' else 0.25), h * (0.1 if kind == 'sound' else 0.07)]
        item = BubbleItem(self, comic.Bubble(text=words, kind=kind, box=box, tail=[box[0] + box[2] * 0.6, box[1] + box[3] * 2] if kind in ('speech', 'thought') else None))
        self.scene.addItem(item)
        self.scene.clearSelection()
        item.setSelected(True)
        self.changed()

    def remove(self) -> None:
        chosen = [i for i in self.scene.selectedItems() if isinstance(i, Box)]
        for i in chosen:
            self.scene.removeItem(i)
        if chosen:
            self.changed()

    def draw(self) -> None:
        if not self.page:
            return
        if self.dirty and not self.save():
            return
        scene = self.page.path.parent.parent
        if not (scene / 'scene.yaml').is_file():
            warn(self, 'Not in a scene', 'Comic pages are drawn from a scene\'s comic folder.')
            return
        self.window_.command('draw the comic pages', ['comic', 'draw', str(scene)])
