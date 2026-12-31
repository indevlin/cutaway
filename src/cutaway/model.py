'''Reading project.yaml and scene.yaml. docs/scenes.md describes both files.

Places in a picture are percentages: [50, 50] is the middle, whatever its size.
Times are seconds.
'''

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional

import yaml

from . import config, targets
from .layout import found, named, place
from .identity import SLUG
from .styles import TIMING

#: A look that is none: the character as it is.
PLAIN = 'plain'
IMAGES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


class SceneError(ValueError):
    pass


@dataclass
class Person:
    id: str
    name: str
    color: str = '#ffffff'
    #: 'seen' or 'hidden': a face that should be moving while it talks holds the screen for less time.
    face: str = 'seen'
    filter: str = ''
    scratch: str = 'en-us'


@dataclass
class Cutout:
    '''A subject lifted off its background, so the two can move apart.'''

    box: tuple[float, float, float, float] = (0, 0, 100, 100)
    mask: str = ''
    move: tuple[float, float, float] = (-0.35, 0.0, 0.010)  # per second: x %, y %, extra zoom
    sway: float = 0.12
    bokeh: float = 0.0


@dataclass
class View:
    '''One framing of one picture.'''

    shot: str
    name: str = ''
    who: tuple[str, ...] = ()
    focus: tuple[float, float] = (50, 50)
    zoom: float = 1.0
    roll: float = 0.0
    move: Any = ''
    amount: float = 1.0
    shake: Optional[float] = None
    loose: bool = False  # may look past the picture's edges
    cutout: Optional[Cutout] = None


def moment(value: Any, where: str) -> Any:
    '''A time as written: seconds, or 'end' and 'end-0.5' for that long before the end.'''
    if value is None or isinstance(value, bool):
        return None if value is None else _bad_moment(value, where)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(' ', '')
    if re.fullmatch(r'end(-\d+(\.\d+)?)?', text):
        return text
    try:
        return float(text)
    except ValueError:
        return _bad_moment(value, where)


def _bad_moment(value: Any, where: str):
    raise SceneError(f'{where}: {value!r} is not a time; use seconds, or end-0.5 for half a second before the end')


@dataclass
class Line:
    who: str
    text: str
    mood: str = ''
    say: str = ''
    at: Any = None
    length: Optional[float] = None
    gap: Optional[float] = None
    take: int = 0
    view: str = ''


@dataclass
class Sound:
    name: str
    at: Any = None
    gain: float = 1.0
    pan: float = 0.0


@dataclass
class Music:
    '''A track under some parts, quieter while anyone speaks.'''

    file: str
    #: the first and last parts it plays under; blank for the first and last of the scene
    start: str = ''
    end: str = ''
    level: float = 0.35
    #: seconds to fade in and out
    fade: float = 2.0
    #: seconds into the track it starts from
    skip: float = 0.0
    #: plays again from the top when it runs out
    loop: bool = True
    #: how far it drops under the voices: 0 not at all, 1 to silence
    duck: float = 0.7


@dataclass
class Over:
    '''Something laid over the picture: a clip, a picture, or one of the built-in effects.'''

    file: str = ''
    effect: str = ''
    #: when it starts, in seconds into the part, or from its end
    at: Any = 0.0
    #: how long: a clip's own length, a flash's half second, or else to the part's end
    length: Any = None
    blend: str = 'normal'
    #: 0 to 1, or [[time, value], ...]
    opacity: Any = 1.0
    #: left, top, width, height in percent; the whole frame when left out
    box: Optional[tuple] = None
    fade: float = 0.0
    loop: bool = False
    #: seconds into the clip it starts from
    skip: float = 0.0
    color: str = ''
    #: how strong an effect is, 0 to 1 or more, or [[time, value], ...]
    amount: Any = 1.0
    #: how fast a clip plays
    speed: float = 1.0


BLENDS = ('normal', 'screen', 'add', 'multiply')


def make_over(data: Any, where: str) -> Over:
    '''One of a part's over: a file name, an effect's name, or a table.'''
    from .overlays import KINDS

    if isinstance(data, str):
        data = {'effect': data} if data in KINDS else {'file': data}
    if not isinstance(data, dict):
        raise SceneError(f'{where}: {data!r} is not a clip, a picture or an effect')
    data = dict(data)
    allowed = ['file', 'effect', 'at', 'for', *(k for k in Over.__dataclass_fields__ if k not in ('file', 'effect', 'at', 'length'))]
    extra = [str(k) for k in data if k not in allowed]
    if extra:
        raise SceneError(f'{where}: unknown {", ".join(extra)}; it takes {", ".join(allowed)}')
    if 'for' in data:
        data['length'] = data.pop('for')
    o = Over(**data)
    if bool(o.file) == bool(o.effect):
        raise SceneError(f'{where}: needs a file or an effect ({", ".join(KINDS)}), not both')
    if o.effect and o.effect not in KINDS:
        raise SceneError(f'{where}: no effect called {o.effect!r}; there is {", ".join(KINDS)}')
    if o.blend not in BLENDS:
        raise SceneError(f'{where}: blend is {", ".join(BLENDS)}')
    if o.box is not None:
        if not isinstance(o.box, (list, tuple)) or len(o.box) != 4:
            raise SceneError(f'{where}: box is [left, top, width, height] in percent')
        o.box = tuple(float(x) for x in o.box)
    o.at = moment(o.at, where) or 0.0
    o.length = moment(o.length, where)
    if o.speed <= 0:
        raise SceneError(f'{where}: speed is more than 0')
    return o


@dataclass
class Beat:
    '''A silent stretch; in a conversation it can cut to a view.'''

    length: float
    view: str = ''


@dataclass
class Part:
    name: str
    index: int = 0
    view: Optional[View] = None
    talk: list[View] = field(default_factory=list)
    card: str = ''
    items: list = field(default_factory=list)  # Line | Sound | Beat, in order
    length: Optional[float] = None
    lead: Optional[float] = None
    tail: Optional[float] = None
    effect: str = ''
    keys: dict[str, list] = field(default_factory=dict)  # blur, double, eyes, dim, light
    into: str = 'cut'
    out: str = 'cut'
    room: Optional[str] = None
    level: Any = None
    muffle: Any = None
    establish: bool = True
    over: list[Over] = field(default_factory=list)

    @property
    def lines(self) -> list[Line]:
        return [i for i in self.items if isinstance(i, Line)]


@dataclass
class Scene:
    path: Path
    project_path: Path
    title: str
    number: int
    #: project.yaml, with the scene's own cards, look, pace, sound, fonts and pronounce laid over it.
    settings: dict
    cast: dict[str, Person]
    views: dict[str, View]
    parts: list[Part]
    size: tuple[int, int] = (1920, 1080)
    fps: int = 30
    captions: str = 'burn'
    target: Optional[targets.Target] = None
    targets: dict[str, targets.Target] = field(default_factory=dict)
    description: str = ''
    tags: list[str] = field(default_factory=list)
    #: which look each of the project's characters has here; '' for none
    looks: dict[str, str] = field(default_factory=dict)
    #: views as they are written, by name
    written: dict[str, Any] = field(default_factory=dict)
    music: list[Music] = field(default_factory=list)

    @property
    def id(self) -> str:
        return self.path.parent.name

    @property
    def project_dir(self) -> Path:
        return self.project_path.parent

    @property
    def main(self) -> bool:
        '''Whether this is the scene's first version, whose files have its plain name.'''
        return self.target is None or self.target.name == next(iter(self.targets), '')

    @property
    def shape(self) -> str:
        return self.target.shape if self.target else 'wide'

    @property
    def stem(self) -> str:
        return self.id if self.main else f'{self.id}-{self.target.name}'

    @property
    def build(self) -> Path:
        base = config.cache() / self.project_dir.name / self.id
        return base if self.main else base / self.target.name

    @property
    def cutouts(self) -> Path:
        return config.cache() / self.project_dir.name / 'cutouts'

    @property
    def finished(self) -> Path:
        return self.path.parent / 'render'

    @property
    def takes(self) -> Path:
        '''The scene's spoken lines.'''
        return self.path.parent / 'lines'

    @property
    def shots(self) -> list[Path]:
        '''Where pictures are: the scene's own, the project's, then its characters'.'''
        own = [place(self.project_dir, 'characters') / who for who in self.looks]
        theirs = [p for d in own for p in ([d / 'looks' / self.looks[d.name]] if self.looks[d.name] else []) + [d / 'shots']]
        return [self.path.parent / 'shots', place(self.project_dir, 'shots'), *theirs]

    def frozen(self, card: str) -> Optional[Path]:
        '''The finished clip of a card that has been frozen.'''
        note = frozen_note(self.project_dir, card)
        w, h = note.get('size', self.size) if note else (0, 1)
        return place(self.project_dir, 'cards') / f'{card}.mp4' if note and abs(w / h - self.size[0] / self.size[1]) < 0.01 else None

    def voice(self, name: str) -> Path:
        return voice_folder(self.project_dir, name)

    def sound(self, name: str) -> Optional[Path]:
        '''An audio file named in either yaml, or None.'''
        return found(self.project_dir, self.path.parent, 'sounds', str(name))

    def clip(self, name: str) -> Optional[Path]:
        '''A clip or picture to lay over a shot, or None.'''
        return found(self.project_dir, self.path.parent, 'clips', str(name))

    def option(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.settings
        for step in dotted.split('.'):
            if not isinstance(node, dict) or step not in node:
                return default
            node = node[step]
        return node

    def person(self, who: str) -> Person:
        return self.cast[who]

    def picture(self, tag: str) -> Path:
        '''A view's shot: part of a name, or a path in the project.'''
        if '/' in tag and (there := named(self.project_dir, tag)):
            return there
        return find_shot(self.shots, tag)

    def mask(self, name: str) -> Path:
        own = self.path.parent / name
        return own if own.is_file() else named(self.project_dir, name) or own

    def file(self, name: Any) -> Path:
        '''A file named in either yaml: beside the scene, else in the project.'''
        p = Path(str(name)).expanduser()
        if p.is_absolute():
            return p
        own = self.path.parent / p
        return own if own.is_file() else named(self.project_dir, str(p)) or self.project_dir / p


def voice_folder(project: Path, name: str) -> Path:
    '''The project's voice of that name, else the shared one, else where the project's would go.'''
    own, shared = place(project, 'voices') / name, config.shared_voices()
    if not (own / 'voice.yaml').is_file() and shared and (shared / name / 'voice.yaml').is_file():
        return shared / name
    return own


def pictures(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob('*') if p.suffix.lower() in IMAGES) if folder.is_dir() else []


_found: dict[tuple[str, str], Path] = {}


def find_shot(folders: list[Path], tag: str) -> Path:
    '''The one picture whose name is, or contains, ``tag``, in the first folder that has any.'''
    if Path(tag).is_absolute() and Path(tag).is_file():
        return Path(tag)
    key = (str(folders[0]), tag)
    if key in _found and _found[key].is_file():
        return _found[key]
    hits: list[Path] = []
    for folder in folders:
        files = pictures(folder)
        hits = [p for p in files if p.name == tag] or [p for p in files if p.stem == tag] or [p for p in files if tag in p.name]
        if hits:
            break
    if len(hits) != 1:
        what = 'no picture' if not hits else f'{len(hits)} pictures'
        raise SceneError(f'{what} in {" or ".join(map(str, folders))} match {tag!r}' + (': ' + ', '.join(p.name for p in hits[:4]) if hits else ''))
    _found[key] = hits[0]
    return hits[0]


def _known(cls, data: dict, where: str) -> dict:
    extra = set(data) - set(cls.__dataclass_fields__)
    if extra:
        raise SceneError(f'{where}: unknown {", ".join(sorted(map(str, extra)))}; it takes {", ".join(cls.__dataclass_fields__)}')
    return data


def make_view(data: Any, views: dict[str, View], where: str, name: str = '', shape: str = 'wide') -> View:
    '''A view's name, or a mapping; ``like`` starts from a named one. ``tall`` and ``square`` are laid over it in films of that shape.'''
    if isinstance(data, str):
        if data in views:
            return views[data]
        raise SceneError(f'{where}: no view named {data!r}')
    if not isinstance(data, dict):
        raise SceneError(f'{where}: a view is a name or a mapping')
    data = dict(data)
    own = {k: data.pop(k) for k in ('tall', 'square') if k in data}
    if shape in own:
        data.update(own[shape] or {})
    base = {}
    if 'like' in data:
        like = data.pop('like')
        if like not in views:
            raise SceneError(f'{where}: no view named {like!r}')
        base = dict(vars(views[like]))
    if 'cutout' in data and isinstance(data['cutout'], dict):
        c = _known(Cutout, dict(data['cutout']), f'{where} cutout')
        data['cutout'] = Cutout(**{k: tuple(v) if isinstance(v, list) else v for k, v in c.items()})
    elif data.get('cutout') is False:
        data['cutout'] = None
    if isinstance(data.get('who'), str):
        data['who'] = [data['who']]
    for key in ('who', 'focus'):
        if key in data:
            data[key] = tuple(data[key])
    merged = {**base, **_known(View, data, where), 'name': name or base.get('name', '') or where}
    if not merged.get('shot'):
        raise SceneError(f'{where}: a view needs a shot')
    merged['shot'] = str(merged['shot'])
    return View(**merged)


_WHO = re.compile(r'^([A-Za-z*][\w-]*)\s*(?:\(([\w -]+)\))?$')


def make_item(data: Any, cast: dict[str, Person], where: str):
    if not isinstance(data, dict):
        raise SceneError(f'{where}: {data!r} is not a line, pause, cut or sound')
    data = dict(data)
    if 'sound' in data:
        s = data.pop('sound')
        fields = {**(s if isinstance(s, dict) else {'name': str(s)}), **data}
        made = Sound(**_known(Sound, fields, where))
        made.at = moment(made.at, where)
        return made
    if 'cut' in data:
        return Beat(float(data.pop('for', 1.2)), str(data.pop('cut')))
    if 'pause' in data:
        return Beat(float(data.pop('pause')), str(data.pop('view', '')))
    for key in list(data):
        m = _WHO.match(str(key))
        if m and m.group(1) in cast:
            text = str(data.pop(key))
            if 'for' in data:
                data['length'] = data.pop('for')
            fields = _known(Line, {'who': m.group(1), 'text': text, 'mood': (m.group(2) or '').strip(), **data}, where)
            made = Line(**fields)
            made.at = moment(made.at, where)
            return made
    raise SceneError(f'{where}: nobody in the cast is called {", ".join(map(str, data))}')


KEYED = ('blur', 'double', 'eyes', 'dim', 'light')


def make_part(data: dict, n: int, ep_views: dict[str, View], cast: dict[str, Person], shape: str = 'wide') -> Part:
    data = dict(data)
    name = str(data.pop('name', f'part-{n + 1}'))
    where = f'part {name!r}'
    part = Part(name=name, index=n)
    kinds = [k for k in ('view', 'talk', 'card') if k in data]
    if len(kinds) != 1:
        raise SceneError(f'{where}: needs one of view, talk or card')
    if 'view' in data:
        part.view = make_view(data.pop('view'), ep_views, where, shape=shape)
    elif 'talk' in data:
        talk = data.pop('talk')
        part.talk = [make_view(v, ep_views, f'{where} view {i + 1}', shape=shape) for i, v in enumerate(talk if isinstance(talk, list) else [talk])]
        if not part.talk:
            raise SceneError(f'{where}: talk needs at least one view')
    else:
        part.card = str(data.pop('card'))
    for key in ('move', 'amount', 'shake'):
        if key in data and part.view:
            part.view = make_view({'like': '_', key: data.pop(key)}, {'_': part.view}, where)
    for i, item in enumerate(data.pop('lines', []) or []):
        made = make_item(item, cast, f'{where} line {i + 1}')
        part.items.append(made)
    for i, item in enumerate(data.pop('sounds', []) or []):
        part.items.append(make_item({'sound': item} if not (isinstance(item, dict) and 'sound' in item) else item, cast, f'{where} sound {i + 1}'))
    over = data.pop('over', None)
    part.over = [make_over(o, f'{where} over {i + 1}') for i, o in enumerate(over if isinstance(over, list) else [over] if over else [])]
    for key in KEYED:
        if key in data:
            value = data.pop(key)
            part.keys[key] = value if isinstance(value, list) else [[0, value]]
    rest = {'for': 'length', 'in': 'into'}
    for key, value in data.items():
        attr = rest.get(key, key)
        if attr not in ('length', 'lead', 'tail', 'effect', 'into', 'out', 'room', 'level', 'muffle', 'establish'):
            raise SceneError(f'{where}: unknown {key}')
        setattr(part, attr, value)
    return part


def read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        mark = getattr(exc, 'problem_mark', None)
        where = f' line {mark.line + 1}' if mark else ''
        raise SceneError(f'{path}{where}: {getattr(exc, "problem", exc)}. Dialogue with : # ? or quotes in it needs "quotes" around it') from exc
    return data or {}


LAID_OVER = ('cards', 'palette', 'look', 'pace', 'sound', 'fonts', 'pronounce')


def overlay(under: Any, over: Any) -> Any:
    if not isinstance(under, dict) or not isinstance(over, dict):
        return over
    if over.get('style', under.get('style')) != under.get('style'):
        return over  # another style's settings would not fit
    return {**under, **{k: overlay(under.get(k), v) for k, v in over.items()}}


def card_part(item: Any, cards: dict, project: Path) -> Any:
    '''A card's name alone is a part; its length and sounds come from the card.'''
    if isinstance(item, str):
        item = {'name': f'{item}-card', 'card': item}
    name = item.get('card') if isinstance(item, dict) else None
    if name is None or name == 'black':
        return item
    if name not in cards:
        raise SceneError(f'no card called {name!r}; project.yaml cards has {", ".join(cards) or "none"}')
    spec = frozen_note(project, name).get('card') or cards[name] or {}
    return {'for': 4, 'room': 'none', **{k: spec[k] for k in TIMING if k in spec}, **item}


def frozen_note(project: Path, name: str) -> dict:
    '''What a frozen card was when it was frozen; empty when it isn't.'''
    clip, note = place(project, 'cards') / f'{name}.mp4', place(project, 'cards') / f'{name}.json'
    return json.loads(note.read_text(encoding='utf-8')) if clip.is_file() and note.is_file() else {}


def wanted(part: Any, target: str, known: dict) -> bool:
    '''only: and except: name the targets a part is in, or is left out of.'''
    if not isinstance(part, dict):
        return True
    for key, rule in (('only', lambda names: target in names), ('except', lambda names: target not in names)):
        names = part.get(key)
        if names:
            names = [names] if isinstance(names, str) else [str(n) for n in names]
            for n in names:
                if n not in known and n not in targets.BUILT_IN:
                    raise SceneError(f'part {part.get("name", "")!r}: {key} names {n!r}, which is not a target')
            if not rule(names):
                return False
    return True


def make_parts(data: list, views: dict[str, View], cast: dict[str, Person], cards: dict, project: Path, target: Optional[targets.Target] = None, known: Optional[dict] = None) -> list[Part]:
    kept = [p for p in data if wanted(p, target.name if target else '', known or {})]
    kept = [{k: v for k, v in p.items() if k not in ('only', 'except')} if isinstance(p, dict) else p for p in kept]
    if not kept:
        raise SceneError(f'nothing is left for {target.name if target else "it"}: every part is only for other targets')
    parts = [make_part(card_part(p, cards, project), n, views, cast, target.shape if target else 'wide') for n, p in enumerate(kept)]
    names = [p.name for p in parts]
    twice = {n for n in names if names.count(n) > 1}
    if twice:
        raise SceneError(f'two parts are called {", ".join(sorted(twice))}')
    return parts


def load(where: Path, target: str = '') -> Scene:
    '''Opens a scene's folder, or its scene.yaml, as one of its targets.'''
    where = Path(where).expanduser().resolve()
    path = where / 'scene.yaml' if where.is_dir() else where
    if not path.is_file():
        raise SceneError(f'{path} not found')
    project_path = path.parent.parent.parent / 'project.yaml'
    if path.parent.parent.name != 'scenes' or not project_path.is_file():
        raise SceneError(f'{path.parent} is not in a project: that is PROJECT/project.yaml and PROJECT/scenes/SCENE/scene.yaml')
    return assemble(path, project_path, read_yaml(project_path), read_yaml(path), target)


def pick(project: dict, data: dict, name: str) -> tuple[Optional[targets.Target], dict[str, targets.Target]]:
    '''The target asked for, else the first, with all of them. A scene's own list replaces the project's.'''
    given = data['targets'] if 'targets' in data else data.get('target', project.get('targets', project.get('target')))
    try:
        found = targets.read(given)
        if name and name not in found:
            found = {**found, name: targets.make(name, None)}
            if not given:
                found = {'web': targets.make('web', {'size': data.get('size', project.get('size', (1920, 1080)))}), **found}
    except targets.TargetError as exc:
        raise SceneError(str(exc)) from exc
    return found.get(name) or next(iter(found.values()), None), found


def settled(view: View, scene: Path, project: Path, people: list, looks: dict[str, str], own: bool) -> View:
    '''A view with its picture found among its characters' own. One of the same name in the scene's shots is used instead.'''
    if '/' in view.shot or Path(view.shot).is_absolute() or not people:
        return view
    if not own:
        for folder in (scene / 'shots', place(project, 'shots')):
            if any(view.shot in p.name for p in pictures(folder)):
                return view
    for c in people:
        try:
            found = find_shot(c.folders(looks[c.id]), view.shot)
        except SceneError:
            continue
        instead = next((p for p in pictures(scene / 'shots') if p.stem == found.stem), None)
        shot = instead.name if instead and own else found.relative_to(project).as_posix()
        cut = view.cutout
        if own and cut:
            look = looks[c.id]
            said = (c.looks.get(look, {}).get('views') or {}).get(view.name.removeprefix(f'{c.id}-')) or {}
            # a cut-out fits one picture, so another outfit's needs its own
            if look and found.parent == c.folder / 'looks' / look and 'cutout' not in said:
                cut = None
            elif cut.mask and (c.folder / cut.mask).is_file():
                cut = replace(cut, mask=(c.folder / cut.mask).relative_to(project).as_posix())
        return replace(view, shot=shot, cutout=cut)
    return view


def assemble(path: Path, project_path: Path, project: dict, data: dict, target: str = '') -> Scene:
    '''A scene from what its files say. path need not exist.'''
    made_for, known = pick(project, data, target)
    from . import characters

    folder, number, cast, looks = project_path.parent, int(data.get('number', 0)), {}, {}
    known_here, entries = characters.everyone(folder), {}
    for source in (project.get('cast') or {}, data.get('cast') or {}):
        for key, value in source.items():
            entries[str(key)] = {**entries.get(str(key), {}), **(value or {})}
    for who, c in known_here.items():
        looks[who] = c.look_at(number, entries.get(who, {}).get('look'))
        entries[who] = {**c.dressed(looks[who]), **entries.get(who, {})}
    for key, value in entries.items():
        if value.get('look') and key not in known_here:
            raise SceneError(f'{key} has no looks: that takes characters/{key}/character.yaml')
        value = {k: v for k, v in value.items() if k in Person.__dataclass_fields__}
        cast[str(key)] = Person(**{'id': str(key), 'name': str(key).capitalize(), **value})
    cast.setdefault('*', Person(id='*', name='', color='#c9d3d1', filter='tannoy'))
    views: dict[str, View] = {}
    written: dict[str, Any] = {}
    theirs = [(characters.raw_views(c, looks[who]), f'{who} {characters.FILE}') for who, c in known_here.items()]
    for source, origin in (*theirs, (project.get('views'), project_path.name), (data.get('views'), path.name)):
        for key, value in (source or {}).items():
            written[str(key)] = value
            if made_for and isinstance(value, dict):
                value = {**value, **(made_for.views.get(key) or {})}
            view = make_view(value, views, f'{origin} view {key!r}', str(key), made_for.shape if made_for else 'wide')
            mine = next((c for who, c in known_here.items() if origin == f'{who} {characters.FILE}'), None)
            views[str(key)] = settled(view, path.parent, folder, [mine] if mine else [known_here[w] for w in view.who if w in known_here], looks, bool(mine))
    for v in views.values():
        for who in v.who:
            if who not in cast:
                raise SceneError(f'view {v.name!r}: nobody in the cast is called {who!r}')
    own = list(data.get('parts') or [])
    if not own:
        raise SceneError(f'{path}: no parts')
    # opening and closing come from the project, unless the scene has its own; false leaves them out
    around = [data.get(k, project.get(k)) or [] for k in ('opening', 'closing')]
    settings = overlay(project, {k: data[k] for k in LAID_OVER if data.get(k)})
    for name in data.get('cards') or {}:
        if frozen_note(project_path.parent, str(name)):
            raise SceneError(f'{path}: the {name} card is frozen, so a scene cannot change it; take it out of cards, or {SLUG} card thaw {name}')
    if made_for and made_for.look:
        settings = {**settings, 'look': {**(settings.get('look') or {}), **made_for.look}}
    parts = make_parts([*around[0], *own, *around[1]], views, cast, settings.get('cards') or {}, project_path.parent, made_for, known)
    music = make_music(data.get('music'), parts, path.name)
    captions = made_for.captions if made_for and made_for.captions else data.get('captions', project.get('captions', 'burn'))
    captions = {False: 'none', True: 'burn'}.get(captions, captions)
    if captions not in ('burn', 'file', 'none'):
        raise SceneError('captions is burn, file or none')
    return Scene(
        path=path, project_path=project_path, title=str(data.get('title', path.parent.name)), number=number, looks=looks, written=written,
        settings=settings, cast=cast, views=views, parts=parts,
        size=made_for.size if made_for else tuple(data.get('size', project.get('size', (1920, 1080)))),
        fps=int((made_for.fps if made_for else 0) or data.get('fps', project.get('fps', 30))), captions=captions,
        target=made_for, targets=known, description=str(data.get('description') or ''), tags=[str(t) for t in data.get('tags') or []], music=music)


def make_music(data: Any, parts: list[Part], where: str) -> list[Music]:
    '''music: one track or a list; a track is a file name, or a table.'''
    out = []
    names = [p.name for p in parts]
    for n, item in enumerate(data if isinstance(data, list) else [data] if data else []):
        here = f'{where} music {n + 1}'
        m = Music(**_known(Music, {'file': item} if isinstance(item, str) else dict(item or {}), here))
        if not m.file:
            raise SceneError(f'{here}: no file')
        for key in ('start', 'end'):
            if getattr(m, key) and getattr(m, key) not in names:
                raise SceneError(f'{here}: {key} is {getattr(m, key)!r}, and no part has that name')
        if m.start and m.end and names.index(m.end) < names.index(m.start):
            raise SceneError(f'{here}: it ends at {m.end!r}, before it starts at {m.start!r}')
        out.append(m)
    return out
