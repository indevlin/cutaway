'''Cutaway's window: projects, scenes and their files on the left, the open one on the right.'''

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEvent, QFileSystemWatcher, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QScrollArea,
    QSlider, QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .. import NAME, __version__, cardshop, casting, checks, config, edit, files, layout, publish, render, targets, voices
from ..config import ConfigError
from ..director import clock, plain, timeline
from ..helpdocs import book
from ..model import Scene, SceneError, frozen_note, load, read_yaml
from . import player, threads
from .filepage import GLYPHS, FilePage, kind
from ..forms import Known
from .form import FormScript
from .framing import Framing
from .jobs import Jobs
from .style import start
from .tree import Row, Tree
from .widgets import ERRORS, Picture, Script, ask, button, card, confirm, discard, hbox, label, mono, warn

def pixmap(im) -> QPixmap:
    '''An OpenCV picture.'''
    h, w = im.shape[:2]
    return QPixmap.fromImage(QImage(im[:, :, :3].tobytes(), w, h, w * 3, QImage.Format_BGR888))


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
        self.tries = QTableWidget(0, 4)
        self.tries.setHorizontalHeaderLabels(['Number', 'Length', 'From', 'Most like'])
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
        self.batch = QSpinBox()
        self.batch.setRange(1, 999)
        self.batch.setPrefix('set ')
        self.batch.setToolTip('Another set is other voices. A set made again is the same ones.')
        self.source = QComboBox()
        self.source.setToolTip('Who or what makes the candidates: Help > Voices')
        self.source.currentIndexChanged.connect(lambda *_: self.sourced())
        self.pitch, self.accent, self.sex = QComboBox(), QComboBox(), QComboBox()
        for box, every, names in ((self.pitch, 'Any pitch', casting.PITCHES), (self.accent, 'Any accent', casting.accents()), (self.sex, 'Anyone', ('woman', 'man'))):
            box.addItem(every, '')
            for name in names:
                box.addItem(name.capitalize(), name)
        self.add = QCheckBox('Add to the list')
        right = QVBoxLayout()
        right.addWidget(label('Who they are and what each clip says', 'section'))
        right.addWidget(self.about, 1)
        right.addLayout(hbox(label('voice.yaml', 'hint'), None, self.save_btn))
        right.addWidget(label('Candidates', 'section'))
        right.addWidget(self.tries, 1)
        right.addLayout(hbox(self.source, self.sex, self.accent, self.pitch, None))
        right.addLayout(hbox(self.count, self.batch, self.add, self.act, None))
        self.make_btn = button('Make candidates', 'users', 'primary', on_click=self.make)
        self.keep_btn = button('Keep this one', 'check', on_click=self.keep)
        right.addLayout(hbox(self.make_btn, None, button('Play', 'play', on_click=self.play), self.keep_btn))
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
        cast = [*map(str, read_yaml(project / 'project.yaml').get('cast') or {}), *(p.parent.name for p in sorted(layout.place(project, 'characters').glob('*/character.yaml')))]
        own = layout.place(project, 'voices')
        folders = {p.parent.name: p.parent for root in (config.shared_voices(), own) if root for p in root.glob('*/voice.yaml')}
        for who in dict.fromkeys([*cast, *folders]):
            v = voices.Voice(folders.get(who, own / who))
            shared = v.folder.parent != own and v.path.is_file()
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
        self.sources()
        self.picked()
        ready = voices.voice_python().is_file()
        self.make_btn.setEnabled(ready)
        self.said.setText('' if ready else 'The speech model is not set up: Help > Voices says how. Without it, films have captions timed to be read.')

    def sources(self) -> None:
        at = self.source.currentData()
        self.source.blockSignals(True)
        self.source.clear()
        for name, what in (*casting.DESIGNERS.items(), *((n, f'Recorded: {x[1]}') for n, x in casting.LIBRARIES.items())):
            there = casting.installed(name)
            self.source.addItem(what + ('' if there else ' (not set up)'), name)
            self.source.model().item(self.source.count() - 1).setEnabled(there)
        self.source.setCurrentIndex(max(0, self.source.findData(at)))
        self.source.blockSignals(False)
        self.sourced()

    def sourced(self) -> None:
        name = self.source.currentData()
        self.pitch.setVisible(name in casting.LIBRARIES)
        self.accent.setVisible(name == 'accents')
        self.sex.setVisible(name == 'accents')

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
            if getattr(self, 'shown', None) != folder:
                at = self.source.findData(str(v.data.get('from') or 'qwen').partition(':')[0])
                self.source.setCurrentIndex(at if at >= 0 and self.source.model().item(at).isEnabled() else 0)
            self.shown = folder
        self.tries.setRowCount(0)
        home = mood == voices.HOME_MOOD
        for w in (self.source, self.add):
            w.setEnabled(home or not mood)
        found = voices.candidates(v, mood) if mood else {}
        for number, known in found.items():
            p = voices.auditions(v, mood) / f'{number}.wav'
            r = self.tries.rowCount()
            self.tries.insertRow(r)
            who, how = voices.nearest(known)
            seconds = known.get('seconds') or p.stat().st_size / 2 / 24000
            like = f'{who}, {how:.2f}' + (' (close)' if how >= voices.MATCH else '') if who else f'{known["match"]:.2f} to {voices.HOME_MOOD}' if not home and 'match' in known else ''
            for n, text in enumerate((number, f'{seconds:.1f} s', known.get('made', '') + (f'   {known["about"]}' if known.get('about') else ''), like)):
                self.tries.setItem(r, n, QTableWidgetItem(text))
        self.tries.resizeColumnsToContents()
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
        args = ['voice', 'audition', folder.name, mood, '--count', str(self.count.value()), '--seed', str(self.batch.value() if self.source.currentData() in casting.LIBRARIES else 1 + (self.batch.value() - 1) * 100), *self.where()]
        if mood == voices.HOME_MOOD:
            args += ['--from', self.source.currentData(), *(['--add'] if self.add.isChecked() else [])]
            for flag, box in (('--pitch', self.pitch), ('--accent', self.accent), ('--sex', self.sex)):
                if not box.isHidden() and box.currentData():
                    args += [flag, box.currentData()]
        elif self.act.isChecked():
            args.append('--act')
        self.window_.command(f'candidates for {folder.name}, {mood}', args, lambda: self.show_project(self.project))

    def play(self) -> None:
        folder, mood = self.picked_now()
        v = voices.Voice(folder)
        row = self.tries.currentRow()
        path = voices.auditions(v, mood) / f'{self.tries.item(row, 0).text()}.wav' if row >= 0 else v.clip(mood)
        if mood and path.is_file():
            player.play(self, path)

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
        owed = casting.credit(voices.made_by(voices.Voice(folder)))
        self.said.setText(f'{folder.name} needs a credit where the film is shown: {owed}' if owed and mood == voices.HOME_MOOD else '')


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
        self.file: Optional[Path] = None  # when a file or folder is shown, and not the scene itself
        self.ep: Optional[Scene] = None
        self.shown: tuple = ()
        self.help_window = None
        self.read_as: tuple = ()  # the files as they were when last shown
        self.watcher = QFileSystemWatcher(self)
        self.settling = QTimer(self)
        self.settling.setSingleShot(True)
        self.settling.setInterval(200)
        self.settling.timeout.connect(self.changed_outside)
        for signal in (self.watcher.fileChanged, self.watcher.directoryChanged):
            signal.connect(lambda _: self.settling.start())

        self.tree = Tree(pick_all=True, takes_files=True)
        self.tree.picked.connect(self.picked)
        self.tree.dropped.connect(self.drop)
        self.tree.brought.connect(lambda given, where: self.bring([Path(g) for g in given], Path(where)))
        self.tree.rename.connect(self.rename)
        self.tree.remove.connect(self.delete)
        self.tree.can_drop = self.can_drop
        self.tree.menu_for = self.menu_for
        side = QWidget()
        side.setObjectName('side')
        side.setMinimumWidth(200)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(6, 10, 6, 10)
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
        self.script = FormScript(self, lambda p: load(p), lambda: Known(self.project, self.scene))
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
        self.project_script = FormScript(self, self.read_project, lambda: Known(self.project))
        self.cards, self.voices = Cards(self), Voices(self)
        self.project_tabs = QTabWidget()
        for w, name in ((self.project_script, 'Project file'), (self.cards, 'Cards'), (self.voices, 'Voices')):
            self.project_tabs.addTab(w, name)

        self.body = QStackedWidget()
        self.body.addWidget(self.scene_tabs)
        self.body.addWidget(self.project_tabs)
        self.file_page = FilePage(self)
        self.body.addWidget(self.file_page)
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
        panes = QSplitter()
        panes.setObjectName('panes')
        panes.setHandleWidth(1)
        panes.setChildrenCollapsible(False)
        panes.addWidget(side)
        panes.addWidget(self.pages)
        panes.setStretchFactor(1, 1)
        panes.setSizes([270, 1090])
        pl.addWidget(panes)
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
            ('Save', 'Ctrl+S', self.save), ('Add files…', 'Ctrl+I', lambda: self.project and self.add_files(self.file if self.file and self.file.is_dir() else self.scene or self.project)),
            ('Show the folder', '', lambda: self.show_folder(self.scene or self.project)), None, ('Quit', 'Ctrl+Q', self.close)))
        menu('&Scene', (
            ('Check', 'Ctrl+K', self.check, 1), ('Speak the lines', 'Ctrl+L', self.speak, 1), ('Render a draft', 'Ctrl+D', self.draft, 1), ('Render', 'Ctrl+R', self.render, 1),
            ('Render every target', 'Ctrl+Shift+R', self.render_all, 1), None, ('Targets…', 'Ctrl+T', self.choose_targets, 1),
            ('Write the files for a website', '', lambda: self.command('write the files for a website', ['export', str(self.scene)], self.reread), 1),
            ('Export to Pressroom site…', '', self.to_pressroom), None,
            ('Comic pages from its views', '', lambda: self.command('make comic pages', ['comic', 'new', str(self.scene)], self.after_comic), 1),
            ('Comic page from pictures…', '', self.comic_from_pictures, 1),
            ('Draw the comic pages', '', lambda: self.command('draw the comic pages', ['comic', 'draw', str(self.scene)], self.reread), 1), None,
            ('Make it the template for new scenes', '', lambda: self.command('template', ['template', 'save', str(self.scene), '--project', self.project.name]), 1),
            ('Empty its cache', '', lambda: self.command('empty the cache', ['clean', f'{self.project.name}/{self.scene.name}']), 1)))
        self.theme_menu()
        pages = book().pages()
        menu('&Help', (
            ('Contents', 'F1', self.help), ('Search…', 'Ctrl+Shift+H', lambda: self.help(search=True)), None, *((p.title, '', lambda n=p.name: self.help(n)) for p in pages[1:]), None,
            ('Check the installation', '', lambda: self.command('check the installation', ['doctor'])),
            (f'About {NAME}', '', self.about)))

    def comic_from_pictures(self) -> None:
        from ..model import IMAGES

        kinds = ' '.join(f'*{e}' for e in IMAGES)
        names, _ = QFileDialog.getOpenFileNames(self, 'Pictures for the page, in order', str(Path.home()), f'Pictures ({kinds})')
        if names:
            self.command('make a comic page', ['comic', 'new', str(self.scene), *names], self.after_comic)

    def after_comic(self) -> None:
        from .. import comic

        made = comic.pages(self.scene) if self.scene else []
        self.fill_tree()
        if made:
            self.open(self.project, self.scene, made[-1])

    def to_pressroom(self) -> None:
        from . import pressroom

        if self.project is None:
            warn(self, 'Which project?', 'Open a project or one of its scenes first.')
            return
        args = pressroom.ask(self, self.project, self.scene)
        if args:
            self.command('export to Pressroom', args, self.reread)

    def theme_menu(self) -> None:
        from PySide6.QtGui import QActionGroup

        from . import style

        m = self.menuBar().addMenu('&View')
        m.addAction('Audio player…', lambda: player.choose(self))
        sub = m.addMenu('Colours')
        group = QActionGroup(self)
        now = style.chosen()
        for value, title in (('system', 'Same as the desktop'), ('light', 'Light'), ('dark', 'Dark')):
            a = QAction(title, self, checkable=True)
            a.setChecked(value == now)
            a.triggered.connect(lambda _=False, v=value: self.set_theme(v))
            group.addAction(a)
            sub.addAction(a)

    def set_theme(self, choice: str) -> None:
        from . import style

        style.remember(choice)
        if style.resolve(choice) != style.SCHEME:
            QMessageBox.information(self, NAME, f'{NAME} uses these colours from the next time it opens.')

    def about(self) -> None:
        from ..legal import DISCLAIMER

        QMessageBox.about(self, f'About {NAME}', f'<b>{NAME} {__version__}</b><p>Films made from still pictures.<br>Indevlin, LLC · '
                          f'<a href="https://www.indevlin.com">indevlin.com</a></p><p>MIT License.</p><p style="font-size:small">{DISCLAIMER}</p>')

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

    def rows(self) -> list[Row]:
        root = config.projects()
        found = sorted((p.parent for p in root.glob('*/project.yaml')), key=lambda p: files.natural(p.name))
        out: list[Row] = []

        def row(p: Path, above: Path, **more) -> None:
            folder = p.is_dir()
            inside = files.listed(p) if folder else []
            out.append(Row(
                str(p), p.name, note=str(len(inside) or ''), glyph=GLYPHS[kind(p)], parent=str(above), folder=folder, dim=folder and not inside, moves=not files.fixed(p), **more))
            if folder:
                for q in files.listed(p):
                    row(q, p)

        for project in found:
            out.append(Row(str(project), project.name, glyph='folder', folder=True, strong=True, open=len(found) < 6 or project == self.project, tip=str(project)))
            scenes = sorted((p.parent for p in project.glob('scenes/*/scene.yaml')), key=lambda p: files.natural(p.name))
            out.append(Row(str(project / 'scenes'), 'Scenes', note=str(len(scenes) or ''), parent=str(project), folder=True, open=True, section=True, tip=layout.ABOUT['scenes']))
            for scene in scenes:
                title = files.title_of(scene)
                out.append(Row(str(scene), scene.name, note=title if title != scene.name else '', glyph='video', parent=str(project / 'scenes'), tip=title))
                for p in files.listed(scene):
                    row(p, scene)
            rest = [p for p in files.listed(project) if p.name != 'scenes']
            for name in layout.SECTIONS:
                top = project / name
                # folders an older project has beside project.yaml are under the heading they belong to
                inside = [*files.listed(top), *(old for old, new in layout.unsorted(project) if new.parent == top)]
                if not inside and not top.is_dir():
                    continue
                out.append(Row(str(top), name.capitalize(), parent=str(project), folder=True, open=True, section=True, tip=layout.ABOUT[name]))
                for p in inside:
                    row(p, top, tip=layout.ABOUT.get(p.name, '') if p == layout.place(project, p.name) else '') if p.name in layout.HOME else row(p, top)
                rest = [p for p in rest if p != top and p not in inside]
            for p in rest:
                row(p, project)
        return out

    def fill_tree(self) -> None:
        try:
            rows = self.rows()
            self.hello.setText(f'Projects are in {config.projects()}.')
        except ConfigError:
            self.hello.setText('Choose a folder to keep projects and voices in. An empty one will do.')
            rows = []
        self.shown = tuple((r.key, r.note) for r in rows)
        keep = next((str(p) for p in (self.file, self.scene, self.project) if p and p.exists()), '')
        self.tree.fill(rows, keep)
        if not rows:
            self.pages.setCurrentIndex(0)
        elif keep in self.tree.nodes:
            at = Path(keep)
            if at != (self.file or self.scene or self.project) or self.pages.currentIndex() == 0:
                self.go_to(at)

    def refill(self) -> None:
        '''Fills the tree again if a file came, went or changed its name.'''
        try:
            now = tuple((r.key, r.note) for r in self.rows())
        except ConfigError:
            now = ()
        if now != self.shown:
            self.fill_tree()

    def picked(self, key: str) -> None:
        if not self.settle():
            QTimer.singleShot(0, self, lambda: self.tree.mark(str(self.file or self.scene or self.project)))
            return
        self.go_to(Path(key))

    def go_to(self, path: Path) -> None:
        '''Opens a project, a scene, or one of their files.'''
        path = path.parent if path.name in files.OWN else path
        project, scene = files.project_of(path), files.scene_of(path)
        if project:
            self.open(project, scene, None if path in (project, scene) else path)

    def open(self, project: Path, scene: Optional[Path] = None, file: Optional[Path] = None) -> None:
        fresh = (project, scene) != (self.project, self.scene)
        self.project, self.scene, self.file = project, scene, file
        if str(file or scene or project) not in self.tree.nodes:
            self.fill_tree()
        self.tree.mark(str(file or scene or project))
        self.pages.setCurrentIndex(1)
        self.bar.setVisible(scene is not None and file is None)
        self.body.setCurrentIndex(2 if file else 0 if scene else 1)
        if scene is None:
            self.ep = None
        if fresh:
            self.target.blockSignals(True)
            self.target.clear()
            self.target.blockSignals(False)
            if scene:
                self.script.path = None
        self.watch()
        self.reread()

    def watch(self) -> None:
        was = [*self.watcher.files(), *self.watcher.directories()]
        if was:
            self.watcher.removePaths(was)
        there = [self.project.parent, self.project, self.project / 'project.yaml', self.project / 'scenes']
        there += [p for p in (*(self.project / s for s in layout.SECTIONS), *(layout.place(self.project, n) for n in layout.HOME)) if p.is_dir()]
        if self.scene:
            there += [self.scene, self.scene / 'scene.yaml', *(p for p in self.scene.iterdir() if p.is_dir())] if self.scene.is_dir() else []
        if self.file:
            there += [self.file, self.file.parent]
        self.watcher.addPaths([str(p) for p in dict.fromkeys(there) if p.exists()])

    # ── files ────────────────────────────────────────────────────────────────────────────

    def menu_for(self, key: str) -> list:
        if not key:
            return [('New scene…', 'plus', self.new_scene)]
        path = Path(key)
        project, scene = files.project_of(path), files.scene_of(path)
        folder = path if path.is_dir() else path.parent
        stuck = bool(files.fixed(path))
        out: list = []
        if path == project or layout.section(path) == 'scenes':
            out += [('New scene…', 'plus', self.new_scene), None]
        if path == project and layout.unsorted(project):
            out += [('Sort its folders into global and resources', 'folder', self.sort_folders), None]
        if path == scene:
            out += [('Draft', 'play', self.draft), ('Render', 'video', self.render), ('Copy as a new scene…', 'copy', lambda: self.copy(key)), None]
        out += [(f'Add files to {folder.name}…', 'image', lambda: self.add_files(folder)), ('New folder…', 'folder', lambda: self.new_folder(folder)), None, ('Rename…', 'edit', lambda: self.rename(key), stuck)]
        if path.is_file():
            out += [('Make a copy', 'copy', lambda: self.copy(key)), ('Open', 'link', lambda: self.open_file(path))]
        return out + [('Show the folder', 'folder-open', lambda: self.show_folder(folder)), None, ('Delete…', 'trash', lambda: self.delete(key), bool(layout.section(path)))]

    def can_drop(self, what: str, where: str) -> bool:
        if not what or not where:
            return False
        path, to = Path(what), self.lands(Path(what), Path(where))
        return not files.fixed(path) and path not in (files.project_of(path), files.scene_of(path)) and to != path.parent and path != to and path not in to.parents and files.project_of(to) == files.project_of(path) and not files.fixed(to / path.name)

    @staticmethod
    def lands(what: Path, where: Path) -> Path:
        return files.home_for(what, where if where.is_dir() else where.parent)

    def change(self, title: str, fn) -> Optional[Path]:
        '''Does something to a file, then shows where it is now.'''
        if not self.settle():
            return None
        if self.jobs.busy:
            warn(self, title, f'Wait for “{self.jobs.title}” to finish first.')
            return None
        for w in (self.script, self.project_script, self.file_page.text):
            w.path = None
        try:
            return fn()
        except ERRORS as exc:
            warn(self, title, str(exc))
            return None
        finally:
            self.refill()

    def drop(self, what: str, where: str) -> None:
        path = Path(what)
        if new := self.change('Not moved', lambda: files.move(path, self.lands(path, Path(where)))):
            self.go_to(new)
        else:
            self.go_to(path)

    def bring(self, given: list[Path], where: Path) -> None:
        folder = where if where.is_dir() else where.parent
        got = self.change('Not added', lambda: files.add(given, folder, self.say)) or []
        if got:
            self.go_to(got[0] if len(got) == 1 else got[0].parent)
        self.reread()

    def add_files(self, folder: Path) -> None:
        given, _ = QFileDialog.getOpenFileNames(self, f'Files to copy into {folder.name}', str(Path.home()))
        if given:
            self.bring([Path(g) for g in given], folder)

    def new_folder(self, above: Path) -> None:
        name = QLineEdit()
        if ask(self, 'New folder', [('Name', name, f'In {above.name}')], 'Make it'):
            def make() -> Path:
                path = above / files.good_name(name.text())
                path.mkdir()
                return path

            if new := self.change('Not made', make):
                self.go_to(new)

    def rename(self, key: str) -> None:
        path = Path(key)
        if why := files.fixed(path):
            warn(self, 'It keeps its name', why)
            return
        scene, project = path == files.scene_of(path), path == files.project_of(path)
        hint = 'Its films and everything made from it are renamed too. A website that already shows it knows it by its old name.' if scene else 'Commands and websites that use it know it by its old name.' if project else 'What uses it is changed to match.'
        name = QLineEdit(path.name)
        name.setSelection(0, len(path.stem) if path.is_file() else len(path.name))
        if ask(self, f'Rename {path.name}', [('Name', name, hint)], 'Rename') and name.text().strip() != path.name:
            self.go_to(self.change('Not renamed', lambda: files.rename(path, name.text())) or path)

    def copy(self, key: str) -> None:
        path = Path(key)
        if path != files.scene_of(path):
            if new := self.change('Not copied', lambda: files.copy(path)):
                self.go_to(new)
            return
        name, title = QLineEdit(files.free(path).name), QLineEdit(files.title_of(path))
        if ask(self, f'Copy {path.name}', [('Scene', name, 'Its pictures and speech are copied, and its films are not'), ('Title', title, '')], 'Copy'):
            def make() -> Path:
                number = 1 + max((int(read_yaml_or(p).get('number', 0)) for p in path.parent.glob('*/scene.yaml')), default=0)
                new = files.copy(path, name.text())
                text = cardshop.set_top((new / 'scene.yaml').read_text(encoding='utf-8'), 'number', str(number))
                (new / 'scene.yaml').write_text(cardshop.set_top(text, 'title', json.dumps(title.text().strip() or new.name, ensure_ascii=False)), encoding='utf-8')
                return new

            if new := self.change('Not copied', make):
                self.go_to(new)

    def sort_folders(self) -> None:
        project = self.project
        moved = layout.unsorted(project)
        where = '\n'.join(f'{old.name}   to   {new.relative_to(project)}' for old, new in moved)
        if confirm(self, 'Sort the folders', f'{where}\n\nScenes find everything as before, and none of the files change.', 'Sort them'):
            self.change('Not sorted', lambda: layout.sort(project) and project)
            self.file = None
            self.go_to(self.scene or project)

    def delete(self, key: str) -> None:
        path = Path(key)
        if layout.section(path):
            return
        used = files.uses(path) if path not in (files.scene_of(path), files.project_of(path)) else []
        what = f'Delete {path.name}' + (f' and the {files.below(path)} files in it' if path.is_dir() else '') + '?' + (f' {", ".join(used)} uses it.' if used else '')
        if not confirm(self, 'Delete', what, 'Delete'):
            return
        above = files.scene_of(path.parent) or files.project_of(path.parent)

        def gone() -> Optional[Path]:
            if not discard(path):
                if not confirm(self, 'Delete for good?', f'There is no wastebasket for {path.name}. Delete it for good?', 'Delete for good'):
                    return None
                shutil.rmtree(path) if path.is_dir() else path.unlink()
            if path == self.project:
                self.project = self.scene = self.file = None
            else:
                self.project, self.scene, self.file = files.project_of(above), files.scene_of(above), None if above in (files.project_of(above), files.scene_of(above)) else above
            return above

        if self.change('Not deleted', gone):
            self.go_to(above)

    def frame_picture(self, path: Path) -> None:
        '''Framing, with this picture.'''
        self.go_to(self.scene)
        self.scene_tabs.setCurrentWidget(self.framing)
        self.framing.choose(path)

    def target_args(self) -> list[str]:
        return ['--target', self.target.currentData()] if self.target.currentData() else []

    def reread(self, *_, force: bool = False) -> None:
        '''Shows the files as they are now.'''
        if self.project is None:
            return
        self.read_as = self.stamp()
        if self.file is not None:
            if self.file.exists():
                self.title.setText(self.file.name)
                self.sub.setText(f'{self.file.parent.relative_to(self.project.parent)}   {self.file_page.show_file(self.file)}')
            return
        if self.scene is None:
            self.title.setText(str(read_yaml_or(self.project / 'project.yaml').get('name') or self.project.name))
            self.sub.setText(str(self.project) + ('   Right-click it to sort its folders' if layout.unsorted(self.project) else ''))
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

    def stamp(self) -> tuple:
        '''Changes when a file that could be shown does, or when something else is shown.'''
        seen, voices_ = [], config.shared_voices()
        for top in (self.project, *((voices_, voices_.parent / 'styles') if voices_ else ())):
            for folder, _, names in os.walk(top):
                for name in names:
                    path = os.path.join(folder, name)
                    try:
                        s = os.stat(path)
                    except OSError:  # gone since it was listed
                        continue
                    seen.append((path, s.st_mtime_ns, s.st_size))
        return self.project, self.scene, self.file, tuple(sorted(seen))

    def changed_outside(self) -> None:
        if self.project is None:
            return
        self.refill()
        if self.project is None:
            return
        shown = self.file_page.text if self.file else self.script if self.scene else self.project_script
        if not shown.dirty and self.stamp() != self.read_as:
            self.reread()
        self.watch()  # an editor that writes a new file in place of the old one is no longer watched

    def changeEvent(self, e) -> None:  # noqa: N802
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, 'pages'):
            self.settling.start()

    @staticmethod
    def read_project(path: Path) -> None:
        data = read_yaml(path)
        targets.read(data.get('targets', data.get('target')))
        scenes = sorted(path.parent.glob('scenes/*/scene.yaml'))
        if scenes:
            load(scenes[0])

    def settle(self) -> bool:
        '''Saves or drops what is typed and not saved; False to stay.'''
        for script in (self.script, self.project_script, self.file_page.text, self.file_page.composer):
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
        (self.file_page.text if self.file else self.script if self.scene else self.project_script).save()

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
        made = root / where / 'scenes' / scene
        self.command('new scene', ['new', f'{where}/{scene}', title.text().strip() or scene], lambda: (self.fill_tree(), self.go_to(made) if made.is_dir() else None))

    def choose_root(self) -> bool:
        folder = QFileDialog.getExistingDirectory(self, 'A folder for projects and voices', str(Path.home()))
        if not folder:
            return False
        config.store('root', folder)
        self.scene = self.project = self.file = None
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
        if args[0] in ('render', 'speak', 'check', 'export', 'pressroom', 'comic') and not self.settle():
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

    def open_file(self, path: Path) -> None:
        if path.is_file():
            player.open_file(self, path)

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
    w.show()
    return app.exec()
