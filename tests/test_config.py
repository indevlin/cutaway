from pathlib import Path

import pytest

from cutaway import config, voices
from cutaway.cli import main
from cutaway.config import ConfigError
from cutaway.model import EpisodeError, load
from cutaway.voices import VoiceError

SCENE = '  - {name: one, view: wide, for: 1}\n'


def test_nothing_is_assumed_without_a_config(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for key in ('projects', 'shots', 'voice_env', 'models'):
        assert config.get(key) is None
        assert main(['config', 'get', key]) == 1
    with pytest.raises(ConfigError, match='config set voice_env'):
        voices.voice_python()
    assert main(['new', 'show/ep1', 'One']) == 1 and 'config set projects' in capsys.readouterr().err
    assert main(['plan', 'show/ep1']) == 1 and 'projects folder is not set' in capsys.readouterr().err
    assert main(['new', 'ep1', 'One']) == 1 and 'PROJECT/ep1' in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_set_keeps_the_rest_of_the_file(settings, tmp_path, monkeypatch, capsys):
    settings.write_text('# mine\nprojects: /old   # note\n\nshots: /pics\n')
    assert main(['config', 'set', 'projects', '/new place: here', 'dist', '/films']) == 0
    assert settings.read_text() == "# mine\nprojects: '/new place: here'\n\nshots: /pics\ndist: /films\n"
    assert config.get('projects') == Path('/new place: here')
    monkeypatch.setenv('CUTAWAY_SHOTS', '/other')
    capsys.readouterr()
    assert main(['config']) == 0 and '$CUTAWAY_SHOTS' in capsys.readouterr().out
    assert config.get('shots') == Path('/other')
    monkeypatch.setenv('CUTAWAY_SHOTS', 'pics')
    with pytest.raises(ConfigError, match='full path'):
        config.get('shots')


def test_bad_settings(settings, capsys):
    assert main(['config', 'set', 'shots', '/a', 'shotz', '/b']) == 1 and 'shotz' in capsys.readouterr().err
    assert not settings.exists()
    assert main(['config', 'set', 'shots']) == 2
    settings.write_text('shotz: /a\n')
    assert main(['config']) == 1 and 'shotz' in capsys.readouterr().err


def test_init_writes_every_setting(settings):
    assert main(['config', 'init']) == 0 and main(['config', 'init']) == 1
    assert all(f'\n{key}:' in settings.read_text() for key in config.KEYS)
    assert config.read() == {'build': 'build', 'dist': 'dist'}


def test_paths_expand(monkeypatch, tmp_path):
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('DISK', '/mnt/big')
    config.store('shots', '~/pics')
    config.store('models', '$DISK/models')
    assert config.get('shots') == tmp_path / 'pics' and config.get('models') == Path('/mnt/big/models')
    assert voices.worker_env()['HF_HUB_CACHE'] == '/mnt/big/models'


def test_a_new_project_goes_in_the_projects_folder(tmp_path, monkeypatch, capsys):
    config.store('projects', str(tmp_path / 'films'))
    (tmp_path / 'elsewhere').mkdir()
    monkeypatch.chdir(tmp_path / 'elsewhere')
    assert main(['new', 'show/ep1', 'One']) == 0
    show = tmp_path / 'films' / 'show'
    assert (show / 'voices' / 'host' / 'voice.yaml').is_file() and (show / 'ep1' / 'episode.yaml').is_file()
    capsys.readouterr()
    assert main(['plan', 'show/ep1']) == 0
    assert main(['projects']) == 0 and 'ep1' in capsys.readouterr().out
    assert main(['voice', 'list', '--project', 'show']) == 0 and str(show / 'voices') in capsys.readouterr().out
    assert main(['voice', 'list']) == 1 and '--project' in capsys.readouterr().err
    assert main(['voice', 'audition', 'zed', '--project', 'show']) == 1
    assert str(show / 'voices' / 'zed' / 'voice.yaml') in capsys.readouterr().err
    monkeypatch.chdir(show / 'ep1')
    assert main(['new', 'ep2', 'Two']) == 0 and 'number: 2' in (show / 'ep2' / 'episode.yaml').read_text()
    assert list((tmp_path / 'elsewhere').iterdir()) == []


def test_where_pictures_come_from(studio, tmp_path):
    ep = studio(SCENE)
    series = ep.series_path.read_text()
    assert ep.picture('wide') == tmp_path / 'shots' / 'wide_shot.png'

    def shots(line):
        ep.series_path.write_text(series.replace('shots: ../shots\n', line))
        return load(ep.path).shots

    assert shots('') is None and shots('shots: show\n') is None
    with pytest.raises(EpisodeError, match='config set shots'):
        load(ep.path).picture('wide')
    config.store('shots', str(tmp_path / 'pics'))
    assert shots('') == tmp_path / 'pics'
    assert shots('shots: show\n') == tmp_path / 'pics' / 'show'
    assert shots('shots: ./here\n') == ep.series_dir / 'here'
    assert shots('shots: /there\n') == Path('/there')
    assert load(ep.path, tmp_path / 'other').shots == tmp_path / 'other'


def test_output_folders(studio, tmp_path):
    ep = studio(SCENE)
    assert ep.dist == ep.series_dir / 'dist' and ep.build == ep.series_dir / 'build' / 'ep1'
    config.store('dist', str(tmp_path / 'out'))
    config.store('build', 'work')
    assert ep.dist == tmp_path / 'out' / 'show' and ep.cutouts == ep.series_dir / 'work' / 'cutouts'
    config.store('projects', str(tmp_path.parent))
    assert ep.dist == tmp_path / 'out' / tmp_path.name / 'show'


def test_a_missing_voice_environment_says_where(tmp_path):
    config.store('voice_env', str(tmp_path / 'gone'))
    with pytest.raises(VoiceError, match='gone'):
        voices.run_worker('design', [])
