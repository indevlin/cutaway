'''The window, off screen.'''

import os

import pytest
import yaml

pytest.importorskip('PySide6')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from cutaway import config, publish  # noqa: E402
from cutaway.camera import matrix  # noqa: E402
from cutaway.gui import threads  # noqa: E402
from cutaway.gui.main import MainWindow  # noqa: E402
from cutaway.gui.style import start  # noqa: E402


@pytest.fixture
def opened(studio, tmp_path):
    ep = studio('  - {name: one, view: ada, for: 1, lines: [{ada: Hello}]}\n  - {name: two, card: title}\n',
                project='targets: {youtube: {size: [320, 180]}, shorts: {size: [180, 320]}}\n')
    config.store('root', str(tmp_path / 'work'))
    start(['test'], 'test')
    w = MainWindow()
    w.show()
    w.open(ep.project_dir, ep.path.parent)
    yield w, ep
    w.jobs.stop()
    threads.wait()
    for s in (w.script, w.project_script):
        s.text.document().setModified(False)


def finish(w, seconds=60):
    for _ in range(seconds * 50):
        QApplication.processEvents()
        QTest.qWait(20)
        if not w.jobs.busy:
            return
    raise AssertionError('still busy')


def test_every_tab_shows_something(opened):
    w, ep = opened
    assert threads.wait() and not w.preview.picture.whole.isNull()
    assert w.preview.cuts.rowCount() == 2 and w.target.count() == 2
    for n in range(w.scene_tabs.count()):
        w.scene_tabs.setCurrentIndex(n)
        assert threads.wait()
    assert not w.board.whole.isNull()
    w.target.setCurrentIndex(1)
    assert threads.wait() and w.preview.picture.whole.height() > w.preview.picture.whole.width()
    w.open(ep.project_dir)
    for n in range(w.project_tabs.count()):
        w.project_tabs.setCurrentIndex(n)
        assert threads.wait()
    assert w.cards.list.topLevelItemCount() == 2 and not w.cards.picture.whole.isNull()


def test_a_mistake_in_the_script_is_said_and_can_be_put_right(opened):
    w, ep = opened
    good = w.script.text.toPlainText()
    w.script.text.setPlainText(good.replace('view: ada', 'view: nobody'))
    w.script.text.document().setModified(True)
    w.save()
    assert 'nobody' in w.script.said.text() and w.ep is None and not w.scene_tabs.isTabEnabled(0)
    w.script.text.setPlainText(good)
    w.script.text.document().setModified(True)
    w.save()
    assert w.ep is not None and w.scene_tabs.isTabEnabled(0)


def test_framing_goes_in_the_scene(opened):
    w, ep = opened
    w.scene_tabs.setCurrentWidget(w.framing)
    QApplication.processEvents()
    f = w.framing
    f.list.setCurrentRow(1)
    r = f.stage.shown()
    QTest.mouseClick(f.stage, Qt.LeftButton, Qt.NoModifier, QPoint(round(r.x() + r.width() * 0.4), round(r.y() + r.height() * 0.6)))
    f.zoom.setValue(200)
    f.name.setText('bob close')
    f.who.setText('bob')
    f.save()
    v = yaml.safe_load(ep.path.read_text())['views']['bob-close']
    assert v['shot'] == 'bob_shot.png' and v['who'] == 'bob' and v['zoom'] == 2 and abs(v['focus'][0] - 40) < 1 and abs(v['focus'][1] - 60) < 1
    w.target.setCurrentIndex(1)
    f.views.setCurrentIndex(f.views.findData('ada'))
    f.zoom.setValue(300)
    f.save()
    v = yaml.safe_load(ep.path.read_text())['views']['ada']
    assert v['zoom'] == 1.5 and v['tall']['zoom'] == 3


def test_the_frame_is_where_the_camera_looks(opened):
    w, _ = opened
    w.scene_tabs.setCurrentWidget(w.framing)
    s = w.framing.stage
    s.at, s.zoom, s.roll = [80, 30], 1.4, 12
    scale, cx, cy = s.geometry_of()
    m = matrix((s.picture.height(), s.picture.width()), s.out, 80, 30, 1.4, 12)
    x, y = m[0][0] * cx + m[0][1] * cy + m[0][2], m[1][0] * cx + m[1][1] * cy + m[1][2]
    assert abs(x - s.out[0] / 2) < 0.01 and abs(y - s.out[1] / 2) < 0.01
    assert QPointF(cx, cy) != QPointF(0, 0)


def test_rendering_and_an_address(opened):
    w, ep = opened
    w.render()
    finish(w)
    assert (ep.finished / 'ep1.mp4').is_file(), w.log.toPlainText()
    assert w.films.table.item(0, 3).text() == 'ep1.mp4' and w.films.poster.pixmap()
    w.films.table.item(0, 4).setText('https://youtu.be/aaaaaaaaaaa')
    assert publish.links(ep) == {'youtube': 'https://youtu.be/aaaaaaaaaaa'}


def test_help_shows_every_page(opened):
    w, _ = opened
    w.help()
    for page in w.help_window.books[0].pages():
        assert w.help_window.open(page.name) and w.help_window.view.toPlainText().strip()


# ── the tree ─────────────────────────────────────────────────────────────────────────


def shown(tree, node=None):
    nodes = [tree.topLevelItem(n) for n in range(tree.topLevelItemCount())] if node is None else [node.child(n) for n in range(node.childCount())]
    return [(n.text(0), shown(tree, n)) if n.childCount() else n.text(0) for n in nodes]


@pytest.fixture
def answers(monkeypatch):
    '''Fills in the next form, and says yes to every question.'''
    from cutaway.gui import main

    given = []

    def ask(_parent, _title, fields, _yes='OK'):
        for (_, w, _), text in zip(fields, given.pop(0)):
            w.setText(text)
        return True

    said = []
    monkeypatch.setattr(main, 'ask', ask)
    monkeypatch.setattr(main, 'confirm', lambda *a: True)
    monkeypatch.setattr(main, 'warn', lambda *a: said.append(a[2]))
    return given, said


def test_the_tree_has_every_file(opened):
    w, ep = opened
    (ep.project_dir / 'art').mkdir()
    (ep.project_dir / 'art' / 'hull.svg').write_text('x')
    (ep.path.parent / 'notes.md').write_text('Some notes')
    w.refill()
    assert shown(w.tree) == [('show', [('Scenes', [('ep1', [('shots', ['ada_shot.png', 'bob_shot.png', 'wide_shot.png']), 'notes.md'])]), ('Resources', [('art', ['hull.svg'])])])]
    assert w.tree.row().key == str(ep.path.parent) and w.tree.row().note == 'Test'
    w.tree.select(str(ep.path.parent / 'shots' / 'ada_shot.png'))
    page = w.file_page
    assert w.body.currentWidget() is page and w.bar.isHidden() and not page.picture.whole.isNull() and '640 x 360' in w.sub.text() and page.said.text() == 'Used by ep1.'
    page.frame_btn.click()
    assert w.scene_tabs.currentWidget() is w.framing and w.framing.list.currentItem().text() == 'ada_shot' and w.file is None
    w.tree.select(str(ep.path.parent / 'shots'))
    assert threads.wait() and page.grid.count() == 3 and not page.rename_btn.isEnabled()
    w.tree.select(str(ep.path.parent / 'notes.md'))
    page.text.text.insertPlainText('More. ')
    w.save()
    assert (ep.path.parent / 'notes.md').read_text() == 'More. Some notes'


def test_files_are_moved_renamed_added_and_deleted(opened, answers, tmp_path, monkeypatch):
    w, ep = opened
    given, said = answers
    shots = ep.path.parent / 'shots'
    given.append(['ada close'])
    w.rename(str(shots / 'ada_shot.png'))
    assert w.file == shots / 'ada close.png' and 'shot: ada close' in ep.path.read_text()
    assert w.can_drop(str(w.file), str(ep.project_dir)) and not w.can_drop(str(w.file), str(ep.path.parent)) and not w.can_drop(str(shots), str(ep.project_dir))
    w.drop(str(w.file), str(ep.project_dir))
    assert w.file == ep.project_dir / 'global' / 'shots' / 'ada close.png' and w.scene is None
    w.go_to(ep.path.parent)
    assert w.ep is not None and w.ep.picture('ada close') == ep.project_dir / 'global' / 'shots' / 'ada close.png'
    (tmp_path / 'new.png').write_bytes((shots / 'bob_shot.png').read_bytes())
    w.bring([tmp_path / 'new.png'], ep.path.parent)
    assert w.file == shots / 'new.png'
    monkeypatch.setattr('cutaway.gui.main.discard', lambda p: False)
    w.delete(str(w.file))
    assert not (shots / 'new.png').exists() and w.file is None and w.scene == ep.path.parent
    given.append(['ep2', 'Second'])
    w.copy(str(ep.path.parent))
    assert w.scene.name == 'ep2' and w.title.text() == '4. Second'
    given.append(['ep3'])
    w.rename(str(w.scene))
    assert w.scene.name == 'ep3' and w.ep.title == 'Second' and str(w.scene) in w.tree.nodes
    given.append(['bad name'])
    w.rename(str(w.scene))
    assert 'no spaces' in said[-1] and w.scene.name == 'ep3'
    w.rename(str(w.scene / 'shots'))
    assert 'looks for' in said[-1]
    w.delete(str(w.scene))
    assert w.scene is None and w.project == ep.project_dir and not (ep.path.parent.parent / 'ep3').exists()
    given.append(['props'])
    w.new_folder(ep.project_dir)
    assert w.file == ep.project_dir / 'props' and w.file.is_dir()


def test_unsaved_text_is_asked_about_before_leaving(opened, monkeypatch):
    w, ep = opened
    w.script.text.insertPlainText('# x\n')
    monkeypatch.setattr(w, 'settle', lambda: False)
    w.tree.select(str(ep.path.parent / 'shots'))
    QApplication.processEvents()
    assert w.file is None and w.tree.row().key == str(ep.path.parent)


def test_the_tree_follows_the_folder(opened):
    w, ep = opened
    (ep.path.parent / 'shots' / 'later.png').write_bytes((ep.path.parent / 'shots' / 'bob_shot.png').read_bytes())
    for _ in range(50):
        QTest.qWait(40)
        if str(ep.path.parent / 'shots' / 'later.png') in w.tree.nodes:
            break
    assert str(ep.path.parent / 'shots' / 'later.png') in w.tree.nodes and w.framing.list.count() == 4


def test_coming_back_to_the_window_reads_nothing_again(opened, monkeypatch):
    w, ep = opened
    assert threads.wait()
    seen = []
    monkeypatch.setattr(w, 'reread', lambda *_, **__: seen.append(1))
    w.changed_outside()
    assert not seen
    ep.path.write_text(ep.path.read_text().replace('title: Test', 'title: Another'))
    w.changed_outside()
    assert seen


def test_pictures_are_read_once_and_off_the_window(opened, monkeypatch):
    import threading

    from cutaway.gui import framing

    w, ep = opened
    assert threads.wait()
    read, small = [], framing.small
    monkeypatch.setattr(framing, 'small', lambda p, *a: read.append((p.name, threading.current_thread() is threading.main_thread())) or small(p, *a))
    w.reread()
    assert threads.wait() and not read
    (ep.path.parent / 'shots' / 'later.png').write_bytes((ep.path.parent / 'shots' / 'ada_shot.png').read_bytes())
    w.reread()
    assert threads.wait() and read == [('later.png', False)]
    f = w.framing
    assert not f.list.item(0).icon().pixmap(150, 90).isNull() and f.stage.picture.isNull()
    w.scene_tabs.setCurrentWidget(f)
    assert not f.stage.picture.isNull()


def test_a_scene_made_in_the_window_is_ready(opened, monkeypatch):
    from cutaway.gui import main

    def fill(_parent, _title, fields, _yes):
        fields[1][1].setText('ep9')
        fields[2][1].setText('Made here')
        return True

    w, ep = opened
    monkeypatch.setattr(main, 'ask', fill)
    w.new_scene()
    finish(w)
    assert threads.wait() and w.scene == ep.project_dir / 'scenes' / 'ep9'
    assert w.title.text() == '4. Made here' and not w.preview.picture.whole.isNull() and w.isEnabled()


def test_casting_from_a_library(opened, speech_model, library, monkeypatch):
    from cutaway import voices
    from cutaway.gui import main

    w, ep = opened
    said = []
    monkeypatch.setattr(main, 'warn', lambda _parent, *words: said.append(words))
    folder = ep.project_dir / 'voices' / 'ada'
    folder.mkdir(parents=True)
    (folder / 'voice.yaml').write_text('description: Anyone.\nmoods: {calm: {text: "Evening, Commander. Mind the stool, it leans a bit."}}\n')
    v = w.voices
    v.show_project(ep.project_dir)
    v.tree.setCurrentItem(v.tree.topLevelItem(0).child(0))
    assert [v.source.itemData(n) for n in range(v.source.count())] == ['qwen', 'voxcpm', 'donated', 'accents'] and v.pitch.isHidden()
    v.source.setCurrentIndex(v.source.findData('accents'))
    assert not v.accent.isHidden() and not v.sex.isHidden()
    v.sex.setCurrentIndex(v.sex.findData('woman'))
    v.accent.setCurrentIndex(v.accent.findData('American'))
    v.make()
    finish(w)
    assert not said and v.tries.rowCount() == 1 and v.tries.item(0, 2).text().startswith('accents:p308') and v.source.currentData() == 'accents'
    v.tries.selectRow(0)
    v.keep()
    assert voices.Voice(folder).ready() and 'VCTK' in v.said.text()
