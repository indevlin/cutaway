'''Reading series.yaml and episode.yaml. docs/episodes.md describes both files.

Places in a picture are percentages: [50, 50] is the middle, whatever its size.
Times are seconds.
'''

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from . import config
from .identity import SLUG

IMAGES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


class EpisodeError(ValueError):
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


@dataclass
class Line:
    who: str
    text: str
    mood: str = ''
    say: str = ''
    at: Optional[float] = None
    length: Optional[float] = None
    gap: Optional[float] = None
    take: int = 0
    view: str = ''


@dataclass
class Sound:
    name: str
    at: Optional[float] = None
    gain: float = 1.0
    pan: float = 0.0


@dataclass
class Beat:
    '''A silent stretch; in a conversation it can cut to a view.'''

    length: float
    view: str = ''


@dataclass
class Scene:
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
    text: list[str] = field(default_factory=list)

    @property
    def lines(self) -> list[Line]:
        return [i for i in self.items if isinstance(i, Line)]


@dataclass
class Episode:
    path: Path
    series_path: Path
    title: str
    number: int
    series: dict
    cast: dict[str, Person]
    views: dict[str, View]
    scenes: list[Scene]
    shots: Optional[Path]
    size: tuple[int, int] = (1920, 1080)
    fps: int = 30
    captions: str = 'burn'

    @property
    def id(self) -> str:
        return self.path.parent.name

    @property
    def series_dir(self) -> Path:
        return self.series_path.parent

    @property
    def build(self) -> Path:
        return config.output('build', self.series_dir) / self.id

    @property
    def cutouts(self) -> Path:
        return config.output('build', self.series_dir) / 'cutouts'

    @property
    def dist(self) -> Path:
        return config.output('dist', self.series_dir)

    @property
    def voices(self) -> Path:
        return self.series_dir / 'voices'

    @property
    def takes(self) -> Path:
        '''The episode's spoken lines.'''
        return self.path.parent / 'lines'

    def option(self, dotted: str, default: Any = None) -> Any:
        node: Any = self.series
        for part in dotted.split('.'):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def person(self, who: str) -> Person:
        return self.cast[who]

    def pictures(self) -> Path:
        if self.shots is None:
            raise EpisodeError(f'no folder of pictures: {SLUG} config set shots FOLDER')
        return self.shots

    def picture(self, tag: str) -> Path:
        return find_shot(self.pictures(), tag)


_found: dict[tuple[str, str], Path] = {}


def find_shot(folder: Path, tag: str) -> Path:
    '''The one picture whose name is, or contains, ``tag``.'''
    key = (str(folder), tag)
    if key in _found:
        return _found[key]
    direct = folder / tag
    if direct.is_file():
        hits = [direct]
    else:
        files = sorted(p for p in folder.glob('*') if p.suffix.lower() in IMAGES) if folder.is_dir() else []
        hits = [p for p in files if p.stem == tag] or [p for p in files if tag in p.name]
    if len(hits) != 1:
        what = 'no picture' if not hits else f'{len(hits)} pictures'
        raise EpisodeError(f'{what} in {folder} match {tag!r}' + (': ' + ', '.join(p.name for p in hits[:4]) if hits else ''))
    _found[key] = hits[0]
    return hits[0]


def _known(cls, data: dict, where: str) -> dict:
    extra = set(data) - set(cls.__dataclass_fields__)
    if extra:
        raise EpisodeError(f'{where}: unknown {", ".join(sorted(map(str, extra)))}; it takes {", ".join(cls.__dataclass_fields__)}')
    return data


def make_view(data: Any, views: dict[str, View], where: str, name: str = '') -> View:
    '''A view's name, or a mapping; ``like`` starts from a named one.'''
    if isinstance(data, str):
        if data in views:
            return views[data]
        raise EpisodeError(f'{where}: no view named {data!r}')
    if not isinstance(data, dict):
        raise EpisodeError(f'{where}: a view is a name or a mapping')
    data = dict(data)
    base = {}
    if 'like' in data:
        like = data.pop('like')
        if like not in views:
            raise EpisodeError(f'{where}: no view named {like!r}')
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
        raise EpisodeError(f'{where}: a view needs a shot')
    merged['shot'] = str(merged['shot'])
    return View(**merged)


_WHO = re.compile(r'^([A-Za-z*][\w-]*)\s*(?:\(([\w -]+)\))?$')


def make_item(data: Any, cast: dict[str, Person], where: str):
    if not isinstance(data, dict):
        raise EpisodeError(f'{where}: {data!r} is not a line, pause, cut or sound')
    data = dict(data)
    if 'sound' in data:
        s = data.pop('sound')
        fields = {**(s if isinstance(s, dict) else {'name': str(s)}), **data}
        return Sound(**_known(Sound, fields, where))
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
            return Line(**fields)
    raise EpisodeError(f'{where}: nobody in the cast is called {", ".join(map(str, data))}')


KEYED = ('blur', 'double', 'eyes', 'dim', 'light')


def make_scene(data: dict, n: int, ep_views: dict[str, View], cast: dict[str, Person]) -> Scene:
    data = dict(data)
    name = str(data.pop('name', f'scene-{n + 1}'))
    where = f'scene {name!r}'
    scene = Scene(name=name, index=n)
    kinds = [k for k in ('view', 'talk', 'card') if k in data]
    if len(kinds) != 1:
        raise EpisodeError(f'{where}: needs one of view, talk or card')
    if 'view' in data:
        scene.view = make_view(data.pop('view'), ep_views, where)
    elif 'talk' in data:
        talk = data.pop('talk')
        scene.talk = [make_view(v, ep_views, f'{where} view {i + 1}') for i, v in enumerate(talk if isinstance(talk, list) else [talk])]
        if not scene.talk:
            raise EpisodeError(f'{where}: talk needs at least one view')
    else:
        scene.card = str(data.pop('card'))
        if scene.card not in ('black', 'title', 'text'):
            raise EpisodeError(f'{where}: card is black, title or text')
    for key in ('move', 'amount', 'shake'):
        if key in data and scene.view:
            scene.view = make_view({'like': '_', key: data.pop(key)}, {'_': scene.view}, where)
    for i, item in enumerate(data.pop('lines', []) or []):
        made = make_item(item, cast, f'{where} line {i + 1}')
        scene.items.append(made)
    for i, item in enumerate(data.pop('sounds', []) or []):
        scene.items.append(make_item({'sound': item} if not (isinstance(item, dict) and 'sound' in item) else item, cast, f'{where} sound {i + 1}'))
    for key in KEYED:
        if key in data:
            value = data.pop(key)
            scene.keys[key] = value if isinstance(value, list) else [[0, value]]
    if 'text' in data:
        t = data.pop('text')
        scene.text = t if isinstance(t, list) else str(t).strip().splitlines()
    rest = {'for': 'length', 'in': 'into'}
    for key, value in data.items():
        attr = rest.get(key, key)
        if attr not in ('length', 'lead', 'tail', 'effect', 'into', 'out', 'room', 'level', 'muffle', 'establish'):
            raise EpisodeError(f'{where}: unknown {key}')
        setattr(scene, attr, value)
    return scene


def read_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except yaml.YAMLError as exc:
        mark = getattr(exc, 'problem_mark', None)
        where = f' line {mark.line + 1}' if mark else ''
        raise EpisodeError(f'{path}{where}: {getattr(exc, "problem", exc)}. Dialogue with : # ? or quotes in it needs "quotes" around it') from exc
    return data or {}


def find_series(start: Path) -> Optional[Path]:
    for folder in (start, *start.parents):
        if (folder / 'series.yaml').is_file():
            return folder / 'series.yaml'
    return None


def shots_folder(named: Any, project: Path) -> Optional[Path]:
    '''``shots:`` in a file: a folder in the config's shots, or from the project with ./ or ../ in front.'''
    if named is None:
        return config.get('shots')
    named = str(named)
    p = Path(named).expanduser()
    if p.is_absolute():
        return p
    if named.split('/')[0] in ('.', '..'):
        return project / p
    root = config.get('shots')
    return root / p if root else None


def load(where: Path, shots: Optional[Path] = None) -> Episode:
    '''Opens an episode folder or its episode.yaml.'''
    where = Path(where).expanduser().resolve()
    path = where / 'episode.yaml' if where.is_dir() else where
    if not path.is_file():
        raise EpisodeError(f'{path} not found')
    series_path = find_series(path.parent)
    if series_path is None:
        raise EpisodeError(f'no series.yaml in {path.parent} or above it')
    series, data = read_yaml(series_path), read_yaml(path)
    cast = {}
    for key, value in {**(series.get('cast') or {}), **(data.get('cast') or {})}.items():
        value = {k: v for k, v in (value or {}).items() if k in Person.__dataclass_fields__}
        cast[str(key)] = Person(**{'id': str(key), 'name': str(key).capitalize(), **value})
    cast.setdefault('*', Person(id='*', name='', color='#c9d3d1', filter='tannoy'))
    views: dict[str, View] = {}
    for source, origin in ((series.get('views'), series_path.name), (data.get('views'), path.name)):
        for key, value in (source or {}).items():
            views[str(key)] = make_view(value, views, f'{origin} view {key!r}', str(key))
    for v in views.values():
        for who in v.who:
            if who not in cast:
                raise EpisodeError(f'view {v.name!r}: nobody in the cast is called {who!r}')
    base = Path(shots).expanduser() if shots else shots_folder(data.get('shots', series.get('shots')), series_path.parent)
    scenes = [make_scene(s, n, views, cast) for n, s in enumerate(data.get('scenes') or [])]
    if not scenes:
        raise EpisodeError(f'{path}: no scenes')
    names = [s.name for s in scenes]
    twice = {n for n in names if names.count(n) > 1}
    if twice:
        raise EpisodeError(f'{path}: two scenes are called {", ".join(sorted(twice))}')
    captions = data.get('captions', series.get('captions', 'burn'))
    captions = {False: 'none', True: 'burn'}.get(captions, captions)
    if captions not in ('burn', 'file', 'none'):
        raise EpisodeError('captions is burn, file or none')
    return Episode(
        path=path, series_path=series_path, title=str(data.get('title', path.parent.name)), number=int(data.get('number', 0)), series=series,
        cast=cast, views=views, scenes=scenes, shots=base.resolve() if base else None, size=tuple(data.get('size', series.get('size', (1920, 1080)))),
        fps=int(data.get('fps', series.get('fps', 30))), captions=captions)
