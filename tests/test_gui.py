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
