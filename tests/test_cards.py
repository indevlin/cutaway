import json

import cv2
import numpy as np
import pytest
import yaml

from cutaway import cards, cardshop, config, styles
from cutaway.cli import main
from cutaway.director import timeline
from cutaway.model import SceneError, frozen_note, load
from cutaway.render import still
from cutaway.styles import StyleError

ONE = '  - {name: one, view: wide, for: 1}\n'
CARDS = '''
subtitle: And friends
palette: {sea: "#2060a0"}
cards:
  series: {style: plain, for: 2, text: "{name}", small: "{subtitle}", ground: sea, sounds: [boom]}
  scene: {style: plain, for: 1, ground: sea}
opening: [series, scene]
closing: []
'''


@pytest.fixture
def show(studio, tmp_path, monkeypatch):
    ep = studio(ONE, project=CARDS)
    config.store('root', str(tmp_path / 'work'))
    monkeypatch.chdir(ep.project_dir)
    return ep


def test_every_style_draws(studio, tmp_path):
    ep = studio(ONE)
    art = ep.path.parent / 'shots' / 'ada_shot.png'
    for name in styles.available(None):
        takes = styles.read(name, None)['vars']
        assert styles.read(name, None)['about']
        spec = {'style': name, **({'behind': {'shot': 'wide'}} if 'behind' in takes else {}), **({'art': str(art)} if 'art' in takes else {})}
        if name == 'credits':
            spec['text'] = ['One.', 'Two.']
        one = cardshop.card_scene(ep.project_dir, name, ep.path.parent, {name: spec})
        middle, first = still(one, timeline(one), 2.8), still(one, timeline(one), 0)
        assert middle.shape == (180, 320, 3) and middle.max() > 100 and first.mean() <= middle.mean(), name
        spec.pop('behind', None)
        bare = cardshop.card_scene(ep.project_dir, name, None, {name: spec})
        assert still(bare, timeline(bare), 2.8).max() > 40, name


def test_a_name_is_enough_for_a_part(show):
    first, second, _ = show.parts
    assert (first.name, first.card, first.length, first.room) == ('series-card', 'series', 2, 'none') and first.items[0].name == 'boom'
    assert second.length == 1 and not second.items
    sea = still(show, timeline(show), 1.2)[5, 5]
    assert np.allclose(sea, (0xA0, 0x60, 0x20), atol=2)


def test_mistakes_in_cards_are_explained(studio):
    def say(spec, part='a', more=''):
        ep = studio(f'  - {{name: x, card: {part}, for: 3}}\n', project=f'cards: {{a: {spec}}}\n{more}')
        still(ep, timeline(ep), 1.5)

    for spec, message in (('{style: nope}', 'no card style called .nope.; there is banner'), ('{text: x}', 'needs a style'), ('{style: plain, colour: red}', 'has no colour; it takes'),
                          ('{style: plain, color: mauve}', 'mauve.*palette'), ('{style: plain, size: big}', 'not a number'), ('{style: plain, font: swirly}', 'no font called swirly')):
        with pytest.raises((SceneError, StyleError), match=message):
            say(spec)
    with pytest.raises(SceneError, match='no card called .b.; project.yaml cards has a'):
        say('{style: plain}', 'b')


def test_a_scene_can_change_a_card_or_replace_it(show):
    text = show.path.read_text()
    show.path.write_text(text + 'cards: {scene: {size: 50}}\n')
    assert load(show.path).option('cards.scene') == {'style': 'plain', 'for': 1, 'ground': 'sea', 'size': 50}
    show.path.write_text(text + 'cards: {scene: {style: terminal, for: 3}}\n')
    ep = load(show.path)
    assert ep.option('cards.scene') == {'style': 'terminal', 'for': 3} and ep.parts[1].length == 3
    assert ep.option('cards.series.style') == 'plain'


def test_styles_of_your_own(show, tmp_path, capsys):
    assert main(['card', 'copy', 'plain', 'loud']) == 0
    mine = show.project_dir / 'global' / 'styles' / 'loud.yaml'
    mine.write_text('about: Loud.\nvars: {ground: "#ff0000", word: "{title}"}\nlayers:\n  - {fill: $ground}\n  - {text: "$word!", at: [50, 50], size: 200, case: upper}\n')
    assert main(['card', 'copy', 'plain', 'loud']) == 1
    assert main(['card', 'copy', 'strip', 'quiet', '--shared']) == 0 and (tmp_path / 'work' / 'styles' / 'quiet.yaml').is_file()
    capsys.readouterr()
    assert main(['card', 'styles']) == 0
    listed = capsys.readouterr().out
    assert 'Loud.' in listed and 'quiet' in listed
    ep = cardshop.card_scene(show.project_dir, 'x', cards_too={'x': {'style': 'loud'}})
    assert tuple(still(ep, timeline(ep), 1)[2, 2]) == (0, 0, 255)
    mine.write_text('vars: {}\nlayers:\n  - {text: $gone}\n')
    with pytest.raises(StyleError, match='gone is not one of its vars'):
        cards.resolved(cardshop.card_scene(show.project_dir, 'x', cards_too={'x': {'style': 'loud'}}), 'x')


def test_add_writes_a_card_with_its_settings(show):
    path = show.project_dir / 'project.yaml'
    before = path.read_text()
    for style in styles.available(None):
        assert main(['card', 'add', f'my-{style}', style]) == 0
    data = yaml.safe_load(path.read_text())
    assert all(data['cards'][f'my-{s}'] == {'style': s, 'for': 4, **styles.read(s, None)['vars']} for s in styles.available(None))
    assert data['cards']['series'] == yaml.safe_load(before)['cards']['series'] and data['opening'] == ['series', 'scene']
    assert main(['card', 'add', 'series', 'plain']) == 1 and main(['card', 'add', 'x', 'nope']) == 1 and main(['card', 'add', 'x']) == 1
    ep = cardshop.card_scene(show.project_dir, 'my-neon')
    assert still(ep, timeline(ep), 2).max() > 200


def test_a_frozen_card_is_the_same_everywhere(show, capsys):
    project = show.project_dir / 'project.yaml'
    drawn = still(show, timeline(show), 1.5).astype(int)
    assert main(['card', 'freeze', 'scene']) == 1 and 'title or number' in capsys.readouterr().err
    assert main(['card', 'freeze', 'series']) == 0 and main(['card', 'list']) == 0 and 'frozen' in capsys.readouterr().out
    assert frozen_note(show.project_dir, 'series')['card']['for'] == 2
    ep = load(show.path)
    assert np.abs(still(ep, timeline(ep), 1.5) - drawn).mean() < 3
    project.write_text(project.read_text().replace('for: 2', 'for: 9').replace('ground: sea, sounds', 'ground: "#ff0000", sounds'))
    ep = load(show.path)
    assert ep.parts[0].length == 2 and np.abs(still(ep, timeline(ep), 1.5) - drawn).mean() < 3
    main(['check', 'ep1'])
    assert 'series card has changed since it was frozen' in capsys.readouterr().err
    text = show.path.read_text()
    show.path.write_text(text + 'cards: {series: {size: 9}}\n')
    with pytest.raises(SceneError, match='series card is frozen'):
        load(show.path)
    show.path.write_text(text)
    assert main(['render', 'ep1', '--draft', '--jobs', '1']) == 0
    assert main(['card', 'thaw', 'series']) == 0 and load(show.path).parts[0].length == 9
    assert not list((show.project_dir / 'global' / 'cards').iterdir())


def test_looking_at_cards(show, tmp_path):
    out = tmp_path / 'c.png'
    assert main(['card', 'show', 'scene', '--scene', 'ep1', '--at', '0.8', '--out', str(out)]) == 0 and cv2.imread(str(out)).shape == (180, 320, 3)
    assert main(['card', 'play', 'series', '--no-open']) == 0 and (config.cache() / 'show' / 'cards' / 'series.mp4').is_file()
    assert main(['card', 'sheet', '--no-open']) == 0 and (config.cache() / 'show' / 'cards' / 'styles.jpg').is_file()
    assert main(['card', 'show']) == 2 and main(['card', 'show', 'nope']) == 1


def test_scenes_from_templates(show):
    scene, folder = show.path.parent, show.project_dir
    for name in ('masks', 'lines', 'render'):
        (scene / name).mkdir()
        (scene / name / 'x').write_text('x')
    assert main(['new', 'ep2', 'Plain']) == 0 and load(folder / 'scenes' / 'ep2').parts[-1].name == 'first'
    assert main(['template', 'save', 'ep1']) == 0 and main(['template', 'save', 'ep2', 'empty']) == 0
    saved = folder / 'global' / 'templates' / 'default'
    assert sorted(p.name for p in saved.iterdir()) == ['masks', 'scene.yaml']
    (saved / 'scene.yaml').write_text('# mine\n' + (saved / 'scene.yaml').read_text())
    assert main(['new', 'ep3', 'It\'s "three": a tale']) == 0
    made = folder / 'scenes' / 'ep3'
    ep = load(made)
    assert ep.title == 'It\'s "three": a tale' and ep.number == 5 and ep.parts[-1].name == 'one' and 'ada2' in ep.views
    assert (made / 'scene.yaml').read_text().startswith('# mine\n') and (made / 'masks' / 'x').is_file()
    assert (made / 'shots').is_dir() and not list((made / 'shots').iterdir()) and not (made / 'lines').exists()
    assert main(['new', 'ep4', 'Four', '--template', 'empty']) == 0 and load(folder / 'scenes' / 'ep4').parts[-1].name == 'first'
    assert main(['new', 'ep5', 'Five', '--like', 'ep1']) == 0 and 'ada2' in load(folder / 'scenes' / 'ep5').views
    assert main(['new', 'ep6', 'Six', '--template', 'gone']) == 1 and main(['new', 'ep6', 'Six', '--like', 'gone']) == 1
    assert not (folder / 'scenes' / 'ep6').exists()


def test_a_new_project_works_as_it_is(tmp_path, monkeypatch):
    config.store('root', str(tmp_path / 'films'))
    monkeypatch.chdir(tmp_path)
    assert main(['new', 'fresh/one', 'First: light']) == 0
    ep = load(tmp_path / 'films' / 'projects' / 'fresh' / 'scenes' / 'one')
    assert still(ep, timeline(ep), 2).max() > 150 and still(ep, timeline(ep), 7).max() > 150
    assert (ep.project_dir / 'global' / 'templates' / 'default' / 'scene.yaml').is_file()
    assert json.loads(json.dumps(ep.option('opening'))) == ['series', 'scene']


def test_a_layer_can_start_or_end_from_the_cards_end(show):
    assert main(['card', 'copy', 'plain', 'late']) == 0
    mine = show.project_dir / 'global' / 'styles' / 'late.yaml'
    mine.write_text('vars: {}\nlayers:\n  - {fill: "#000000"}\n  - {fill: "#ff0000", start: end-1}\n  - {fill: "#00ff00", end: end-2.5}\n')
    ep = cardshop.card_scene(show.project_dir, 'x', cards_too={'x': {'style': 'late', 'for': 4}})
    tl = timeline(ep)
    colours = [tuple(int(v) for v in still(ep, tl, t)[90, 160]) for t in (1.0, 2.0, 3.5)]
    assert colours[0][1] > 150 and max(colours[1]) < 10 and colours[2][2] > 150
