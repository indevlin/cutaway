'''Films for other shapes, and what is written for other programs.'''

import json
import sys

import cv2
import numpy as np
import pytest
import yaml

from cutaway import edit, publish, targets
from cutaway.checks import problems
from cutaway.cli import main
from cutaway.director import timeline
from cutaway.model import SceneError, load
from cutaway.render import still

PARTS = '  - {name: one, view: wide, for: 1, lines: [{ada: Hello there}]}\n  - {name: two, view: ada, for: 1, only: shorts}\n  - {name: three, card: title, except: [shorts]}\n'


def small(**more):
    return {'targets': {'youtube': {'size': [320, 180]}, 'shorts': {'size': [180, 320], **more}}}


def made(studio, extra='', project=None):
    return studio(PARTS, extra, yaml.safe_dump(small() if project is None else project, sort_keys=False))


def test_names_lists_and_mappings():
    assert list(targets.read('youtube')) == ['youtube'] and list(targets.read(['shorts', 'feed'])) == ['shorts', 'feed']
    found = targets.read({'shorts': {'captions': 'none', 'look': {'shake': 0}}, 'cinema': {'size': [2048, 858], 'fps': 24}})
    assert found['shorts'].size == (1080, 1920) and found['shorts'].look == {'caption_bottom': 24, 'caption_size': 74, 'shake': 0}
    assert found['cinema'].shape == 'wide' and found['cinema'].aspect == '2.39:1' and found['shorts'].aspect == '9:16'
    for bad in ('nothing', {'own': None}, {'own': {'size': [101, 50]}}, {'shorts': {'colour': 1}}, {'own': {'size': 'big'}}, 4):
        with pytest.raises(targets.TargetError):
            targets.read(bad)


def test_each_target_has_its_own_shape_parts_and_files(studio):
    ep = made(studio)
    tall = load(ep.path, 'shorts')
    assert (ep.size, ep.shape, ep.stem) == ((320, 180), 'wide', 'ep1') and (tall.size, tall.shape, tall.stem) == ((180, 320), 'tall', 'ep1-shorts')
    assert [p.name for p in ep.parts] == ['one', 'three'] and [p.name for p in tall.parts] == ['one', 'two']
    assert tall.build != ep.build and still(tall, timeline(tall), 0.5).shape[:2] == (320, 180)
    assert load(ep.path, 'square').size == (1080, 1080)
    with pytest.raises(SceneError, match='no target called'):
        load(ep.path, 'shrots')


def test_without_targets_nothing_changes(studio):
    ep = studio('  - {name: one, view: ada, for: 1}\n')
    assert ep.target is None and ep.size == (320, 180) and ep.stem == 'ep1'


def test_a_view_is_framed_again_for_a_tall_film(studio):
    extra = '  both: {shot: wide, who: [ada, bob], zoom: 1, tall: {focus: [20, 50], zoom: 1.4}}\n'
    ep = made(studio, extra)
    assert ep.views['both'].zoom == 1 and load(ep.path, 'shorts').views['both'].zoom == 1.4
    tall = load(ep.path, 'shorts')
    assert any('view wide has 2 people' in p for p in problems(tall, timeline(tall)))
    assert not any('people' in p for p in problems(ep, timeline(ep)))


def test_a_part_for_a_target_that_is_not_there(studio):
    with pytest.raises(SceneError, match='reel'):
        studio('  - {name: one, view: ada, for: 1, only: reel}\n')


def test_too_long(studio):
    ep = made(studio, project=small(longest=0.5))
    tall = load(ep.path, 'shorts')
    assert any('does not take it as a Short' in p for p in problems(tall, timeline(tall)))


def test_films_addresses_and_the_files_about_them(studio, monkeypatch, capsys):
    project = {**small(), 'channels': {'youtube': 'https://www.youtube.com/@show'}}
    ep = made(studio, project=project)
    (ep.project_dir / 'ada.png').write_bytes((ep.path.parent / 'shots/ada_shot.png').read_bytes())
    p = ep.project_path
    p.write_text(p.read_text().replace("ada: {name: Ada, color: '#f2a6ff'}", "ada: {name: Ada, role: pilot, about: Flies., portrait: ada.png}"))
    monkeypatch.chdir(ep.project_dir)
    assert main(['render', 'ep1', '--all', '--jobs', '1']) == 0, capsys.readouterr()
    assert {f.name for f in ep.finished.iterdir()} == {'ep1.mp4', 'ep1-shorts.mp4', 'captions', 'ep1.transcript.md', 'ep1-poster.jpg', 'ep1.cutaway.json'}
    assert (ep.finished / 'captions/ep1-shorts.vtt').read_text().startswith('WEBVTT\n\n00:00')
    data = json.loads(publish.manifest(ep).read_text())
    assert [(f['target'], f['aspect'], f['service'], f['vtt']) for f in data['films']] == [
        ('youtube', '16:9', 'youtube', 'captions/ep1.vtt'), ('shorts', '9:16', 'youtube', 'captions/ep1-shorts.vtt')]
    assert data['cast'] == [{'id': 'ada', 'name': 'Ada', 'lines': 1}, {'id': 'bob', 'name': 'Bob', 'lines': 0}]
    assert data['poster'] == {'file': 'ep1-poster.jpg', 'width': 320, 'height': 180} and data['transcript'] == {'file': 'ep1.transcript.md'}
    index = json.loads((ep.project_dir / 'cutaway.json').read_text())
    assert index['scenes'] == ['scenes/ep1/render/ep1.cutaway.json'] and index['cast'][0] == {'id': 'ada', 'name': 'Ada', 'role': 'pilot', 'about': 'Flies.', 'portrait': 'ada.png'}
    assert index['channels'] == [{'service': 'youtube', 'url': 'https://www.youtube.com/@show'}]

    assert main(['link', 'ep1', 'https://youtu.be/aaaaaaaaaaa']) == 0 and main(['link', 'ep1', 'https://www.youtube.com/shorts/bbbbbbbbbbb']) == 0
    links = json.loads(publish.manifest(ep).read_text())['links']
    assert [(x['target'], x['url'][-3:]) for x in links] == [('youtube', 'aaa'), ('shorts', 'bbb')]
    assert main(['link', 'ep1', '--forget', '--target', 'shorts']) == 0 and list(publish.links(ep)) == ['youtube']
    assert main(['link', 'ep1', 'not an address']) == 1
    (ep.finished / 'ep1-shorts.mp4').unlink()
    assert main(['export']) == 0 and [f['target'] for f in json.loads(publish.manifest(ep).read_text())['films']] == ['youtube']


@pytest.mark.skipif(sys.platform == 'win32', reason='a shell script stands in for pressroom')
def test_pressroom_is_run_on_the_written_files(studio, monkeypatch, tmp_path, capfd):
    ep = made(studio, project=small())
    fake = tmp_path / 'pressroom'
    fake.write_text(f'#!/bin/sh\necho "$@" > {tmp_path / "args"}\n')
    fake.chmod(0o755)
    monkeypatch.chdir(ep.project_dir)
    assert main(['pressroom', 'ep1', '--site', str(tmp_path / 'site'), '--program', str(fake), '--film']) == 0
    assert (tmp_path / 'args').read_text().split() == ['-s', str(tmp_path / 'site'), 'cutaway', str(ep.path.parent), '--film']
    assert publish.manifest(ep).is_file()
    assert main(['pressroom', '--site', 'x', '--program', str(tmp_path / 'nothing')]) == 1


def test_the_poster_is_the_thumb_card(studio):
    ep = studio('  - {name: one, view: ada, for: 1}\n', project='cards:\n  thumb: {style: thumb, behind: {shot: ada}, text: Hello}\n')
    out = publish.export(ep)
    assert cv2.imread(str(out.parent / 'ep1-poster.jpg')).shape[:2] == (180, 320)


SCENE = '''title: A   # kept
number: 1

# framing
views:
  one: {shot: a, focus: [1, 2]}   # gone with its view
  two:
    shot: b
    zoom: 2

parts:
  - name: first
    view: one
'''


def test_a_view_is_put_in_the_file():
    out = edit.put_view(SCENE, 'three', {'shot': 'c', 'focus': [40.5, 50], 'zoom': 1.5})
    assert '    zoom: 2\n  three: {shot: c, focus: [40.5, 50], zoom: 1.5}\n\nparts:' in out and '# kept' in out
    out = edit.put_view(out, 'two', {'shot': 'd'})
    assert yaml.safe_load(out)['views']['two'] == {'shot': 'd'} and '\n\nparts:' in out
    out = edit.put_view(out, 'one', {'shot': 'a', 'focus': [30, 50], 'zoom': 3}, 'tall')
    assert yaml.safe_load(out)['views']['one'] == {'shot': 'a', 'focus': [1, 2], 'tall': {'focus': [30, 50], 'zoom': 3}}
    assert yaml.safe_load(edit.put_view(out, 'one', {'shot': 'z'}))['views']['one']['tall']
    for text in ('title: A\nviews: {}\nparts: []\n', 'title: A\nparts: []\n', 'title: A', 'views:\nparts: []\n'):
        assert yaml.safe_load(edit.put_view(text, 'v', {'shot': 'x'}))['views'] == {'v': {'shot': 'x'}}
    with pytest.raises(SceneError):
        edit.put_view('views: {a: {shot: b}}\n', 'v', {'shot': 'x'})


def test_targets_are_put_in_the_file():
    out = edit.put_targets(SCENE, ['youtube', 'shorts'])
    assert 'targets: [youtube, shorts]\nviews:' in out and yaml.safe_load(edit.put_targets(out, ['reels']))['targets'] == ['reels']
    assert 'targets' not in edit.put_targets(out, [])
    own = 'targets:\n  youtube:\n  shorts: {captions: burn}\n\ncast: {}\n'
    assert yaml.safe_load(edit.put_targets(own, ['shorts', 'feed'])) == {'targets': {'shorts': {'captions': 'burn'}, 'feed': None}, 'cast': {}}


def test_comic_pages_from_a_scene_and_from_pictures(studio, tmp_path, monkeypatch):
    from cutaway import comic

    ep = made(studio, project=small())
    monkeypatch.chdir(ep.project_dir)
    assert main(['comic', 'new', 'ep1']) == 0
    [page_file] = comic.pages(ep.path.parent)
    page = comic.load(page_file)
    assert page.panels and all(comic.load(page_file).file(p.image).is_file() for p in page.panels)
    said = [b.text for b in page.bubbles]
    assert said and all(b.tail for b in page.bubbles)
    page.bubbles[0].box[0] += 40
    page.bubbles.append(comic.Bubble(text='BOOM', kind='sound', box=[100, 100, 400, 200], turn=-10))
    page.save()
    again = comic.load(page_file)
    assert again.bubbles[0].box == page.bubbles[0].box and again.bubbles[-1].kind == 'sound'
    shot = tmp_path / 'screen shot.png'
    cv2.imwrite(str(shot), np.full((300, 400, 3), 90, np.uint8))
    assert main(['comic', 'new', 'ep1', str(shot)]) == 0
    second = comic.pages(ep.path.parent)[1]
    assert comic.load(second).panels[0].image == 'screen-shot.png'
    assert main(['comic', 'draw', 'ep1']) == 0
    drawn = sorted((ep.path.parent / 'render').glob('comic-*.png'))
    assert [p.name for p in drawn] == ['comic-01.png', 'comic-02.png']
    data = json.loads(publish.manifest(ep).read_text())
    assert {'comic-01.png', 'comic-02.png'} <= {i['file'] for i in data['images']}
    second.unlink()
    assert main(['comic', 'draw', 'ep1']) == 0 and not (ep.path.parent / 'render' / 'comic-02.png').exists()
    second.write_text('panels:\n  - {image: x.png, box: [1, 2]}\n')
    with pytest.raises(SceneError, match='box is'):
        comic.load(second)
