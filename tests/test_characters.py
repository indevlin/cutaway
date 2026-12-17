'''Characters with their own folders, and their looks.'''

import json
import shutil

import cv2
import numpy as np
import pytest
import yaml

from cutaway import characters, checks, config, files, publish
from cutaway.cli import main
from cutaway.director import timeline
from cutaway.model import SceneError, load
from cutaway.render import still

PARTS = '  - name: talk\n    talk: [ada, ada2]\n    lines: [{ada: Hello there.}]\n'


@pytest.fixture
def scene(studio, tmp_path):
    config.store('root', str(tmp_path / 'work'))
    return studio(PARTS)


def picture(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((360, 640, 3), value, np.uint8))


def write(scene, text):
    scene.path.write_text(text)
    return load(scene.path)


def shade(ep, at=0.2):
    return still(ep, timeline(ep), at, False, scale=0.25).mean()


def test_one_is_made_from_a_scene(scene, capsys):
    project = scene.project_dir
    before, was = scene.path.read_text(), still(scene, timeline(scene), 0.2)
    assert main(['character', 'new', 'ada', '--from', 'show/ep1', '--project', 'show']) == 0
    c = characters.read(project / 'global' / 'characters' / 'ada')
    assert c.data['name'] == 'Ada' and c.data['color'] == '#f2a6ff'
    assert c.data['views'] == {'ada': {'shot': 'ada_shot', 'zoom': 1.5}, 'ada2': {'shot': 'ada_shot', 'zoom': 2}}
    assert 'ada' not in yaml.safe_load((project / 'project.yaml').read_text())['cast']
    assert scene.path.read_text() == before
    assert np.array_equal(still(load(scene.path), timeline(load(scene.path)), 0.2), was)
    assert main(['new', 'show/ep2', 'Next']) == 0
    for name in ('resources', 'global', 'scenes', 'global/characters', 'resources/fonts'):
        assert (project / name).is_dir() and files.fixed(project / name)
    (project / 'scenes' / 'ep2' / 'scene.yaml').write_text('title: Next\nnumber: 4\nparts:\n  - {name: a, view: ada-ada2, lines: [{ada: Hi.}]}\n')
    ep = load(project / 'scenes' / 'ep2')
    assert ep.views['ada-ada2'].shot == 'global/characters/ada/shots/ada_shot.png' and ep.views['ada-ada2'].who == ('ada',)
    assert ep.person('ada').name == 'Ada' and still(ep, timeline(ep), 0.1).any()
    assert main(['character', 'new', 'ada', '--project', 'show']) == 1
    assert main(['character', '--project', 'show']) == 0 and 'ada-ada2' in capsys.readouterr().out


def test_looks_start_at_a_scene_and_can_be_asked_for(scene):
    folder = scene.project_dir / 'global' / 'characters' / 'cy'
    picture(folder / 'shots' / 'front.png', 40)
    picture(folder / 'looks' / 'party' / 'front.png', 120)
    picture(folder / 'looks' / 'suit' / 'smart.png', 220)
    (folder / 'character.yaml').write_text(
        'name: Cy\nface: hidden\nfilter: helmet\nviews:\n  front: {shot: front, focus: [50, 40], zoom: 1.2}\n'
        'looks:\n  party: {from: 2}\n  suit:\n    from: 5\n    face: seen\n    filter: radio\n    views:\n      front: {shot: smart}\n')
    body = 'title: T\nnumber: {}\n{}look: {{shake: 0, vignette: 0}}\nparts:\n  - {{name: a, view: cy-front, for: 1}}\n'
    seen = {}
    for number, cast, look in ((1, '', ''), (2, '', 'party'), (4, '', 'party'), (5, '', 'suit'), (9, 'cast: {cy: {look: party}}\n', 'party'), (9, 'cast: {cy: {look: plain}}\n', '')):
        ep = write(scene, body.format(number, cast))
        assert ep.looks == {'cy': look}
        seen[look] = shade(ep)
    assert seen[''] < seen['party'] < seen['suit']
    ep = write(scene, body.format(5, ''))
    assert (ep.person('cy').face, ep.person('cy').filter) == ('seen', 'radio') and ep.views['cy-front'].focus == (50, 40)
    with pytest.raises(SceneError, match="no look called 'hat'"):
        write(scene, body.format(5, 'cast: {cy: {look: hat}}\n'))
    with pytest.raises(SceneError, match='bob has no looks'):
        write(scene, body.format(5, 'cast: {bob: {look: hat}}\n'))


def test_a_scenes_picture_of_the_same_name_is_used_instead(scene):
    folder = scene.project_dir / 'global' / 'characters' / 'cy'
    picture(folder / 'shots' / 'cy-screen.png', 40)
    (folder / 'character.yaml').write_text('name: Cy\nviews:\n  screen: {shot: cy-screen}\n  near: {like: screen, zoom: 2}\n')
    body = 'title: T\nnumber: 1\nlook: {shake: 0, vignette: 0}\nparts:\n  - {name: a, view: cy-near, for: 1}\n'
    dark = shade(write(scene, body))
    own = scene.path.parent / 'shots' / 'cy-screen.jpg'
    picture(own, 220)
    ep = load(scene.path)
    assert ep.picture(ep.views['cy-near'].shot) == own and shade(ep) > dark + 50
    assert files.uses(own) == ['ep1'] and files.uses(folder / 'shots' / 'cy-screen.png') == ['cy']
    # one that only contains the name is not
    own.rename(own.with_name('not-cy-screen.jpg'))
    assert 'characters' in load(scene.path).views['cy-near'].shot


def test_the_unlisted_are_credited_only_in_scenes(scene):
    project = scene.project_dir
    folder = project / 'global' / 'characters' / 'cy'
    picture(folder / 'shots' / 'front.png', 40)
    (folder / 'character.yaml').write_text('name: Cy Marsh\nrole: Guest\nlisted: false\nviews: {front: {shot: front}}\n')
    other = project / 'global' / 'characters' / 'dee'
    picture(other / 'face.png', 90)
    other.joinpath('character.yaml').write_text('name: Dee\nrole: Cook\nportrait: face.png\nlooks: {old: {from: 1, role: Baker}, later: {from: 90, role: Judge}}\n')
    ep = write(scene, 'title: T\nnumber: 1\nparts:\n  - {name: a, view: cy-front, lines: [{cy: Hello.}]}\n')
    assert publish.cast(ep) == [{'id': 'cy', 'name': 'Cy Marsh', 'lines': 1}]
    people = json.loads(publish.index(project).read_text())['cast']
    assert [p['id'] for p in people] == ['dee', 'ada', 'bob']
    assert people[0] == {'id': 'dee', 'name': 'Dee', 'role': 'Baker', 'portrait': 'global/characters/dee/face.png'}


def test_a_look_is_added_without_touching_the_rest(scene):
    project = scene.project_dir
    characters.make(project, 'ada')
    path = project / 'global' / 'characters' / 'ada' / 'character.yaml'
    path.write_text(path.read_text() + '# mine\n')
    run = ['character', 'look', 'ada', '--project', 'show']
    assert main([*run[:3], 'party', *run[3:], '--from', 'ep1', '--start', '3']) == 0
    assert characters.read(path.parent).looks['party']['from'] == 3
    assert main([*run[:3], 'suit', *run[3:]]) == 0
    c = characters.read(path.parent)
    assert '# mine' in path.read_text() and list(c.looks) == ['party', 'suit'] and (c.folder / 'looks' / 'party' / 'ada_shot.png').is_file()
    assert (c.folder / 'looks' / 'suit').is_dir() and main([*run[:3], 'suit', *run[3:]]) == 1


def test_masks_and_renames_follow(scene):
    project = scene.project_dir
    mask = scene.path.parent / 'masks' / 'ada.png'
    picture(mask, 255)
    write(scene, scene.path.read_text().replace('who: ada, zoom: 1.5}', 'who: ada, zoom: 1.5, cutout: {mask: masks/ada.png}}'))
    c = characters.make(project, 'ada', scene.path.parent)
    characters.add_look(c, 'party', 3, scene.path.parent)
    ep = write(scene, 'title: T\nnumber: 1\nparts:\n  - {name: a, view: ada-ada, for: 1}\n')
    assert ep.mask(ep.views['ada-ada'].cutout.mask) == c.folder / 'masks' / 'ada.png'
    assert not [p for p in checks.problems(ep, timeline(ep)) if 'mask' in p]
    c.path.write_text(c.path.read_text().replace(', cutout: {mask: masks/ada.png}', '', 2).replace('zoom: 1.5}', 'zoom: 1.5, cutout: {mask: masks/ada.png}}', 1))
    ep = write(scene, 'title: T\nnumber: 3\nparts:\n  - {name: a, view: ada-ada, for: 1}\n')
    assert ep.looks['ada'] == 'party' and ep.views['ada-ada'].cutout is None  # the mask was for the other picture
    files.rename(c.folder / 'looks' / 'party' / 'ada_shot.png', 'hat')
    data = yaml.safe_load(c.path.read_text())
    assert data['views']['ada']['shot'] == 'ada_shot' and data['looks']['party']['views']['ada']['shot'] == 'hat'
    write(scene, 'title: T\nnumber: 1\nviews: {x: {shot: characters/ada/shots/ada_shot.png}}\nparts:\n  - {name: a, view: x, for: 1}\n')
    files.rename(c.folder / 'shots' / 'ada_shot.png', 'near')
    assert 'shot: global/characters/ada/shots/near.png' in scene.path.read_text()
    assert files.fixed(c.folder) and files.fixed(c.path) and files.home_for(project / 'x.png', c.folder) == c.folder / 'shots'


def test_a_hole_in_a_picture_is_pointed_out(scene):
    im = np.full((360, 640, 4), 200, np.uint8)
    im[100:200, 100:200, 3] = 0
    cv2.imwrite(str(scene.path.parent / 'shots' / 'screen.png'), im)
    ep = write(scene, 'title: T\nnumber: 1\nviews: {x: {shot: screen}}\nparts:\n  - {name: a, view: x, for: 1}\n')
    assert any('screen.png is see-through' in p for p in checks.problems(ep, timeline(ep)))


def test_mistakes_are_named(scene):
    folder = scene.project_dir / 'global' / 'characters' / 'cy'
    folder.mkdir(parents=True)
    for text, said in (('nmae: Cy\n', 'unknown nmae'), ('looks: {hat: {colour: red}}\n', "look 'hat': unknown colour"), ('looks: {hat: {from: soon}}\n', 'number of a scene'), ('looks: {plain: {}}\n', 'means no look')):
        (folder / 'character.yaml').write_text(text)
        with pytest.raises(SceneError, match=said):
            load(scene.path)
    shutil.rmtree(folder)
    load(scene.path)
