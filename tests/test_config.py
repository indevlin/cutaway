from pathlib import Path

import cv2
import numpy as np
import pytest

from cutaway import config, voices
from cutaway.cli import main
from cutaway.config import ConfigError
from cutaway.director import timeline
from cutaway.model import SceneError, load

PART = '  - {name: one, view: wide, for: 1}\n'


def test_the_layout(studio, tmp_path, settings):
    ep = studio(PART)
    home, show = tmp_path / 'home', tmp_path / 'work' / 'projects' / 'show'
    assert config.path() == home / 'config.yaml' == settings
    assert ep.project_dir == show and ep.finished == show / 'scenes' / 'ep1' / 'render' and ep.takes == show / 'scenes' / 'ep1' / 'lines'
    assert ep.build == home / 'cache' / 'show' / 'ep1' and ep.cutouts == home / 'cache' / 'show' / 'cutouts'
    assert voices.voice_python() == home / 'voice' / 'bin' / 'python' and voices.worker_env()['HF_HOME'] == str(home / 'models')


def test_everything_made_again_is_in_the_cache(studio, tmp_path, monkeypatch):
    ep = studio('  - {name: one, view: ada, for: 1}\n', '  lifted: {shot: ada, cutout: {box: [30, 20, 70, 100]}}\n')
    before = {p for p in (tmp_path / 'work').rglob('*')}
    monkeypatch.chdir(ep.project_dir)
    for command in (['check', 'ep1'], ['board', 'ep1', '--no-open'], ['frame', 'ep1', '--no-open'], ['render', 'ep1', '--draft', '--jobs', '1']):
        main(command)
    assert {p for p in (tmp_path / 'work').rglob('*')} == before
    assert main(['render', 'ep1', '--jobs', '1']) == 0 and main(['still', 'ep1', '0.5']) == 0
    assert {p.name for p in ep.finished.iterdir()} == {'ep1.mp4', 'ep1.srt', 'ep1.transcript.md', 'ep1-0.5.png'}
    assert main(['clean', 'show/ep1']) == 0 and not ep.build.exists()
    assert main(['clean']) == 0 and config.cache().is_dir() and not list(config.cache().iterdir())
    assert main(['clean', '../..']) == 2 and ep.path.is_file()


def test_nothing_is_assumed_without_a_root(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match='config set root'):
        config.root()
    for command in (['new', 'show/ep1', 'One'], ['plan', 'ep1'], ['plan', 'show/ep1'], ['projects'], ['voice', 'list']):
        assert main(command) == 1 and 'root is not set' in capsys.readouterr().err
    assert main(['new', 'ep1', 'One']) == 1 and 'PROJECT/ep1' in capsys.readouterr().err
    assert main(['config', 'get', 'root']) == 1
    assert list(tmp_path.iterdir()) == []


def test_set_keeps_the_rest_of_the_file(settings, tmp_path, monkeypatch, capsys):
    settings.parent.mkdir()
    settings.write_text('# mine\nroot: /old   # note\n\n')
    place = tmp_path / 'new place: here'
    assert main(['config', 'set', 'root', str(place), 'cache', '/scratch']) == 0
    assert settings.read_text() == f"# mine\nroot: '{place}'\ncache: /scratch\n"
    assert (place / 'projects').is_dir() and (place / 'voices').is_dir() and config.cache() == Path('/scratch')
    monkeypatch.setenv('CUTAWAY_ROOT', '/other')
    capsys.readouterr()
    assert main(['config']) == 0 and '$CUTAWAY_ROOT' in capsys.readouterr().out
    monkeypatch.setenv('CUTAWAY_ROOT', 'other')
    with pytest.raises(ConfigError, match='full path'):
        config.root()


def test_bad_settings(settings, capsys):
    assert main(['config', 'set', 'root', '/a', 'shotz', '/b']) == 1 and 'shotz' in capsys.readouterr().err
    assert not settings.exists()
    assert main(['config', 'set', 'root']) == 2
    assert main(['config', 'init']) == 0 and main(['config', 'init']) == 1
    assert config.read() == {'cache': 'cache', 'models': 'models'}
    settings.write_text('shotz: /a\n')
    assert main(['config']) == 1 and 'shotz' in capsys.readouterr().err


def test_paths_expand(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('DISK', '/mnt/big')
    config.store('root', '~/films')
    config.store('models', '$DISK/models')
    assert config.root() == tmp_path / 'films' and config.get('models') == Path('/mnt/big/models')


def test_projects_and_scenes_by_name(tmp_path, monkeypatch, capsys):
    root = tmp_path / 'films'
    (tmp_path / 'elsewhere').mkdir()
    monkeypatch.chdir(tmp_path / 'elsewhere')
    assert main(['config', 'set', 'root', str(root)]) == 0
    assert main(['new', 'show/ep1', 'One: "quoted"']) == 0
    show = root / 'projects' / 'show'
    assert (show / 'voices' / 'host' / 'voice.yaml').is_file() and (show / 'scenes' / 'ep1' / 'shots').is_dir()
    assert load(show / 'scenes' / 'ep1').title == 'One: "quoted"'
    for name in ('ep1', 'show/ep1', str(show / 'scenes' / 'ep1')):
        assert main(['plan', name]) == 0
    assert main(['new', 'other/ep1', 'One']) == 0
    capsys.readouterr()
    assert main(['plan', 'ep1']) == 1 and 'other and show' in capsys.readouterr().err
    assert main(['plan', 'ep9']) == 1 and main(['plan', 'zed/ep1']) == 1 and main(['new', './ep3', 'x']) == 1
    monkeypatch.chdir(show / 'scenes' / 'ep1' / 'shots')
    assert main(['plan', 'ep1']) == 0
    assert main(['new', 'ep2', 'Two']) == 0 and 'number: 2' in (show / 'scenes' / 'ep2' / 'scene.yaml').read_text()
    capsys.readouterr()
    assert main(['projects']) == 0 and 'ep1, ep2' in capsys.readouterr().out
    assert list((tmp_path / 'elsewhere').iterdir()) == []


def test_shared_voices(studio, tmp_path, monkeypatch, capsys):
    ep = studio(PART)
    assert ep.voice('ada') == ep.project_dir / 'voices' / 'ada'
    config.store('root', str(tmp_path / 'work'))
    shared = tmp_path / 'work' / 'voices' / 'ada'
    shared.mkdir(parents=True)
    (shared / 'voice.yaml').write_text('description: Anyone.\n')
    assert ep.voice('ada') == shared
    assert voices.auditions(voices.Voice(shared), 'calm') == config.cache() / 'voices' / 'ada' / 'calm'
    own = ep.project_dir / 'voices' / 'ada'
    own.mkdir(parents=True)
    (own / 'voice.yaml').write_text('description: Ours.\n')
    assert ep.voice('ada') == own
    assert voices.auditions(voices.Voice(own), 'calm') == config.cache() / 'show' / 'auditions' / 'ada' / 'calm'
    monkeypatch.chdir(tmp_path)
    assert main(['voice', 'list', '--project', 'show']) == 0
    out = capsys.readouterr().out
    assert str(own.parent) in out and str(shared.parent) in out
    assert main(['voice', 'audition', 'zed', '--project', 'show']) == 1 and str(own.parent / 'zed' / 'voice.yaml') in capsys.readouterr().err
    assert main(['voice', 'audition', 'zed', '--shared']) == 1 and str(shared.parent / 'zed' / 'voice.yaml') in capsys.readouterr().err
    assert main(['voice', 'audition', 'ada']) == 1 and '--project' in capsys.readouterr().err


def test_pictures_come_from_the_scene_then_the_project(studio):
    ep = studio(PART)
    (ep.project_dir / 'shots').mkdir()
    for name in ('wide_shared.png', 'station.png'):
        cv2.imwrite(str(ep.project_dir / 'shots' / name), np.zeros((9, 16, 3), np.uint8))
    assert ep.picture('wide').parent == ep.path.parent / 'shots'
    assert ep.picture('station').parent == ep.project_dir / 'shots'
    with pytest.raises(SceneError, match='no picture in .*ep1/shots or .*show/shots'):
        ep.picture('ship')


def test_every_scene_gets_the_opening_and_closing(studio):
    around = 'opening: [{name: first, card: black, for: 1}]\nclosing: [{name: last, card: black, for: 1}]\n'
    ep = studio(PART, project=around)
    assert [p.name for p, _, _ in timeline(ep).parts] == ['first', 'one', 'last']
    text = ep.path.read_text()
    ep.path.write_text(text + 'opening: false\nclosing: [{name: own, card: black, for: 1}]\n')
    assert [p.name for p in load(ep.path).parts] == ['one', 'own']


def test_a_scene_lays_its_own_cards_over_the_project(studio):
    ep = studio(PART, project='cards: {title: {text: "{title}", size: 80}, credit: {text: [x]}}\n')
    ep.path.write_text(ep.path.read_text() + 'cards: {title: {size: 50, banner: art/own.png}}\nlook: {shake: 0}\n')
    (ep.path.parent / 'art').mkdir()
    (ep.path.parent / 'art' / 'own.png').write_bytes(b'')
    ep = load(ep.path)
    assert ep.option('cards.title') == {'text': '{title}', 'size': 50, 'banner': 'art/own.png'} and ep.option('cards.credit.text') == ['x']
    assert ep.file('art/own.png').parent.parent == ep.path.parent and ep.file('art/theirs.png').parent.parent == ep.project_dir


def test_a_scene_outside_a_project_says_so(tmp_path):
    (tmp_path / 'scene.yaml').write_text('parts: []\n')
    with pytest.raises(SceneError, match='not in a project'):
        load(tmp_path)
