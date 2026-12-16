'''Cutaway's window: projects and scenes on the left, the open one on the right.'''

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QImage, QKeySequence, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QScrollArea,
    QSizePolicy, QSlider, QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .. import NAME, __version__, cardshop, checks, config, edit, publish, render, targets, voices
from ..config import ConfigError
from ..director import clock, plain, timeline
from ..helpdocs import book
from ..model import Scene, SceneError, frozen_note, load, read_yaml
from ..styles import StyleError
from . import threads
from .framing import Framing
from .jobs import Jobs
from .style import icon, start
from .widgets import ask, button, card, confirm, hbox, label, mono, warn

ERRORS = (SceneError, StyleError, ConfigError, targets.TargetError, voices.VoiceError, OSError)


def pixmap(im) -> QPixmap:
    '''An OpenCV picture.'''
    h, w = im.shape[:2]
    return QPixmap.fromImage(QImage(im[:, :, :3].tobytes(), w, h, w * 3, QImage.Format_BGR888))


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
        self.say('Nothing wrong with what it says')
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


class Preview(QWidget):
    '''Any moment of the scene, and the list of its cuts.'''

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.ep: Optional[Scene] = None
        self.tl = None
        self.drawing = False
        self.asked: Optional[float] = None
        self.picture = Picture()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.moved)
        self.time = label('0:00.00')
        self.cuts = QTableWidget(0, 4)
        self.cuts.setHorizontalHeaderLabels(['At', 'For', 'Part', 'What is seen and said'])
        head = self.cuts.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for n in range(3):
            head.setSectionResizeMode(n, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(3, QHeaderView.Stretch)
        self.cuts.verticalHeader().setVisible(False)
        self.cuts.setShowGrid(False)
        self.cuts.setWordWrap(True)
        self.cuts.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.cuts.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cuts.currentCellChanged.connect(lambda row, *_: self.jump(row))
        self.cuts.cellDoubleClicked.connect(lambda row, _c: window.show_in_script(self.tl.cuts[row]))
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 8, 0, 0)
        tl.addWidget(self.picture, 1)
        row = hbox(self.time)
        row.addWidget(self.slider, 1)
        row.addWidget(button('Save this frame', 'image', tip='Into render/, without its caption', on_click=self.keep))
        tl.addLayout(row)
        split = QSplitter(Qt.Vertical)
        split.addWidget(top)
        split.addWidget(self.cuts)
        split.setSizes([460, 240])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(split)

    def show_scene(self, ep: Scene, tl) -> None:
        when = self.slider.value() / 20 if self.ep and self.ep.path == ep.path else 0
        self.ep, self.tl = ep, tl
        self.cuts.blockSignals(True)
        self.cuts.setRowCount(len(tl.cuts))
        for r, cut in enumerate(tl.cuts):
            what = [cut.view.name if cut.view else cut.part.card]
            what += [f'{ep.person(s.line.who).name or "Announcer"}: {plain(s.line.text)}' + ('' if s.voice else '  (no voice)') for s in tl.spoken if cut.start <= s.start < cut.end]
            for c, text in enumerate((clock(cut.start), f'{cut.length:.1f} s', cut.part.name, '\n'.join(what))):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignLeft | Qt.AlignTop)
                self.cuts.setItem(r, c, item)
        self.cuts.resizeRowsToContents()
        self.cuts.blockSignals(False)
        self.slider.blockSignals(True)
        self.slider.setRange(0, max(0, round(tl.end * 20) - 1))
        self.slider.setValue(round(when * 20))
        self.slider.blockSignals(False)
        self.moved()

    def jump(self, row: int) -> None:
        if self.tl and 0 <= row < len(self.tl.cuts):
            cut = self.tl.cuts[row]
            self.slider.setValue(round((cut.start + min(cut.length / 2, 1.5)) * 20))

    def moved(self, *_) -> None:
        when = self.slider.value() / 20
        self.time.setText(f'{clock(when)} of {clock(self.tl.end)}')
        self.draw(when)

    def draw(self, when: float) -> None:
        '''Draws off the window's thread; only the latest moment asked for is drawn next.'''
        self.asked = when
        if self.drawing or self.ep is None:
            return
        self.drawing, self.asked = True, None
        ep, tl = self.ep, self.tl

        def done(result) -> None:
            self.drawing = False
            if isinstance(result, BaseException):
                self.picture.put(QPixmap())
                self.picture.setText(str(result))
            else:
                self.picture.put(pixmap(result))
            if self.asked is not None:
                self.draw(self.asked)

        threads.start(self, lambda _job: render.still(ep, tl, when, scale=min(1.0, 960 / max(ep.size))), on_done=done)

    def keep(self) -> None:
        when = self.slider.value() / 20
        self.window_.command(f'frame at {clock(when)}', ['still', str(self.ep.path.parent), f'{when:g}', '--clean', *self.window_.target_args()])


class Films(QWidget):
    '''What has been made, for what, and where it was uploaded.'''

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.ep: Optional[Scene] = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(label('One film for each target. Upload them yourself, then keep the addresses here.', 'hint', True))
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(['Target', 'Shape', 'Length', 'Film', 'Address it was uploaded to'])
        head = self.table.horizontalHeader()
        head.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for n in range(4):
            head.setSectionResizeMode(n, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.itemChanged.connect(self.address)
        self.table.cellDoubleClicked.connect(lambda row, col: self.play() if col == 3 else None)
        lay.addWidget(self.table, 1)
        lay.addLayout(
            hbox(
                button('Play', 'play', on_click=self.play),
                button('Show the folder', 'folder-open', on_click=lambda: self.window_.show_folder(self.ep.finished if self.ep.finished.is_dir() else self.ep.path.parent)),
                button('Targets…', 'target', on_click=window.choose_targets),
                None,
                button('Render every target', 'video', on_click=lambda: window.render_all()),
            )
        )
        box = card()
        row = QHBoxLayout(box)
        row.setContentsMargins(14, 12, 14, 12)
        self.poster = QLabel()
        self.poster.setFixedSize(240, 135)
        self.poster.setAlignment(Qt.AlignCenter)
        row.addWidget(self.poster)
        col = QVBoxLayout()
        col.addWidget(label('For a website', 'section'))
        self.about = label('', 'hint', True)
        col.addWidget(self.about)
        col.addLayout(hbox(button('Write it again', 'refresh', on_click=lambda: window.command('write the files for a website', ['export', str(self.ep.path.parent)], window.reread)), None))
        col.addStretch(1)
        row.addLayout(col, 1)
        lay.addWidget(box)

    def show_scene(self, ep: Scene) -> None:
        self.ep = ep
        data = publish.read_json(publish.manifest(ep))
        films = {f.get('target'): f for f in data.get('films') or []}
        links = publish.links(ep)
        known = ep.targets or {'web': targets.Target('web', ep.size)}
        self.names = list(dict.fromkeys([*known, *films, *links]))
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.names))
        for r, name in enumerate(self.names):
            t, f = known.get(name), films.get(name)
            there = f and (ep.finished / str(f['file'])).is_file()
            cells = (name, f'{t.size[0]} x {t.size[1]}' if t else '', clock(f['seconds']) if there else '', f['file'] if there else 'not rendered', links.get(name, ''))
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c < 4:
                    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                self.table.setItem(r, c, item)
        if self.names:
            self.table.setCurrentCell(0, 4)
        self.table.blockSignals(False)
        picture = ep.finished / f'{ep.id}-poster.jpg'
        if picture.is_file():
            self.poster.setPixmap(QPixmap(str(picture)).scaled(240, 135, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.poster.setText('No poster yet')
        self.about.setText(
            f'{publish.manifest(ep).name}, beside the film, holds the title, cast, transcript, poster and these addresses, for a website to read.'
            if data else 'Written when the film is rendered: the title, cast, transcript, poster and addresses, for a website to read.'
        )

    def address(self, item) -> None:
        if item.column() == 4:
            try:
                publish.link(self.ep, item.text().strip(), self.names[item.row()])
            except SceneError as exc:
                warn(self, 'Not kept', str(exc))
            self.show_scene(self.ep)

    def play(self) -> None:
        r = self.table.currentRow()
        if r >= 0 and (p := self.ep.finished / self.table.item(r, 3).text()).is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


class Cards(QWidget):
    '''The project's title cards.'''

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.project: Optional[Path] = None
        self.list = QTreeWidget()
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setFixedWidth(250)
        self.list.currentItemChanged.connect(lambda item, _: self.draw(item))
        self.picture = Picture()
        self.freeze = button('Freeze', 'layers', tip='Keeps the card as a clip, the same in every scene', on_click=self.frozen)
        side = QVBoxLayout()
        side.addWidget(self.list, 1)
        side.addLayout(hbox(button('Add…', 'plus', on_click=self.add), button('See the styles', 'grid', on_click=lambda: window.command('card styles', ['card', 'sheet', '--project', self.project.name]))))
        right = QVBoxLayout()
        right.addWidget(self.picture, 1)
        right.addLayout(hbox(label('Its settings are in the project file, under cards.', 'hint'), None, button('Play', 'play', on_click=self.play), self.freeze))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addLayout(side)
        lay.addLayout(right, 1)

    def show_project(self, project: Path) -> None:
        self.project = project
        keep = self.name()
        self.list.clear()
        old = cardshop.stale(project)
        for name, spec in (read_yaml(project / 'project.yaml').get('cards') or {}).items():
            state = 'frozen, changed since' if name in old else 'frozen' if frozen_note(project, name) else ''
            item = QTreeWidgetItem([f'{name}   {(spec or {}).get("style", "")}' + (f'   {state}' if state else '')])
            item.setData(0, Qt.UserRole, name)
            self.list.addTopLevelItem(item)
            if name == keep:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.topLevelItemCount():
            self.list.setCurrentItem(self.list.topLevelItem(0))

    def name(self) -> str:
        item = self.list.currentItem()
        return item.data(0, Qt.UserRole) if item else ''

    def draw(self, item) -> None:
        if item is None:
            return
        project, name = self.project, item.data(0, Qt.UserRole)
        self.freeze.setText('Thaw' if frozen_note(project, name) else 'Freeze')

        def done(result) -> None:
            if isinstance(result, BaseException):
                self.picture.put(QPixmap())
                self.picture.setText(str(result))
            elif name == self.name():
                self.picture.put(pixmap(result))

        threads.start(self, lambda _job: cardshop.still(cardshop.card_scene(project, name), scale=0.5), on_done=done)

    def add(self) -> None:
        from .. import styles

        name, style = QLineEdit(), QComboBox()
        for s in sorted(styles.available(self.project)):
            style.addItem(f'{s}: {styles.read(s, self.project).get("about", "")}', s)
        if ask(self, 'New card', [('Name', name, 'What scenes call it'), ('Style', style, '')], 'Add'):
            try:
                cardshop.add(self.project, name.text().strip(), style.currentData())
            except ERRORS as exc:
                warn(self, 'Not added', str(exc))
            self.window_.reread()

    def play(self) -> None:
        if self.name():
            self.window_.command(f'card {self.name()}', ['card', 'play', self.name(), '--project', self.project.name])

    def frozen(self) -> None:
        if self.name():
            self.window_.command(f'{self.freeze.text().lower()} {self.name()}', ['card', self.freeze.text().lower(), self.name(), '--project', self.project.name], self.window_.reread)


class Voices(QWidget):
    '''Casting: who has a voice, in which moods, and candidates for the next.'''

    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.project: Optional[Path] = None
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(['Who and mood', ''])
        self.tree.setFixedWidth(330)
        self.tree.currentItemChanged.connect(lambda *_: self.picked())
        self.about = mono(QPlainTextEdit())
        self.about.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.save_btn = button('Save', 'save', on_click=self.save)
        self.tries = QTableWidget(0, 2)
        self.tries.setHorizontalHeaderLabels(['Number', 'Length'])
        self.tries.horizontalHeader().setStretchLastSection(True)
        self.tries.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.tries.verticalHeader().setVisible(False)
        self.tries.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tries.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tries.cellDoubleClicked.connect(lambda *_: self.play())
        self.count = QSpinBox()
        self.count.setRange(1, 24)
        self.count.setValue(6)
        self.act = QCheckBox('Act it: follow the mood\'s style')
        right = QVBoxLayout()
        right.addWidget(label('Who they are and what each clip says', 'section'))
        right.addWidget(self.about, 1)
        right.addLayout(hbox(label('voice.yaml', 'hint'), None, self.save_btn))
        right.addWidget(label('Candidates', 'section'))
        right.addWidget(self.tries, 1)
        self.make_btn = button('Make candidates', 'users', 'primary', on_click=self.make)
        self.keep_btn = button('Keep this one', 'check', on_click=self.keep)
        right.addLayout(hbox(self.make_btn, self.count, self.act, None, button('Play', 'play', on_click=self.play), self.keep_btn))
        self.said = label('', 'hint', True)
        right.addWidget(self.said)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(self.tree)
        lay.addLayout(right, 1)

    def show_project(self, project: Path) -> None:
        self.project = project
        at = self.picked_now()
        self.tree.blockSignals(True)
        self.tree.clear()
        cast = read_yaml(project / 'project.yaml').get('cast') or {}
        folders = {p.parent.name: p.parent for root in (config.shared_voices(), project / 'voices') for p in root.glob('*/voice.yaml')}
        for who in dict.fromkeys([*map(str, cast), *folders]):
            v = voices.Voice(folders.get(who, project / 'voices' / who))
            shared = v.folder.parent != project / 'voices' and v.path.is_file()
            top = QTreeWidgetItem([who, 'shared' if shared else '' if v.path.is_file() else 'no voice'])
            top.setData(0, Qt.UserRole, (v.folder, ''))
            self.tree.addTopLevelItem(top)
            for mood in v.moods:
                child = QTreeWidgetItem([mood, 'ready' if v.ready(mood) else 'no clip'])
                child.setData(0, Qt.UserRole, (v.folder, mood))
                top.addChild(child)
                if (v.folder, mood) == at:
                    self.tree.setCurrentItem(child)
            if (v.folder, '') == at:
                self.tree.setCurrentItem(top)
        self.tree.expandAll()
        self.tree.resizeColumnToContents(0)
        self.tree.blockSignals(False)
        if self.tree.currentItem() is None and self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.picked()
        ready = voices.voice_python().is_file()
        self.make_btn.setEnabled(ready)
        self.said.setText('' if ready else 'The speech model is not set up: Help > Voices says how. Without it, films have captions timed to be read.')

    def picked_now(self) -> tuple:
        item = self.tree.currentItem()
        return item.data(0, Qt.UserRole) if item else (None, '')

    def picked(self) -> None:
        folder, mood = self.picked_now()
        if folder is None:
            return
        v = voices.Voice(folder)
        if not self.about.document().isModified() or getattr(self, 'shown', None) != folder:
            from ..cli import VOICE

            self.about.setPlainText(v.path.read_text(encoding='utf-8') if v.path.is_file() else VOICE)
            self.about.document().setModified(not v.path.is_file())
            self.shown = folder
        self.tries.setRowCount(0)
        found = sorted(voices.auditions(v, mood).glob('[0-9]*.wav'), key=lambda p: int(p.stem)) if mood else []
        for p in found:
            r = self.tries.rowCount()
            self.tries.insertRow(r)
            self.tries.setItem(r, 0, QTableWidgetItem(p.stem))
            self.tries.setItem(r, 1, QTableWidgetItem(f'{p.stat().st_size / 2 / 24000:.1f} s'))
        self.keep_btn.setEnabled(bool(found))

    def save(self) -> None:
        folder, _ = self.picked_now()
        if folder is None:
            return
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'voice.yaml').write_text(self.about.toPlainText(), encoding='utf-8')
        self.about.document().setModified(False)
        try:
            voices.Voice(folder)
        except ERRORS as exc:
            warn(self, 'It cannot be read', str(exc))
            return
        self.show_project(self.project)

    def where(self) -> list[str]:
        folder, _ = self.picked_now()
        return ['--shared'] if folder.parent == config.shared_voices() else ['--project', self.project.name]

    def make(self) -> None:
        folder, mood = self.picked_now()
        if not mood:
            warn(self, 'Which mood?', 'Pick one of the moods under their name.')
            return
        if self.about.document().isModified():
            self.save()
        args = ['voice', 'audition', folder.name, mood, '--count', str(self.count.value()), *(['--act'] if self.act.isChecked() else []), *self.where()]
        self.window_.command(f'candidates for {folder.name}, {mood}', args, lambda: self.show_project(self.project))

    def play(self) -> None:
        folder, mood = self.picked_now()
        v = voices.Voice(folder)
        row = self.tries.currentRow()
        path = voices.auditions(v, mood) / f'{self.tries.item(row, 0).text()}.wav' if row >= 0 else v.clip(mood)
        if mood and path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def keep(self) -> None:
        folder, mood = self.picked_now()
        row = self.tries.currentRow()
        if row < 0:
            warn(self, 'Which one?', 'Pick a candidate from the list.')
            return
        v = voices.Voice(folder)
        if v.clip(mood).is_file() and not confirm(self, 'Replace it?', f'{folder.name} already has a clip for {mood}. Every {mood} line will be made again with the new one.', 'Replace'):
            return
        try:
            voices.keep(v, mood, self.tries.item(row, 0).text())
        except ERRORS as exc:
            warn(self, 'Not kept', str(exc))
        self.about.document().setModified(False)
        self.shown = None
        self.show_project(self.project)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NAME)
        self.resize(1360, 880)
        self.setMinimumSize(1060, 680)
        self.jobs = Jobs(self)
        self.jobs.line.connect(self.say)
        self.jobs.changed.connect(self.working)
        self.project: Optional[Path] = None
        self.scene: Optional[Path] = None
        self.ep: Optional[Scene] = None
        self.help_window = None
        self.watcher = QFileSystemWatcher(self)
        self.settling = QTimer(self)
        self.settling.setSingleShot(True)
        self.settling.setInterval(200)
        self.settling.timeout.connect(self.changed_outside)
        for signal in (self.watcher.fileChanged, self.watcher.directoryChanged):
            signal.connect(lambda _: self.settling.start())

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(16)
        self.tree.currentItemChanged.connect(lambda item, was: self.picked(item, was))
        side = QWidget()
        side.setObjectName('side')
        side.setFixedWidth(240)
        sl = QVBoxLayout(side)
        sl.addWidget(self.tree, 1)
        sl.addWidget(button('New scene…', 'plus', on_click=self.new_scene))

        self.title = label('', 'title')
        self.sub = label('', 'hint')
        self.target = QComboBox()
        self.target.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.target.setToolTip('Which film to look at and render')
        self.target.currentIndexChanged.connect(lambda _: self.reread())
        self.bar = QWidget()
        self.bar.setLayout(
            hbox(
                self.target,
                button('Check', 'check-circle', on_click=self.check),
                button('Speak the lines', 'chat', on_click=self.speak),
                button('Draft', 'play', tip='Half size, quickly, and played when it is done', on_click=self.draft),
                button('Render', 'video', 'primary', on_click=self.render),
            )
        )
        head = QHBoxLayout()
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.title)
        names.addWidget(self.sub)
        head.addLayout(names, 1)
        head.addWidget(self.bar, 0, Qt.AlignTop)

        self.preview, self.framing, self.films = Preview(self), Framing(self), Films(self)
        self.framing.saved.connect(lambda: self.reread(force=True))
        self.script = Script(self, lambda p: load(p))
        self.board = Picture()
        board = QWidget()
        bl = QVBoxLayout(board)
        bl.setContentsMargins(0, 8, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(self.board)
        bl.addWidget(area, 1)
        bl.addLayout(hbox(label('Every cut, at its middle.', 'hint'), None, button('Open it', 'image', on_click=lambda: self.open_file(self.ep.build / 'storyboard.jpg')), button('Draw it again', 'refresh', on_click=self.draw_board)))
        self.scene_tabs = QTabWidget()
        for w, name in ((self.preview, 'Preview'), (self.script, 'Script'), (self.framing, 'Framing'), (board, 'Storyboard'), (self.films, 'Films')):
            self.scene_tabs.addTab(w, name)
        self.scene_tabs.currentChanged.connect(lambda n: self.draw_board(False) if n == 3 else None)
        self.project_script = Script(self, self.read_project)
        self.cards, self.voices = Cards(self), Voices(self)
        self.project_tabs = QTabWidget()
        for w, name in ((self.project_script, 'Project file'), (self.cards, 'Cards'), (self.voices, 'Voices')):
            self.project_tabs.addTab(w, name)

        self.body = QStackedWidget()
        self.body.addWidget(self.scene_tabs)
        self.body.addWidget(self.project_tabs)
        self.log = mono(QPlainTextEdit())
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(4000)
        self.log.hide()
        self.doing = label('', 'hint')
        self.stop = button('Stop', 'stop', on_click=self.jobs.stop)
        self.stop.hide()
        self.show_log = button('Output', 'list', tip='What each job printed', on_click=lambda: self.log.setVisible(not self.log.isVisible()))
        split = QSplitter(Qt.Vertical)
        split.addWidget(self.body)
        split.addWidget(self.log)
        split.setSizes([700, 160])
        split.setCollapsible(0, False)
        work = QWidget()
        wl = QVBoxLayout(work)
        wl.setContentsMargins(22, 16, 22, 12)
        wl.addLayout(head)
        wl.addWidget(split, 1)
        wl.addLayout(hbox(self.show_log, self.doing, None, self.stop))
        self.work = work

        self.pages = QStackedWidget()
        self.pages.addWidget(self.welcome())
        self.pages.addWidget(work)
        page = QWidget()
        page.setObjectName('page')
        pl = QHBoxLayout(page)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.setSpacing(0)
        pl.addWidget(side)
        pl.addWidget(self.pages, 1)
        self.setCentralWidget(page)
        self.build_menus()
        self.fill_tree()

    def welcome(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(60, 60, 60, 40)
        lay.addWidget(label(NAME, 'title'))
        self.hello = label('', 'hint', True)
        lay.addWidget(self.hello)
        lay.addSpacing(16)
        lay.addLayout(hbox(button('New scene…', 'plus', 'primary', on_click=self.new_scene), button('Choose the folder…', 'folder-open', on_click=self.choose_root), button('Read the walkthrough', 'help-circle', on_click=lambda: self.help('workflow')), None))
        lay.addStretch(1)
        return page

    # ── menus ────────────────────────────────────────────────────────────────────────────

    def build_menus(self) -> None:
        def menu(title: str, entries) -> None:
            m = QMenu(title, self)
            self.menuBar().addMenu(m)
            for e in entries:
                if e is None:
                    m.addSeparator()
                    continue
                a = QAction(e[0], self)
                if e[1]:
                    a.setShortcut(QKeySequence(e[1]))
                a.triggered.connect(lambda _=False, f=e[2], s=len(e) > 3: f() if not s or self.ep else None)
                m.addAction(a)

        menu('&File', (
            ('New scene…', 'Ctrl+N', self.new_scene), ('Folder for projects…', '', self.choose_root), None,
            ('Save', 'Ctrl+S', self.save), ('Show the folder', '', lambda: self.show_folder(self.scene or self.project)), None, ('Quit', 'Ctrl+Q', self.close)))
        menu('&Scene', (
            ('Check', 'Ctrl+K', self.check, 1), ('Speak the lines', 'Ctrl+L', self.speak, 1), ('Render a draft', 'Ctrl+D', self.draft, 1), ('Render', 'Ctrl+R', self.render, 1),
            ('Render every target', 'Ctrl+Shift+R', self.render_all, 1), None, ('Targets…', 'Ctrl+T', self.choose_targets, 1),
            ('Write the files for a website', '', lambda: self.command('write the files for a website', ['export', str(self.scene)], self.reread), 1), None,
            ('Make it the template for new scenes', '', lambda: self.command('template', ['template', 'save', str(self.scene), '--project', self.project.name]), 1),
            ('Empty its cache', '', lambda: self.command('empty the cache', ['clean', f'{self.project.name}/{self.scene.name}']), 1)))
        pages = book().pages()
        menu('&Help', (
            ('Contents', 'F1', self.help), ('Search…', 'Ctrl+Shift+H', lambda: self.help(search=True)), None, *((p.title, '', lambda n=p.name: self.help(n)) for p in pages[1:]), None,
            ('Check the installation', '', lambda: self.command('check the installation', ['doctor'])),
            (f'About {NAME}', '', lambda: QMessageBox.about(self, f'About {NAME}', f'{NAME} {__version__}\n\nFilms made from still pictures.\nIndevlin, LLC · indevlin.com'))))

    def help(self, page: str = '', search: bool = False) -> None:
        from .help import HelpWindow

        if self.help_window is None:
            self.help_window = HelpWindow([book()], self, f'{NAME} help')
        if page:
            self.help_window.open(page)
        self.help_window.show()
        self.help_window.raise_()
        if search:
            self.help_window.search.setFocus()

    # ── projects and scenes ──────────────────────────────────────────────────────────────

    def fill_tree(self) -> None:
        keep = self.scene or self.project
        self.tree.blockSignals(True)
        self.tree.clear()
        try:
            root = config.projects()
            self.hello.setText(f'Projects are in {root}.')
            found = sorted(p.parent for p in root.glob('*/project.yaml'))
        except ConfigError:
            self.hello.setText('Choose a folder to keep projects and voices in. An empty one will do.')
            found = []
        select = None
        for project in found:
            top = QTreeWidgetItem([project.name])
            top.setIcon(0, icon('folder'))
            top.setData(0, Qt.UserRole, (str(project), ''))
            self.tree.addTopLevelItem(top)
            select = top if project == keep else select
            for p in sorted(project.glob('scenes/*/scene.yaml')):
                item = QTreeWidgetItem([p.parent.name])
                item.setIcon(0, icon('video'))
                item.setData(0, Qt.UserRole, (str(project), str(p.parent)))
                top.addChild(item)
                select = item if p.parent == keep else select
            top.setExpanded(len(found) < 6 or project == self.project)
        self.tree.blockSignals(False)
        if select:
            self.tree.setCurrentItem(select)
        elif not found:
            self.pages.setCurrentIndex(0)

    def picked(self, item, was) -> None:
        if item is None:
            return
        if not self.settle():
            QTimer.singleShot(0, self, lambda: (self.tree.blockSignals(True), self.tree.setCurrentItem(was), self.tree.blockSignals(False)))
            return
        project, scene = item.data(0, Qt.UserRole)
        self.open(Path(project), Path(scene) if scene else None)

    def open(self, project: Path, scene: Optional[Path] = None) -> None:
        fresh = (project, scene) != (self.project, self.scene)
        self.project, self.scene = project, scene
        self.select(project, scene)
        self.pages.setCurrentIndex(1)
        self.bar.setVisible(scene is not None)
        self.body.setCurrentIndex(0 if scene else 1)
        if scene is None:
            self.ep = None
        if fresh:
            self.target.blockSignals(True)
            self.target.clear()
            self.target.blockSignals(False)
            if scene:
                self.script.path = None
        if self.watcher.files() or self.watcher.directories():
            self.watcher.removePaths([*self.watcher.files(), *self.watcher.directories()])
        self.watcher.addPaths([str(p) for p in (project / 'project.yaml', *((scene / 'scene.yaml', scene / 'shots', scene / 'render') if scene else ())) if p.exists()])
        self.reread()

    def select(self, project: Path, scene: Optional[Path]) -> None:
        '''Marks it in the tree.'''
        wanted = (str(project), str(scene or ''))
        tops = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        for item in [*tops, *(t.child(i) for t in tops for i in range(t.childCount()))]:
            if tuple(item.data(0, Qt.UserRole)) == wanted and item is not self.tree.currentItem():
                self.tree.blockSignals(True)
                self.tree.setCurrentItem(item)
                self.tree.blockSignals(False)

    def target_args(self) -> list[str]:
        return ['--target', self.target.currentData()] if self.target.currentData() else []

    def reread(self, *_, force: bool = False) -> None:
        '''Shows the files as they are now.'''
        if self.project is None:
            return
        if self.scene is None:
            self.title.setText(str(read_yaml_or(self.project / 'project.yaml').get('name') or self.project.name))
            self.sub.setText(str(self.project))
            self.project_script.open(self.project / 'project.yaml')
            for panel in (self.cards, self.voices):
                try:
                    panel.show_project(self.project)
                except ERRORS as exc:
                    self.project_script.say(str(exc), True)
            return
        self.script.open(self.scene / 'scene.yaml', force)
        try:
            ep = load(self.scene, self.target.currentData() or '')
            tl = timeline(ep, voices.lookup(ep))
        except ERRORS as exc:
            if self.target.count():
                self.target.blockSignals(True)
                self.target.clear()
                self.target.blockSignals(False)
                self.reread()
                return
            self.ep = None
            self.title.setText(self.scene.name)
            self.sub.setText('It cannot be read: the Script tab says why')
            self.script.say(str(exc), True)
            self.scene_tabs.setCurrentWidget(self.script)
            for n in (0, 2, 3, 4):
                self.scene_tabs.setTabEnabled(n, False)
            return
        self.ep = ep
        for n in range(5):
            self.scene_tabs.setTabEnabled(n, True)
        self.target.blockSignals(True)
        at = ep.target.name if ep.target else ''
        self.target.clear()
        for name, t in ep.targets.items():
            self.target.addItem(f'{name}   {t.aspect}', name)
        self.target.setCurrentIndex(self.target.findData(at))
        self.target.setVisible(len(ep.targets) > 1)
        self.target.blockSignals(False)
        self.title.setText(f'{ep.number}. {ep.title}')
        silent = sum(not s.voice for s in tl.spoken)
        over = f'   over {clock(ep.target.longest)}: {ep.target.why}' if ep.target and ep.target.longest and tl.end > ep.target.longest else ''
        self.sub.setText(f'{clock(tl.end)}   {len(tl.cuts)} cuts   {ep.size[0]} x {ep.size[1]}' + (f'   {silent} of {len(tl.spoken)} lines have no voice' if silent else '') + over)
        self.preview.show_scene(ep, tl)
        self.framing.show_scene(ep)
        self.films.show_scene(ep)
        if self.scene_tabs.currentIndex() == 3:
            self.draw_board(False)

    def changed_outside(self) -> None:
        if self.scene and self.script.path and self.script.path.is_file() and not self.script.dirty:
            self.reread()
        elif self.scene is None and not self.project_script.dirty:
            self.reread()
        if self.project:
            # an editor that writes a new file in place of the old one is no longer watched
            self.watcher.addPaths([str(p) for p in (self.project / 'project.yaml', *((self.scene / 'scene.yaml',) if self.scene else ())) if p.exists() and str(p) not in self.watcher.files()])

    @staticmethod
    def read_project(path: Path) -> None:
        data = read_yaml(path)
        targets.read(data.get('targets', data.get('target')))
        scenes = sorted(path.parent.glob('scenes/*/scene.yaml'))
        if scenes:
            load(scenes[0])

    def settle(self) -> bool:
        '''Saves or drops what is typed and not saved; False to stay.'''
        for script in (self.script, self.project_script):
            if script.path and script.dirty:
                box = QMessageBox(self)
                box.setWindowTitle('Unsaved changes')
                box.setText(f'Save {script.path.parent.name}/{script.path.name} first?')
                save = box.addButton('Save', QMessageBox.AcceptRole)
                drop = box.addButton("Don't save", QMessageBox.DestructiveRole)
                box.addButton('Cancel', QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() is save:
                    script.save()
                    if script.dirty:
                        return False
                elif box.clickedButton() is drop:
                    script.open(script.path, True)
                else:
                    return False
        return True

    def save(self) -> None:
        (self.script if self.scene else self.project_script).save()

    def show_in_script(self, cut) -> None:
        self.scene_tabs.setCurrentWidget(self.script)
        self.script.find(f'name: {cut.part.name}')

    def new_scene(self) -> None:
        try:
            root = config.projects()
        except ConfigError:
            if not self.choose_root():
                return
            root = config.projects()
        project, name, title = QComboBox(), QLineEdit(), QLineEdit()
        project.setEditable(True)
        project.addItems(sorted(p.parent.name for p in root.glob('*/project.yaml')))
        project.setCurrentText(self.project.name if self.project else project.currentText())
        fields = [('Project', project, 'Type a new name to start one'), ('Scene', name, 'Its folder: short, with no spaces, such as ds0001'), ('Title', title, '')]
        if not ask(self, 'New scene', fields, 'Make it') or not (self.settle()):
            return
        where, scene = project.currentText().strip(), name.text().strip()
        if not where or not scene or '/' in where + scene:
            warn(self, 'Not made', 'It needs a project and a scene, without slashes.')
            return
        self.scene, self.project = root / where / 'scenes' / scene, root / where
        self.command('new scene', ['new', f'{where}/{scene}', title.text().strip() or scene], self.fill_tree)

    def choose_root(self) -> bool:
        folder = QFileDialog.getExistingDirectory(self, 'A folder for projects and voices', str(Path.home()))
        if not folder:
            return False
        config.store('root', folder)
        self.scene = self.project = None
        self.fill_tree()
        return True

    def choose_targets(self) -> None:
        if self.ep is None or not self.settle():
            return
        boxes = {}
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        for name in dict.fromkeys([*self.ep.targets, *targets.BUILT_IN]):
            t = self.ep.targets.get(name) or targets.BUILT_IN[name]
            boxes[name] = QCheckBox(f'{name}   {t.size[0]} x {t.size[1]}   {t.about}')
            boxes[name].setChecked(name in self.ep.targets)
            lay.addWidget(boxes[name])
        first, where = QComboBox(), QComboBox()
        first.addItems(list(boxes))
        first.setCurrentText(next(iter(self.ep.targets), 'youtube'))
        where.addItem('Every scene of the project', self.ep.project_path)
        where.addItem('This scene alone', self.ep.path)
        where.setCurrentIndex(1 if 'targets' in read_yaml(self.ep.path) else 0)
        if not ask(self, 'Targets', [('A film for each of these', box, ''), ('The main one', first, 'Its files have the scene\'s plain name, and its poster is the scene\'s'), ('For', where, '')], 'Use these'):
            return
        chosen = [n for n, b in boxes.items() if b.isChecked() or n == first.currentText()]
        chosen.sort(key=lambda n: n != first.currentText())
        path = where.currentData()
        try:
            path.write_text(edit.put_targets(path.read_text(encoding='utf-8'), chosen), encoding='utf-8')
        except ERRORS as exc:
            warn(self, 'Not written', str(exc))
            return
        self.target.clear()
        self.reread(force=True)

    # ── work ─────────────────────────────────────────────────────────────────────────────

    def command(self, title: str, args: list[str], done=None) -> None:
        if args[0] in ('render', 'speak', 'check', 'export') and not self.settle():
            return

        def finished(ok: bool) -> None:
            if not ok and not args[0] == 'check':
                self.log.show()
            if done:
                done()

        self.jobs.run(title, args, finished)

    def say(self, text: str) -> None:
        self.log.appendPlainText(text)

    def working(self) -> None:
        self.stop.setVisible(self.jobs.busy)
        more = f', and {len(self.jobs.waiting)} more' if self.jobs.waiting else ''
        self.doing.setText(f'{self.jobs.title}… {self.jobs.progress}{more}' if self.jobs.busy else '')

    def check(self) -> None:
        if self.ep is None or not self.settle():
            return
        ep = self.ep

        def done(found) -> None:
            self.say('── check')
            for p in ([str(found)] if isinstance(found, BaseException) else found) or ['nothing wrong']:
                self.say(p)
            self.log.show()

        threads.start(self, lambda _job: checks.problems(ep, timeline(ep, voices.lookup(ep))), on_done=done)

    def speak(self) -> None:
        if not voices.voice_python().is_file():
            warn(self, 'No speech model', 'It is not set up. Help > Voices says how. Without it, films have captions timed to be read.')
            return
        self.command('speak the lines', ['speak', str(self.scene)], self.reread)

    def draft(self) -> None:
        self.command('draft', ['render', str(self.scene), '--draft', '--open', *self.target_args()])

    def render(self) -> None:
        self.command('render', ['render', str(self.scene), *self.target_args()], self.reread)

    def render_all(self) -> None:
        self.command('render every target', ['render', str(self.scene), '--all'], self.reread)

    def draw_board(self, again: bool = True) -> None:
        if self.ep is None:
            return
        ep = self.ep
        out = ep.build / 'storyboard.jpg'

        def work(_job):
            tl = timeline(ep, voices.lookup(ep))
            return render.storyboard(ep, tl, out, 6 if ep.shape == 'tall' else 4)

        def done(result) -> None:
            if isinstance(result, BaseException):
                self.board.setText(str(result))
                return
            pm = QPixmap(str(result))
            self.board.setMinimumHeight(int(self.board.width() * pm.height() / max(1, pm.width())))
            self.board.put(pm)

        if not again:
            self.board.put(QPixmap())
            self.board.setText('Drawing…')
        threads.start(self, work, on_done=done)

    @staticmethod
    def open_file(path: Path) -> None:
        if path.is_file():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    @staticmethod
    def show_folder(folder: Optional[Path]) -> None:
        if folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def closeEvent(self, e) -> None:  # noqa: N802
        if not self.settle() or (self.jobs.busy and not confirm(self, 'Still working', f'Stop “{self.jobs.title}” and quit?', 'Stop and quit')):
            e.ignore()
            return
        self.jobs.stop()
        e.accept()


def read_yaml_or(path: Path) -> dict:
    try:
        return read_yaml(path)
    except SceneError:
        return {}


def run(scene: str = '') -> int:
    app = start(sys.argv[:1], NAME)
    w = MainWindow()
    if scene:
        from ..cli import located

        path = located(scene).resolve()
        w.open(path.parent.parent, path)
        w.fill_tree()
    w.show()
    return app.exec()
