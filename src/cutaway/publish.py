'''What other programs read about a project: two JSON files, described in docs/format.md.

    PROJECT/cutaway.json                              cast, channels, and which scenes there are
    PROJECT/scenes/SCENE/render/SCENE.cutaway.json    a scene's films, addresses, poster and transcript
'''

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

import cv2
import yaml

from . import __version__, cardshop, targets
from .director import Timeline, timeline
from .model import Scene, SceneError, load, read_yaml
from .voices import all_lines

VERSION = 1
PROJECT, SCENE = 'cutaway-project', 'cutaway-scene'
#: host: service
SERVICES = {'youtube.com': 'youtube', 'youtu.be': 'youtube', 'twitch.tv': 'twitch', 'clips.twitch.tv': 'twitch', 'tiktok.com': 'tiktok', 'instagram.com': 'instagram', 'vimeo.com': 'vimeo'}


def service(url: str) -> str:
    u = urlsplit(str(url))
    if u.scheme not in ('http', 'https') or not u.hostname:
        raise SceneError(f'{url!r} is not an address')
    return SERVICES.get(re.sub(r'^(www|m)\.', '', u.hostname), '')


def write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f'part-{path.name}')
    part.write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    part.replace(path)
    return path


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def manifest(ep: Scene) -> Path:
    return ep.finished / f'{ep.id}.cutaway.json'


# ── addresses ────────────────────────────────────────────────────────────────────────


def links_file(ep: Scene) -> Path:
    return ep.path.parent / 'links.yaml'


def links(ep: Scene) -> dict[str, str]:
    p = links_file(ep)
    return {str(k): str(v) for k, v in read_yaml(p).items() if v} if p.is_file() else {}


def link(ep: Scene, url: str, target: str = '') -> str:
    '''Keeps where a version of the scene was uploaded, and returns which version. An empty url forgets it.'''
    known = ep.targets or {'web': targets.make('web', None)}
    kind = service(url) if url else ''
    if target:
        if target not in known and target not in targets.BUILT_IN:
            raise SceneError(f'no target called {target!r} here; there is {", ".join(known)}')
    else:
        path = urlsplit(url).path
        fits = [t for t in known.values() if t.service == kind]
        fits = [t for t in fits if (t.shape == 'tall') == ('/shorts/' in path)] or fits if kind == 'youtube' else fits
        target = (fits[0] if fits else next(iter(known.values()))).name
    kept = links(ep)
    kept.pop(target, None)
    if url:
        kept[target] = url
    links_file(ep).write_text(yaml.safe_dump(kept, sort_keys=False, allow_unicode=True, width=10**6) if kept else '{}\n', encoding='utf-8')
    if manifest(ep).is_file():
        export(ep)
    return target


# ── one scene ────────────────────────────────────────────────────────────────────────


def cast(ep: Scene) -> list[dict]:
    '''Everyone who speaks or is seen, in order of appearance.'''
    lines, order = {}, []
    for part in ep.parts:
        for who in [w for v in ([part.view] if part.view else part.talk) for w in v.who] + [line.who for line in part.lines]:
            if who != '*' and who not in order:
                order.append(who)
    for line in all_lines(ep):
        lines[line.who] = lines.get(line.who, 0) + 1
    return [{'id': w, 'name': ep.person(w).name, 'lines': lines.get(w, 0)} for w in order if ep.person(w).name]


def film(ep: Scene, tl: Timeline, out: Path) -> dict:
    '''What a finished film is, for the manifest.'''
    t = ep.target
    captions = {'burn': 'burned', 'file': 'file', 'none': 'none'}[ep.captions]
    beside = ep.finished if ep.captions == 'file' else ep.finished / 'captions'
    entry = {
        'target': t.name if t else 'web', 'service': t.service if t else '', 'file': out.name,
        'width': ep.size[0], 'height': ep.size[1], 'aspect': targets.aspect(ep.size), 'fps': ep.fps,
        'seconds': round(tl.end, 2), 'bytes': out.stat().st_size, 'captions': captions,
    }
    for end in ('srt', 'vtt'):
        p = beside / f'{out.stem}.{end}'
        if p.is_file():
            entry[end] = p.relative_to(ep.finished).as_posix()
    return entry


def poster(ep: Scene) -> Path:
    '''The thumb card when the project has one, else the middle of the longest cut.'''
    out = ep.finished / f'{ep.id}-poster.jpg'
    if 'thumb' in (ep.option('cards') or {}):
        card = cardshop.card_scene(ep.project_dir, 'thumb', ep.path.parent, target=ep.target.name if ep.target else '')
        im = cardshop.still(card)
    else:
        from .render import still

        tl = timeline(ep)
        seen = [c for c in tl.cuts if c.view] or tl.cuts
        cut = max(seen, key=lambda c: c.length)
        im = still(ep, tl, (cut.start + cut.end) / 2, False)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), im, [cv2.IMWRITE_JPEG_QUALITY, 92]):
        raise SceneError(f'cannot write {out}')
    return out


def size_of(path: Path) -> dict:
    im = cv2.imread(str(path))
    return {'file': path.name, 'width': im.shape[1], 'height': im.shape[0]} if im is not None else {'file': path.name}


def export(ep: Scene, fresh: Optional[dict] = None, new_poster: bool = True) -> Path:
    '''Writes the scene's file. ``fresh`` is the film just made; the others stay as they were, while their files do.'''
    out = manifest(ep)
    before = read_json(out)
    films = {f.get('target'): f for f in before.get('films') or [] if isinstance(f, dict) and (ep.finished / str(f.get('file'))).is_file()}
    if fresh:
        films[fresh['target']] = fresh
    order = list(ep.targets) or ['web']
    films = sorted(films.values(), key=lambda f: order.index(f['target']) if f['target'] in order else len(order))
    picture = ep.finished / f'{ep.id}-poster.jpg'
    if new_poster or not picture.is_file():
        main = ep if ep.main else load(ep.path)
        picture = poster(main)
    others = [p for p in sorted(ep.finished.glob('*')) if p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp') and p != picture and not p.name.startswith('part-')]
    words = ep.finished / f'{ep.id}.transcript.md'
    about = read_yaml(ep.path).get('images') or {}
    data: dict[str, Any] = {
        'format': SCENE, 'version': VERSION, 'made_by': f'cutaway {__version__}',
        'project': {'id': ep.project_dir.name, 'name': str(ep.option('name') or ep.project_dir.name), 'subtitle': str(ep.option('subtitle') or '')},
        'scene': {'id': ep.id, 'number': ep.number, 'title': ep.title, 'description': ep.description},
        'tags': ep.tags, 'cast': cast(ep), 'films': films,
        'links': [{'target': t, 'service': service(u), 'url': u} for t, u in links(ep).items()],
        'poster': size_of(picture),
        'images': [{**size_of(p), 'alt': str(about.get(p.name, ''))} for p in others],
    }
    if words.is_file():
        data['transcript'] = {'file': words.name}
    write_json(out, data)
    index(ep.project_dir)
    return out


# ── the project ──────────────────────────────────────────────────────────────────────


def channels(project: dict) -> list[dict]:
    '''project.yaml channels: {youtube: URL}, or {youtube: [URL, URL]}.'''
    out = []
    for name, value in (project.get('channels') or {}).items():
        for url in value if isinstance(value, list) else [value]:
            out.append({'service': str(name), 'url': str(url)})
    return out


def index(project: Path) -> Path:
    data = read_yaml(project / 'project.yaml')
    people = []
    for who, p in (data.get('cast') or {}).items():
        p = p or {}
        person = {'id': str(who), 'name': str(p.get('name') or str(who).capitalize())}
        person.update({k: str(p[k]) for k in ('role', 'about') if p.get(k)})
        picture = project / str(p.get('portrait') or '')
        if p.get('portrait'):
            if not picture.is_file():
                raise SceneError(f'{project / "project.yaml"}: the portrait of {who}, {picture}, is not there')
            person['portrait'] = Path(os.path.relpath(picture, project)).as_posix()
        people.append(person)
    return write_json(project / 'cutaway.json', {
        'format': PROJECT, 'version': VERSION, 'made_by': f'cutaway {__version__}',
        'project': {'id': project.name, 'name': str(data.get('name') or project.name), 'subtitle': str(data.get('subtitle') or '')},
        'channels': channels(data), 'cast': people,
        'scenes': [p.relative_to(project).as_posix() for p in sorted(project.glob('scenes/*/render/*.cutaway.json'))],
    })


__all__ = ['export', 'film', 'index', 'link', 'links', 'manifest']
