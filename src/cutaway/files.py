'''Renaming, moving and adding a project's files, with what its YAML says about them kept right.'''

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Optional

import yaml

from . import config, publish
from .edit import flow
from .layout import HOME, named, place, section
from .model import IMAGES, SceneError, find_shot

#: A folder's own file is shown as the folder.
OWN = {'project.yaml', 'scene.yaml'}


def scene_of(path: Path) -> Optional[Path]:
    '''The scene's folder a path is in, or is.'''
    return next((p for p in (path, *path.parents) if p.parent.name == 'scenes' and (p.parent.parent / 'project.yaml').is_file()), None)


def project_of(path: Path) -> Optional[Path]:
    return next((p for p in (path, *path.parents) if (p / 'project.yaml').is_file()), None)


def listed(folder: Path) -> list[Path]:
    '''What is in a folder, folders first, without what the program keeps for itself.'''
    if not folder.is_dir():
        return []
    found = [p for p in folder.iterdir() if not p.name.startswith(('.', 'part-')) and p.name not in OWN and p.name != 'cutaway.json']
    return sorted(found, key=lambda p: (not p.is_dir(), natural(p.name)))


def natural(name: str) -> list:
    return [(0, int(x), '') if x.isdigit() else (1, 0, x.lower()) for x in re.split(r'(\d+)', name) if x]


def title_of(scene: Path) -> str:
    try:
        m = re.search(r'^title:[ \t]*(.*)$', (scene / 'scene.yaml').read_text(encoding='utf-8'), re.M)
        return str(yaml.safe_load(m[1]) or '') if m else ''
    except (OSError, ValueError, yaml.YAMLError):
        return ''


def good_name(name: str, scene: bool = False) -> str:
    name = name.strip()
    if not name or name.startswith('.') or re.search(r'[/\\:*?"<>|\n]', name) or (scene and re.search(r'\s', name)):
        raise SceneError(f'{name!r} cannot be a name here' + ('; a scene and a project have no spaces' if scene else ''))
    return name


def free(path: Path) -> Path:
    '''path, or the first of path-2, path-3 that nothing has.'''
    n, out = 2, path
    while out.exists():
        out, n = path.with_name(f'{path.stem}-{n}{path.suffix}'), n + 1
    return out


# ── what names a file ────────────────────────────────────────────────────────────────


@dataclass
class Mention:
    start: int
    stop: int
    value: str
    shot: bool  # a picture by part of its name, else a path
    trail: tuple[str, ...] = ()  # the keys it is under


def mentions(text: str) -> Iterator[Mention]:
    '''Every plain value that may name a file.'''

    def walk(node, trail: tuple[str, ...]):
        key = trail[-1] if trail else ''
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                name = k.value if isinstance(k, yaml.ScalarNode) else ''
                if key == 'images' and name:
                    yield Mention(k.start_mark.index, k.end_mark.index, name, False, trail)
                yield from walk(v, (*trail, name))
        elif isinstance(node, yaml.SequenceNode):
            for v in node.value:
                yield from walk(v, trail)
        elif isinstance(node, yaml.ScalarNode) and node.style not in ('|', '>') and '\n' not in node.value:
            yield Mention(node.start_mark.index, node.end_mark.index, node.value, key == 'shot', trail)

    try:
        root = yaml.compose(text)
    except yaml.YAMLError as exc:
        raise SceneError(f'a file there cannot be read: {exc}') from exc
    yield from walk(root, ()) if root else ()


def documents(project: Path) -> list[Path]:
    return [p for p in (project / 'project.yaml', *sorted(project.glob('scenes/*/scene.yaml')), *sorted(place(project, 'templates').glob('*/scene.yaml')), *sorted(place(project, 'characters').glob('*/character.yaml'))) if p.is_file()]


def _places(doc: Path, project: Path, trail: tuple[str, ...] = ()) -> list[Path]:
    if doc.name == 'character.yaml':
        look = [doc.parent / 'looks' / trail[1]] if len(trail) > 1 and trail[0] == 'looks' else []
        return [*look, doc.parent / 'shots']
    shared = [place(project, 'shots'), *_theirs(project)]
    return shared if doc.name == 'project.yaml' else [doc.parent / 'shots', *shared]


def _theirs(project: Path) -> list[Path]:
    '''Folders of the characters' pictures.'''
    people = place(project, 'characters')
    return [p for p in sorted(people.glob('*/shots')) + sorted(people.glob('*/looks/*')) if p.is_dir()]


def _means(doc: Path, project: Path, m: Mention) -> Optional[Path]:
    '''The file a value names, if it is one.'''
    under = _places(doc, project, m.trail)
    if m.shot and '/' in m.value:
        return named(project, m.value)
    if m.shot:
        try:
            return find_shot(under, m.value)
        except SceneError:
            return None
    if not m.value or len(m.value) > 250 or '://' in m.value:
        return None
    for base in (doc.parent, project, doc.parent / 'render'):
        p = base / m.value
        if p.is_file() and (Path(m.value).suffix or m.value == p.name):
            return p
    return named(project, m.value) if '/' in m.value and Path(m.value).suffix else None


def uses(path: Path) -> list[str]:
    '''Which files name this one, as 'ds0001' or 'project.yaml'.'''
    project, scene = project_of(path), scene_of(path)
    out = [scene.name] if scene and path.parent == scene / 'shots' and _stands_in(path, project) else []
    for doc in documents(project) if project else []:
        seen = [_means(doc, project, m) for m in mentions(doc.read_text(encoding='utf-8'))]
        if any(p and (p == path or path in p.parents) for p in seen):
            out.append('project.yaml' if doc.name == 'project.yaml' else doc.parent.name)
    return list(dict.fromkeys(out))


def _stands_in(path: Path, project: Path) -> bool:
    '''Whether a scene's picture has the name of a character's, which it is used instead of.'''
    return any(p.stem == path.stem for d in _theirs(project) for p in d.iterdir())


# ── renaming and moving ──────────────────────────────────────────────────────────────


def relocate(old: Path, new: Path) -> list[Path]:
    '''Renames or moves a file or folder of a project, and changes the YAML that names it. Returns the files changed.'''
    project = project_of(old)
    if project is None or project not in new.parents:
        raise SceneError(f'{old.name} can only move inside its own project')
    if new == old:
        return []
    if old in new.parents:
        raise SceneError('a folder cannot go inside itself')
    if new.exists() and not (new.name.lower() == old.name.lower() and new.samefile(old)):
        raise SceneError(f'{new.parent.name} already has {new.name}')
    before = []
    for doc in documents(project):
        if old in doc.parents:
            continue
        text = doc.read_text(encoding='utf-8')
        before.append((doc, text, [(m, p) for m in mentions(text) if (p := _means(doc, project, m))]))
    new.parent.mkdir(parents=True, exist_ok=True)
    old.rename(new)
    try:
        changes = [(doc, _pointed(doc, project, text, found, old, new)) for doc, text, found in before]
    except SceneError:
        new.rename(old)
        raise
    changed = []
    for (doc, text), (_, was, _) in zip(changes, before):
        if text != was:
            doc.write_text(text, encoding='utf-8')
            changed.append(doc)
    return changed


def _pointed(doc: Path, project: Path, text: str, found: list, old: Path, new: Path) -> str:
    '''The document with each value naming what it named before the move.'''
    for m, was in reversed(found):
        now = new if was == old else new / was.relative_to(old) if old in was.parents else was
        if _means(doc, project, m) == now:
            continue
        if m.shot and '/' in m.value:
            value = now.relative_to(project).as_posix()
            check = Mention(0, 0, value, True, m.trail)
        elif m.shot:
            value = now.name if Path(m.value).suffix.lower() in IMAGES else now.stem
            check = Mention(0, 0, value, True, m.trail)
            if _means(doc, project, check) != now:
                value, check = now.name, Mention(0, 0, now.name, True, m.trail)
        else:
            base = next((b for b in (doc.parent, project) if b in now.parents), project)
            value = now.relative_to(base).as_posix() if '/' in m.value or was.parent in (doc.parent, project) else now.name
            check = Mention(0, 0, value, False, m.trail)
        if _means(doc, project, check) != now:
            where = 'project.yaml' if doc.name == 'project.yaml' else doc.parent.name
            raise SceneError(f'{where} uses {old.name} and could not find it there')
        text = text[: m.start] + flow(value) + text[m.stop :]
    return text


def rename(path: Path, name: str) -> Path:
    '''Gives a file, folder, scene or project another name. A file keeps its ending if none is given.'''
    if scene_of(path) == path:
        return rename_scene(path, name)
    if project_of(path) == path:
        return rename_project(path, name)
    name = good_name(name)
    if path.is_file() and not Path(name).suffix:
        name += path.suffix
    new = path.with_name(name)
    relocate(path, new)
    return new


def move(path: Path, folder: Path) -> Path:
    new = folder / path.name
    relocate(path, new)
    return new


def rename_scene(scene: Path, name: str) -> Path:
    '''Renames a scene's folder, the films named after it, and its cache.'''
    old, name = scene.name, good_name(name, True)
    new = scene.with_name(name)
    if new == scene:
        return scene
    if new.exists():
        raise SceneError(f'there is already a scene called {name}')
    project = project_of(scene)
    scene.rename(new)
    named: dict[str, str] = {}
    for p in sorted((new / 'render').rglob('*')):
        if p.is_file() and re.match(rf'{re.escape(old)}[.-]', p.name):
            q = p.with_name(name + p.name[len(old) :])
            named |= {p.name: q.name, p.relative_to(new / 'render').as_posix(): q.relative_to(new / 'render').as_posix()}
            p.rename(q)
    film = new / 'render' / f'{name}.cutaway.json'
    if film.is_file():
        data = publish.read_json(film)

        def again(x):
            return {k: again(v) for k, v in x.items()} if isinstance(x, dict) else [again(v) for v in x] if isinstance(x, list) else named.get(x, x) if isinstance(x, str) else x

        data = again(data)
        if isinstance(data.get('scene'), dict):
            data['scene']['id'] = name
        publish.write_json(film, data)
    text = (new / 'scene.yaml').read_text(encoding='utf-8')
    for m in reversed(list(mentions(text))):
        if m.value in named:
            text = text[: m.start] + flow(named[m.value]) + text[m.stop :]
    (new / 'scene.yaml').write_text(text, encoding='utf-8')
    _move_cache(config.cache() / project.name / old, config.cache() / project.name / name)
    if (project / 'cutaway.json').is_file():
        publish.index(project)
    return new


def rename_project(project: Path, name: str) -> Path:
    new = project.with_name(good_name(name, True))
    if new == project:
        return project
    if new.exists():
        raise SceneError(f'there is already a project called {new.name}')
    project.rename(new)
    _move_cache(config.cache() / project.name, config.cache() / new.name)
    for film in new.glob('scenes/*/render/*.cutaway.json'):
        data = publish.read_json(film)
        if isinstance(data.get('project'), dict):
            data['project']['id'] = new.name
            publish.write_json(film, data)
    if (new / 'cutaway.json').is_file():
        publish.index(new)
    return new


def _move_cache(old: Path, new: Path) -> None:
    if old.is_dir() and not new.exists():
        new.parent.mkdir(parents=True, exist_ok=True)
        old.rename(new)


# ── adding ───────────────────────────────────────────────────────────────────────────


def home_for(file: Path, folder: Path) -> Path:
    '''Where a file let go on a folder belongs: a scene's or a project's pictures go in its shots.'''
    if file.suffix.lower() not in IMAGES:
        return folder
    project = project_of(folder)
    if project and folder in (project, project / 'scenes', project / 'global'):
        return place(project, 'shots')
    return folder / 'shots' if folder == scene_of(folder) or (folder / 'character.yaml').is_file() else folder


def add(given: list[Path], folder: Path, said: Callable[[str], None] = lambda text: None) -> list[Path]:
    '''Copies files in. One whose name is taken gets a number; nothing is written over.'''
    out = []
    for p in given:
        if not p.exists() or folder == p or p in folder.parents:
            continue
        to = free(home_for(p, folder) / p.name)
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(p, to) if p.is_dir() else shutil.copy2(p, to)
        said(f'added {to.relative_to(project_of(folder) or folder)}')
        out.append(to)
    return out


def copy(path: Path, name: str = '') -> Path:
    '''A copy beside it. A scene's has its pictures and speech, and not its films or addresses.'''
    if scene_of(path) == path:
        new = path.with_name(good_name(name, True))
        if new.exists():
            raise SceneError(f'there is already a scene called {new.name}')
        shutil.copytree(path, new, ignore=lambda folder, names: [n for n in names if Path(folder) == path and n in ('render', 'links.yaml')])
        return new
    new = path.with_name(good_name(name)) if name else free(path)
    if new.exists():
        raise SceneError(f'{new.parent.name} already has {new.name}')
    shutil.copytree(path, new) if path.is_dir() else shutil.copy2(path, new)
    return new


def fixed(path: Path) -> str:
    '''Why a file or folder has to keep its name and place, or nothing.'''
    project, scene = project_of(path), scene_of(path)
    if project is None:
        return 'It is not in a project.'
    if path == project or path == scene:
        return ''
    if section(path):
        return f'Every project has its {path.name} there.'
    if path.name in HOME and path == place(project, path.name):
        return f'Cutaway looks for a project\'s {path.name} there.'
    people, sounds = place(project, 'characters'), place(project, 'voices')
    if path.parent == people and (path / 'character.yaml').is_file():
        return 'Scenes know a character by its folder\'s name.'
    if path.parent.parent == people and path.name in ('character.yaml', 'shots', 'looks'):
        return f'Cutaway looks for a character\'s {path.name} there.'
    if path.parent.name == 'looks' and path.parent.parent.parent == people:
        return 'A look\'s pictures are found by its name in character.yaml.'
    if scene and path.parent == scene and path.name in ('shots', 'lines', 'masks', 'render', 'links.yaml'):
        return f'Cutaway looks for a scene\'s {path.name} there.'
    if scene and (scene / 'lines' in path.parents):
        return 'Speech is found by its file\'s name.'
    if scene and (scene / 'render' in path.parents) and re.match(rf'{re.escape(scene.name)}[.-]', path.name):
        return 'Films and the files with them are named after their scene. Rename the scene instead.'
    if path.parent == sounds:
        return 'A voice is found by its character\'s name in project.yaml.'
    if path.parent.parent == sounds:
        return 'A voice\'s clips are found by their mood\'s name.'
    if place(project, 'cards') in path.parents:
        return 'A frozen card is found by the card\'s name.'
    return ''


def size(path: Path) -> str:
    n = path.stat().st_size
    return f'{n} bytes' if n < 1000 else f'{n / 1000:.0f} kB' if n < 1e6 else f'{n / 1e6:.1f} MB' if n < 1e9 else f'{n / 1e9:.2f} GB'


def below(folder: Path) -> int:
    return sum(len(names) for _, _, names in os.walk(folder))


__all__ = ['add', 'below', 'copy', 'fixed', 'free', 'listed', 'move', 'project_of', 'relocate', 'rename', 'scene_of', 'size', 'title_of', 'uses']
