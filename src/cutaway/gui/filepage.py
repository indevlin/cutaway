'''What a file or folder of a project looks like, and what can be done with it.'''

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout, QWidget

from .. import characters, files, layout
from ..director import clock
from ..model import IMAGES, read_yaml
from indevlin.appkit.gui import threads

from . import player
from indevlin.appkit.gui.style import MUTED, icon
from .widgets import Picture, Script, button, hbox, label

FILMS = ('.mp4', '.mov', '.mkv', '.webm')
SOUNDS = ('.wav', '.mp3', '.flac', '.ogg', '.m4a')
#: ending: whether it's written by hand
TEXTS = {'.yaml': True, '.yml': True, '.md': True, '.txt': True, '.srt': True, '.vtt': True, '.json': False}


def is_page(path: Path) -> bool:
    '''A comic page, in a scene's comic folder.'''
    return path.suffix == '.yaml' and path.parent.name == 'comic' and path.stem.startswith('page-')


def kind(path: Path) -> str:
    end = path.suffix.lower()
    return 'folder' if path.is_dir() else 'picture' if end in IMAGES else 'film' if end in FILMS else 'sound' if end in SOUNDS else 'text' if end in TEXTS else 'file'


GLYPHS = {'folder': 'folder', 'picture': 'image', 'film': 'video', 'sound': 'sound', 'text': 'file-text', 'file': 'file-text'}


def small(path: Path, width: int, height: int) -> QImage:
    '''A picture read at about the size it's shown.'''
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and (size.width() > width or size.height() > height):
        reader.setScaledSize(size.scaled(width, height, Qt.KeepAspectRatio))
    return reader.read()


def film_of(path: Path) -> tuple:
    '''A frame from a tenth of the way in, as BGR, with its size and length.'''
    import cv2

    v = cv2.VideoCapture(str(path))
    try:
        count, fps = v.get(cv2.CAP_PROP_FRAME_COUNT), v.get(cv2.CAP_PROP_FPS) or 30
        v.set(cv2.CAP_PROP_POS_FRAMES, int(count * 0.1))
        ok, im = v.read()
        return (im if ok else None), int(v.get(cv2.CAP_PROP_FRAME_WIDTH)), int(v.get(cv2.CAP_PROP_FRAME_HEIGHT)), count / fps
    finally:
        v.release()


class FilePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.path: Optional[Path] = None
        self.picture = Picture()
        self.text = Script(window, self.read)
        self.grid = QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setMovement(QListView.Static)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setIconSize(QSize(200, 120))
        self.grid.setSpacing(8)
        self.grid.setUniformItemSizes(True)
        self.grid.itemActivated.connect(lambda item: window.go_to(Path(item.data(Qt.UserRole))))
        self.grid.itemClicked.connect(lambda item: self.about_one(Path(item.data(Qt.UserRole))))
        from .composer import Composer

        self.composer = Composer(window)
        self.body = QStackedWidget()
        for w in (self.picture, self.text, self.grid, self.composer):
            self.body.addWidget(w)
        self.said = label('', 'hint', True)
        self.frame_btn = button('Frame it', 'target', 'primary', 'Make a view of it, in the Framing tab', on_click=lambda: window.frame_picture(self.path))
        self.add_btn = button('Add files…', 'plus', 'primary', 'Copies them in. They can also be dropped on the folder', on_click=lambda: window.add_files(self.path))
        self.play_btn = button('Play', 'play', 'primary', on_click=self.outside)
        self.open_btn = button('Open', 'link', tip='In the program your desktop uses for it', on_click=self.outside)
        self.rename_btn = button('Rename…', 'edit', on_click=lambda: window.rename(str(self.path)))
        self.copy_btn = button('Make a copy', 'copy', on_click=lambda: window.copy(str(self.path)))
        self.delete_btn = button('Delete', 'trash', on_click=lambda: window.delete(str(self.path)))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(self.body, 1)
        lay.addWidget(self.said)
        lay.addLayout(hbox(self.delete_btn, None, self.copy_btn, self.rename_btn, self.open_btn, self.frame_btn, self.add_btn, self.play_btn))

    @staticmethod
    def read(path: Path) -> None:
        if path.name == characters.FILE and path.parent.parent.name == 'characters':
            characters.read(path.parent)
        elif path.suffix in ('.yaml', '.yml'):
            read_yaml(path)

    def show_file(self, path: Path) -> str:
        '''Shows it, and returns what is said about it under its name.'''
        fresh, self.path = path != self.path, path
        what, stuck = kind(path), files.fixed(path)
        for b, on in ((self.frame_btn, what == 'picture' and self.window_.scene is not None and (path.parent.name == 'shots' or path.parent.parent.name == 'looks')), (self.add_btn, what == 'folder'), (self.play_btn, what in ('film', 'sound')), (self.open_btn, what not in ('film', 'sound', 'text')), (self.copy_btn, what != 'folder')):
            b.setVisible(on)
        self.rename_btn.setEnabled(not stuck)
        self.delete_btn.setEnabled(not layout.section(path))
        self.rename_btn.setToolTip(stuck)
        self.open_btn.setText('Show the folder' if what == 'folder' else 'Open')
        used = files.uses(path) if what != 'folder' else []
        self.said.setText(f'Used by {", ".join(used)}.' if used else 'Nothing uses it.' if what == 'picture' and path.parent.name == 'shots' else layout.ABOUT.get(path.name, '') if what == 'folder' and stuck and path.parent.name != 'scenes' and files.scene_of(path) is None and path.parent.parent.name != 'characters' else '')
        about = [files.size(path)] if path.is_file() else [f'{files.below(path)} files']
        if is_page(path):
            self.body.setCurrentWidget(self.composer)
            self.composer.open(path)
            self.open_btn.setVisible(False)
        elif what == 'text':
            self.body.setCurrentWidget(self.text)
            self.text.text.setReadOnly(not TEXTS[path.suffix.lower()])
            self.text.open(path)
            self.text.save_btn.setVisible(TEXTS[path.suffix.lower()])
        elif what == 'folder':
            self.body.setCurrentWidget(self.grid)
            self.fill_grid(path)
        else:
            self.body.setCurrentWidget(self.picture)
            if fresh or what == 'picture':
                self.picture.put(QPixmap())
                self.picture.setText('')
            if what == 'picture':
                im = small(path, 2400, 1600)
                size = QImageReader(str(path)).size()
                about.insert(0, f'{size.width()} x {size.height()}')
                self.picture.put(QPixmap.fromImage(im)) if not im.isNull() else self.picture.setText('It cannot be read as a picture.')
            elif what == 'film':
                self.film(path)
            else:
                self.picture.setText('Sound' if what == 'sound' else f'There is nothing to show of a {path.suffix or "file like this"} here.')
        return '   '.join(about)

    def film(self, path: Path) -> None:
        from .main import pixmap

        def done(got) -> None:
            if self.path != path or isinstance(got, BaseException):
                return
            im, w, h, seconds = got
            self.picture.put(pixmap(im)) if im is not None else self.picture.setText('It cannot be read as a film.')
            self.said.setText(f'{w} x {h}, {clock(seconds)}')

        threads.start(self, lambda _job: film_of(path), on_done=done)

    def fill_grid(self, folder: Path) -> None:
        keep = self.grid.currentItem().data(Qt.UserRole) if self.grid.currentItem() else ''
        self.grid.clear()
        found = files.listed(folder)
        blank = {g: icon(g, MUTED, 48) for g in set(GLYPHS.values())}
        for p in found:
            item = QListWidgetItem(blank[GLYPHS[kind(p)]], p.name)
            item.setData(Qt.UserRole, str(p))
            item.setToolTip(p.name)
            item.setSizeHint(QSize(214, 150))
            self.grid.addItem(item)
            if str(p) == keep:
                self.grid.setCurrentItem(item)
        if not found:
            self.said.setText('Empty. Add files, or drop them on the folder.' if folder.name != 'render' else 'Nothing has been rendered.')

        def done(got) -> None:
            if self.path != folder or isinstance(got, BaseException):
                return
            for n in range(self.grid.count()):
                im = got.get(self.grid.item(n).data(Qt.UserRole))
                if im is not None and not im.isNull():
                    pm = QPixmap.fromImage(im)
                    shown = QIcon(pm)
                    shown.addPixmap(pm, QIcon.Selected)
                    self.grid.item(n).setIcon(shown)

        seen = [p for p in found if kind(p) == 'picture']
        if seen:
            threads.start(self, lambda _job: {str(p): small(p, 400, 240) for p in seen}, on_done=done)

    def about_one(self, path: Path) -> None:
        used = files.uses(path) if path.is_file() else []
        self.said.setText(f'{path.name}: double-click to open.' + (f' Used by {", ".join(used)}.' if used else ''))

    def outside(self) -> None:
        if self.path and self.window_.settle():
            player.open_file(self, self.path)


__all__ = ['GLYPHS', 'FilePage', 'kind']
