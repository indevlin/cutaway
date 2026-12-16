'''The full-screen interface, run without a terminal.'''

import asyncio

import pytest
import yaml

pytest.importorskip('textual')

from textual.widgets import DataTable, Input, RichLog, SelectionList  # noqa: E402

from cutaway import config, publish  # noqa: E402
from cutaway.tui import CutawayApp, HelpScreen  # noqa: E402


@pytest.fixture
def drive(studio, tmp_path):
    ep = studio('  - {name: one, view: ada, for: 1, lines: [{ada: Hello}]}\n', project="targets: {youtube: {size: [320, 180]}, shorts: {size: [180, 320]}}\n")
    config.store('root', str(tmp_path / 'work'))

    def go(steps):
        async def run():
            app = CutawayApp()
            async with app.run_test(size=(150, 46)) as pilot:
                await pilot.pause()
                await steps(app, pilot, ep)

        asyncio.run(run())

    return go


def test_a_scene_its_targets_and_an_address(drive):
    async def steps(app, pilot, ep):
        assert app.ep.title == 'Test' and app.query_one('#plan', DataTable).row_count == 1 and app.ep.target.name == 'youtube'
        await pilot.press('t')
        assert app.ep.size == (180, 320)
        await pilot.press('l')
        await pilot.pause()
        app.screen.query_one(Input).value = 'https://youtube.com/shorts/aaaaaaaaaaa'
        await pilot.press('enter')
        await pilot.pause()
        assert publish.links(ep) == {'shorts': 'https://youtube.com/shorts/aaaaaaaaaaa'}
        await pilot.press('T')
        await pilot.pause()
        app.screen.query_one(SelectionList).toggle('shorts')
        await pilot.press('enter')
        await pilot.pause()
        assert yaml.safe_load(ep.project_path.read_text())['targets'] == {'youtube': {'size': [320, 180]}}

    drive(steps)


def test_rendering_and_checking(drive):
    async def steps(app, pilot, ep):
        await pilot.press('r')
        for _ in range(300):
            await pilot.pause(0.1)
            if app.process is None:
                break
        assert (ep.finished / 'ep1.mp4').is_file(), [str(x) for x in app.query_one('#log', RichLog).lines]
        await pilot.press('c')
        await pilot.pause(1)
        assert 'no voice yet for Ada' in ' '.join(x.text for x in app.query_one('#log', RichLog).lines)

    drive(steps)


def test_help_is_searched(drive):
    async def steps(app, pilot, ep):
        await pilot.press('question_mark')
        await pilot.pause()
        assert isinstance(app.screen, HelpScreen) and len(app.screen.rows) > 8
        app.screen.query_one(Input).value = 'caption_bottom'
        await pilot.pause()
        assert 0 < len(app.screen.rows) < 8
        app.screen.query_one('#pages').focus()
        await pilot.press('escape')

    drive(steps)
