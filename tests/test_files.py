'''Files renamed, moved and added, with the YAML that names them.'''

import json

import pytest

from cutaway import config, files, publish
from cutaway.model import SceneError, load


@pytest.fixture
def scene(studio, tmp_path):
    config.store('root', str(tmp_path / 'work'))
    return studio('  - {name: one, view: ada, for: 1}\n  - {name: two, card: title}\n')


def test_a_picture_is_renamed_where_it_is_used(scene):
    shots = scene.path.parent / 'shots'
    text = scene.path.read_text()
    assert files.uses(shots / 'ada_shot.png') == ['ep1']
    new = files.rename(shots / 'ada_shot.png', 'Ada close')
    assert new == shots / 'Ada close.png' and new.is_file()
    assert scene.path.read_text() == text.replace('shot: ada,', 'shot: Ada close,').replace('shot: ada_shot', 'shot: Ada close')
    assert load(scene.path).picture(load(scene.path).views['ada'].shot) == new


def test_a_name_that_would_mean_another_picture_is_written_in_full(scene):
    shots = scene.path.parent / 'shots'
    files.rename(shots / 'bob_shot.png', 'wide_bob')
    ep = load(scene.path)
    assert ep.picture(ep.views['wide'].shot).name == 'wide_shot.png' and ep.picture(ep.views['bob'].shot).name == 'wide_bob.png'


def test_a_picture_moves_to_the_project(scene):
    shots, project = scene.path.parent / 'shots', scene.project_dir
    new = files.move(shots / 'bob_shot.png', project / 'shots')
    ep = load(scene.path)
    assert ep.picture(ep.views['bob'].shot) == new
    with pytest.raises(SceneError, match='inside its own project'):
        files.relocate(new, project.parent / 'x.png')
    other = files.copy(scene.path.parent, 'ep2')
    with pytest.raises(SceneError, match='ep1 uses bob_shot.png'):
        files.move(new, other / 'shots')
    assert new.is_file()


def test_a_path_in_the_project_file_follows(scene):
    project = scene.project_dir
    (project / 'art').mkdir()
    (project / 'art' / 'hull.png').write_bytes(b'x')
    p = project / 'project.yaml'
    p.write_text(p.read_text() + "# kept\ncardset: {layers: [{art: 'art/hull.png'}]}\n")
    files.rename(project / 'art' / 'hull.png', 'ship')
    assert "# kept\ncardset: {layers: [{art: art/ship.png}]}" in p.read_text()
    files.relocate(project / 'art', project / 'drawings')
    assert 'drawings/ship.png' in p.read_text()


def test_a_scene_takes_its_films_and_cache_along(scene):
    render = scene.finished
    (render / 'captions').mkdir(parents=True)
    for name in ('ep1.mp4', 'ep1-shorts.mp4', 'ep1-poster.jpg', 'captions/ep1.srt', 'other.png', 'ep10.mp4'):
        (render / name).write_bytes(b'x')
    publish.write_json(publish.manifest(scene), {'scene': {'id': 'ep1'}, 'films': [{'file': 'ep1.mp4', 'srt': 'captions/ep1.srt'}], 'poster': {'file': 'ep1-poster.jpg'}, 'images': [{'file': 'other.png'}]})
    scene.build.mkdir(parents=True)
    new = files.rename(scene.path.parent, 'night')
    assert sorted(p.relative_to(new / 'render').as_posix() for p in (new / 'render').rglob('*') if p.is_file()) == [
        'captions/night.srt', 'ep10.mp4', 'night-poster.jpg', 'night-shorts.mp4', 'night.cutaway.json', 'night.mp4', 'other.png']
    data = json.loads((new / 'render' / 'night.cutaway.json').read_text())
    assert data['scene']['id'] == 'night' and data['films'][0] == {'file': 'night.mp4', 'srt': 'captions/night.srt'} and data['images'] == [{'file': 'other.png'}]
    assert load(new).build.is_dir() and not scene.build.exists()
    for bad in ('two words', 'a/b', '', '.x'):
        with pytest.raises(SceneError):
            files.rename(new, bad)


def test_a_project_is_renamed(scene):
    new = files.rename(scene.project_dir, 'series')
    assert load(new / 'scenes' / 'ep1').project_dir == new and files.project_of(new / 'scenes' / 'ep1' / 'shots') == new


def test_added_files_are_never_written_over(scene, tmp_path):
    (tmp_path / 'ada_shot.png').write_bytes(b'new')
    (tmp_path / 'hum.wav').write_bytes(b'new')
    ep = scene.path.parent
    got = files.add([tmp_path / 'ada_shot.png', tmp_path / 'hum.wav', tmp_path / 'gone'], ep)
    assert got == [ep / 'shots' / 'ada_shot-2.png', ep / 'hum.wav']
    assert files.copy(ep / 'hum.wav') == ep / 'hum-2.wav'


def test_what_the_program_looks_for_stays(scene):
    ep, project = scene.path.parent, scene.project_dir
    for p in (project / 'global' / 'shots', project / 'global', ep / 'shots', ep / 'lines' / 'x.wav', ep / 'render' / 'ep1.mp4', project / 'global' / 'voices' / 'ada', project / 'global' / 'voices' / 'ada' / 'calm.wav', project / 'global' / 'cards' / 'title.mp4'):
        assert files.fixed(p), p
    for p in (project, ep, ep / 'shots' / 'ada_shot.png', ep / 'render' / 'still.png', project / 'art' / 'x.png'):
        assert not files.fixed(p), p
