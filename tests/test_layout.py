'''The folders of a project, new and old.'''

import cv2
import numpy as np
import pytest
import yaml

from cutaway import cardshop, config, files, layout, publish, voices
from cutaway.cli import main
from cutaway.director import timeline
from cutaway.model import load
from cutaway.render import still

VIEWS = "  cy: {shot: characters/cy/shots/front.png, who: cy}\n  far: {shot: hangar}\n"
PARTS = """  - {name: sign, card: logo, for: 1}
  - {name: own, card: house, for: 1}
  - {name: a, view: ada, for: 1, lines: [{ada: Hello there.}]}
  - {name: b, view: cy, for: 1}
  - {name: c, view: far, for: 1}
  - {name: d, view: cy-front, for: 1}
"""


@pytest.fixture
def old(studio, speech_model, font, tmp_path):
    '''A project from before the folders were sorted, with something in each.'''
    config.store('root', str(tmp_path / 'work'))
    root = tmp_path / 'work' / 'projects' / 'show'

    def picture(where, value):
        (root / where).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(root / where), np.full((360, 640, 3), value, np.uint8))

    picture('art/logo.png', 90)
    picture('shots/hangar.png', 140)
    picture('characters/cy/shots/front.png', 60)
    (root / 'characters/cy/character.yaml').write_text('name: Cy\nportrait: art/logo.png\nviews: {front: {shot: front}}\n')
    (root / 'fonts').mkdir()
    (root / 'fonts/own.ttf').write_bytes(font.read_bytes())
    (root / 'templates/default').mkdir(parents=True)
    (root / 'templates/default/scene.yaml').write_text('title: x\nnumber: 0\nparts:\n  - {name: from-template, view: far, for: 1}\nviews:\n  far: {shot: hangar}\n')
    (root / 'resources').mkdir()
    (root / 'resources/notes.md').write_text('mine')
    ep = studio(PARTS, views=VIEWS, project="cards: {title: {style: plain, for: 1}, credit: {style: credits}, logo: {style: credits, text: [Hi], logo: art/logo.png}, house: {style: house}}\n")
    path = root / 'project.yaml'
    path.write_text(path.read_text().replace(f'{{captions: {font}}}', '{captions: fonts/own.ttf}'))
    assert main(['card', 'copy', 'plain', 'house', '--project', 'show']) == 0
    (root / 'voices/ada').mkdir(parents=True)
    (root / 'voices/ada/voice.yaml').write_text('description: Low.\nmoods: {calm: {text: One two three.}}\n')
    (root / 'styles').is_dir() or (root / 'global/styles').rename(root / 'styles')
    if (root / 'global').is_dir():
        (root / 'global').rmdir()
    assert main(['voice', 'audition', 'ada', '--project', 'show']) == 0 and main(['voice', 'keep', 'ada', 'calm', '1', '--project', 'show']) == 0
    assert main(['speak', 'show/ep1']) == 0
    (root / 'cards').mkdir()
    cardshop.freeze(root, 'logo')
    return load(ep.path)


def all_of(ep):
    tl = timeline(ep, voices.lookup(ep))
    return [still(ep, tl, t, False) for t in np.arange(0.2, tl.end, 0.5)], [(s.start, s.end, s.voice) for s in tl.spoken]


def test_sorting_changes_nothing_but_where_things_are(old, capsys):
    root = old.project_dir
    assert not (root / 'global').exists()
    pictures, speech = all_of(old)
    assert speech[0][2] and old.frozen('logo')
    written = {p.name + p.parent.name: p.read_bytes() for p in files.documents(root)}
    assert main(['sort', 'show']) == 0 and (root / 'voices').is_dir() and 'Nothing has moved' in capsys.readouterr().out
    assert main(['sort', 'show', '--go']) == 0
    assert sorted(p.name for p in root.iterdir()) == ['global', 'project.yaml', 'resources', 'scenes']
    assert sorted(p.name for p in (root / 'resources').iterdir()) == ['art', 'fonts', 'notes.md']
    assert sorted(p.name for p in (root / 'global').iterdir()) == ['cards', 'characters', 'shots', 'styles', 'templates', 'voices']
    ep = load(old.path)
    again, said = all_of(ep)
    assert said == speech and len(again) == len(pictures) and all(np.array_equal(a, b) for a, b in zip(again, pictures))
    assert ep.frozen('logo') and not cardshop.stale(root)
    assert {p.name + p.parent.name: p.read_bytes() for p in files.documents(root)} == written
    assert next(p for p in publish.read_json(publish.index(root))['cast'] if p['id'] == 'cy')['portrait'] == 'resources/art/logo.png'
    assert main(['new', 'show/ep2', 'Next']) == 0 and 'from-template' in (root / 'scenes/ep2/scene.yaml').read_text()
    assert main(['sort', 'show']) == 0 and 'sorted already' in capsys.readouterr().out


def test_what_is_renamed_afterwards_is_followed(old):
    root = old.project_dir
    layout.sort(root)
    files.rename(root / 'resources/art/logo.png', 'badge')
    files.rename(root / 'global/characters/cy/shots/front.png', 'ahead')
    data = yaml.safe_load((root / 'project.yaml').read_text())
    assert data['cards']['logo']['logo'] == 'resources/art/badge.png'
    assert load(old.path).views['cy'].shot == 'global/characters/cy/shots/ahead.png' and files.uses(root / 'resources/fonts/own.ttf') == ['project.yaml']


def test_two_halves_are_put_together_and_nothing_is_written_over(old):
    root = old.project_dir
    (root / 'global/shots').mkdir(parents=True)
    (root / 'global/shots/hangar.png').write_bytes(b'another')
    with pytest.raises(layout.LayoutError, match='hangar.png'):
        layout.sort(root)
    assert (root / 'voices').is_dir() and (root / 'shots/hangar.png').is_file()
    (root / 'global/shots/hangar.png').rename(root / 'global/shots/dock.png')
    layout.sort(root)
    assert sorted(p.name for p in (root / 'global/shots').iterdir()) == ['dock.png', 'hangar.png'] and not (root / 'shots').exists()
