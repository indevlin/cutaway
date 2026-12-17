'''Characters that belong to a project, for any of its scenes. docs/characters.md describes them.

    PROJECT/global/characters/nyah/character.yaml    who she is, and views of her
    PROJECT/global/characters/nyah/shots/            her pictures
    PROJECT/global/characters/nyah/looks/NAME/       pictures of her in another outfit

A character's view called close is nyah-close in a scene. A look is laid over the character from
the scene numbered in its from, or in a scene whose cast asks for it.
'''

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from .edit import block, flow
from .layout import named, place
from .model import PLAIN, SceneError, find_shot, overlay, read_yaml

FILE = 'character.yaml'
#: What a look can change, and everything character.yaml can say.
ABOUT = ('name', 'color', 'face', 'filter', 'scratch', 'role', 'about', 'portrait', 'views')
KEYS = (*ABOUT, 'listed', 'look', 'looks')


@dataclass
class Character:
    folder: Path
    data: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def path(self) -> Path:
        return self.folder / FILE

    @property
    def looks(self) -> dict[str, dict]:
        return {str(k): v or {} for k, v in (self.data.get('looks') or {}).items()}

    def look_at(self, number: int, asked: Any = None) -> str:
        '''The look in a scene: the one it asks for, else the latest to have started, else the usual one.'''
        if asked is not None:
            name = '' if asked is False or asked == PLAIN else str(asked)
        else:
            begun = [(v['from'], k) for k, v in self.looks.items() if v.get('from') is not None and v['from'] <= number]
            name = max(begun, key=lambda x: x[0])[1] if begun else str(self.data.get('look') or '')
        if name and name not in self.looks:
            raise SceneError(f'{self.id} has no look called {name!r}; there is {", ".join(self.looks) or "none"}, and {PLAIN} for none')
        return name

    def dressed(self, look: str) -> dict:
        '''The character with a look laid over it.'''
        base = {k: v for k, v in self.data.items() if k in ABOUT or k == 'listed'}
        return overlay(base, {k: v for k, v in self.looks[look].items() if k != 'from'}) if look else base

    def folders(self, look: str) -> list[Path]:
        '''Where pictures are, the look's first.'''
        return [*([self.folder / 'looks' / look] if look else []), self.folder / 'shots']


def read(folder: Path) -> Character:
    path = folder / FILE
    data = read_yaml(path)
    if not isinstance(data, dict):
        raise SceneError(f'{path}: expected KEY: VALUE lines')
    who = Character(folder, data)
    for given, allowed, where in ((data, KEYS, path), *((v, (*ABOUT, 'from'), f'{path} look {k!r}') for k, v in who.looks.items())):
        extra = [str(k) for k in given if k not in allowed]
        if extra:
            raise SceneError(f'{where}: unknown {", ".join(extra)}; it takes {", ".join(allowed)}')
    for name, look in who.looks.items():
        if name == PLAIN or not isinstance(look.get('from', 0), int):
            raise SceneError(f'{path} look {name!r}: ' + (f'{PLAIN} means no look' if name == PLAIN else 'from is the number of a scene'))
    return who


def everyone(project: Path) -> dict[str, Character]:
    return {p.parent.name: read(p.parent) for p in sorted(place(project, 'characters').glob(f'*/{FILE}'))}


def raw_views(who: Character, look: str) -> dict[str, dict]:
    '''The character's views as a scene names them, with who filled in.'''
    views = who.dressed(look).get('views') or {}
    out = {}
    for name, spec in views.items():
        spec = dict(spec or {})
        if 'like' in spec and spec['like'] in views:
            spec['like'] = f'{who.id}-{spec["like"]}'
        elif 'like' not in spec:
            spec.setdefault('who', who.id)
        out[f'{who.id}-{name}'] = spec
    return out


def cast(project: Path, settings: dict, number: int) -> list[dict]:
    '''The cast as other programs read it: without anyone who has listed: false.'''
    found, given = everyone(project), settings.get('cast') or {}
    out = []
    for who in dict.fromkeys([*found, *map(str, given)]):
        own = given.get(who) or {}
        p, beside = own, None
        if who in found:
            c = found[who]
            p = {**c.dressed(c.look_at(number, own.get('look'))), **own}
            beside = c.folder
        if p.get('listed') is False:
            continue
        person = {'id': who, 'name': str(p.get('name') or who.capitalize())}
        person.update({k: str(p[k]) for k in ('role', 'about') if p.get(k)})
        if p.get('portrait'):
            portrait = str(p['portrait'])
            picture = beside / portrait if beside and (beside / portrait).is_file() else named(project, portrait)
            if picture is None:
                raise SceneError(f'the portrait of {who}, {portrait}, is not there')
            person['portrait'] = picture.resolve().relative_to(project.resolve()).as_posix() if project.resolve() in picture.resolve().parents else str(picture)
        out.append(person)
    return out


# ── making them ──────────────────────────────────────────────────────────────────────


def written(data: dict) -> str:
    '''character.yaml, with one view to a line.'''
    out = []
    for key, value in data.items():
        if key == 'views' and value:
            out.append('views:\n' + ''.join(f'  {k}: {flow(v)}\n' for k, v in value.items()))
        else:
            out.append(yaml.safe_dump({key: value}, sort_keys=False, allow_unicode=True, width=100))
    return ''.join(out)


def _whole(name: str, views: dict, seen: tuple = ()) -> dict:
    '''A view with whatever it is like filled in.'''
    spec = dict(views.get(name) or {})
    like = spec.pop('like', None)
    if like is None:
        return spec
    if like in seen or like not in views:
        raise SceneError(f'view {name!r}: no view named {like!r}')
    return {**_whole(like, views, (*seen, name)), **spec}


def gather(scene: Path, who: str) -> tuple[dict, dict[str, Path], dict[str, Path]]:
    '''The views a scene has of one person alone, with the pictures and masks they use.'''
    project = scene.parent.parent
    views = read_yaml(scene / 'scene.yaml').get('views') or {}
    out, shots, masks = {}, {}, {}
    for name in views:
        spec = _whole(str(name), views)
        seen = spec.pop('who', None)
        if seen not in (who, [who]):
            continue
        picture = find_shot([scene / 'shots', place(project, 'shots')], str(spec.get('shot')))
        shots[picture.name] = picture
        spec['shot'] = picture.stem
        cut = spec.get('cutout')
        if isinstance(cut, dict) and cut.get('mask'):
            mask = scene / str(cut['mask'])
            masks[mask.name] = mask
            spec['cutout'] = {**cut, 'mask': f'masks/{mask.name}'}
        out[str(name).removeprefix(f'{who}-')] = spec
    return out, shots, masks


def _bring(found: dict[str, Path], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, path in found.items():
        if not path.is_file():
            raise SceneError(f'{path} not found')
        if not (folder / name).exists():
            shutil.copy2(path, folder / name)


def without(text: str, who: str) -> str:
    '''project.yaml with one person's entry taken out of cast.'''
    before = yaml.safe_load(text) or {}
    at = block(text, 'cast')
    there = block(text, who, 2, text.find('\n', at[0]) + 1, at[1]) if at else None
    if there:
        kept = text[there[0] : there[1]]
        tail = kept[len(kept.rstrip()) :].removeprefix('\n')
        text = text[: there[0]] + tail + text[there[1] :]
    people = {k: v for k, v in (before.get('cast') or {}).items() if k != who}
    if not there or (yaml.safe_load(text) or {}) != {**before, 'cast': people or None}:
        raise SceneError(f'project.yaml is laid out in a way this cannot change; move {who} out of cast by hand')
    return text


def make(project: Path, who: str, scene: Optional[Path] = None) -> Character:
    '''A character from its entry in project.yaml, if it has one, and a scene's views of it. The scene is left as it is.'''
    folder, settings = place(project, 'characters') / who, project / 'project.yaml'
    if (folder / FILE).exists():
        raise SceneError(f'{who} is already in {folder}')
    text = settings.read_text(encoding='utf-8')
    entry = (read_yaml(settings).get('cast') or {}).get(who)
    if entry is None and scene:
        entry = (read_yaml(scene / 'scene.yaml').get('cast') or {}).get(who)
        after = text
    else:
        after = without(text, who) if entry is not None else text
    data: dict = {'name': who.capitalize(), **{k: v for k, v in (entry or {}).items() if k in KEYS}}
    views, shots, masks = gather(scene, who) if scene else ({}, {}, {})
    _bring(shots, folder / 'shots')
    if masks:
        _bring(masks, folder / 'masks')
    data['views'] = views
    (folder / FILE).write_text(written(data), encoding='utf-8')
    if after != text:
        settings.write_text(after, encoding='utf-8')
    return read(folder)


def put_look(text: str, name: str, spec: dict) -> str:
    '''character.yaml with one more look.'''
    before = yaml.safe_load(text) or {}
    lines = f'  {name}: {{}}\n' if not spec else f'  {name}:\n' + ''.join('    views:\n' + ''.join(f'      {n}: {flow(v)}\n' for n, v in value.items()) if key == 'views' else f'    {key}: {flow(value)}\n' for key, value in spec.items())
    at = block(text, 'looks')
    if at is None or not before.get('looks'):
        if at:
            text = text[: at[0]] + text[at[1] :]
        new = text.rstrip('\n') + f'\n\nlooks:\n{lines}'
    else:
        n = at[0] + len(text[at[0] : at[1]].rstrip())
        new = text[:n] + '\n' + lines + text[n:].removeprefix('\n')
    want = {**before, 'looks': {**(before.get('looks') or {}), name: spec}}
    if yaml.safe_load(new) != want:
        raise SceneError(f'{FILE} is laid out in a way this cannot change; add the look by hand')
    return new


def add_look(who: Character, name: str, start: Optional[int] = None, scene: Optional[Path] = None) -> Path:
    '''Another look, with a scene's views of it if one is given.'''
    if name in who.looks:
        raise SceneError(f'{who.id} already has a look called {name}')
    spec: dict = {} if start is None else {'from': start}
    views, shots, masks = gather(scene, who.id) if scene else ({}, {}, {})
    if views:
        spec['views'] = views
    text = put_look(who.path.read_text(encoding='utf-8'), name, spec)
    folder = who.folder / 'looks' / name
    _bring(shots, folder)
    if masks:
        _bring(masks, who.folder / 'masks')
    who.path.write_text(text, encoding='utf-8')
    return folder


__all__ = ['Character', 'add_look', 'cast', 'everyone', 'make', 'raw_views', 'read']
