'''The card and template commands: trying cards out, freezing them, and starting scenes from a template.'''

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from . import cards, config, render, styles
from .director import timeline
from .layout import place
from .model import SceneError, Scene, assemble, frozen_note, pictures, read_yaml
from .picture import Painter

SKIP = ('shots', 'lines', 'render')


def card_scene(project: Path, name: str, scene: Optional[Path] = None, cards_too: Optional[dict] = None, target: str = '') -> Scene:
    '''A scene holding one card and nothing else, titled like a real one when given it.'''
    settings = read_yaml(project / 'project.yaml')
    if cards_too:
        settings['cards'] = {**(settings.get('cards') or {}), **cards_too}
    data = read_yaml(scene / 'scene.yaml') if scene else {'title': 'The title of a scene', 'number': 2}
    data = {**data, 'opening': False, 'closing': False, 'parts': [name]}
    path = (scene or project / 'scenes' / 'cards') / 'scene.yaml'
    return assemble(path, project / 'project.yaml', settings, data, target)


def still(ep: Scene, at: Optional[float] = None, scale: float = 1.0) -> np.ndarray:
    tl = timeline(ep)
    return render.still(ep, tl, tl.end * 0.72 if at is None else at, scale=scale)


def sheet(project: Path, out: Path) -> Path:
    '''Every style, with the project's name and one of its pictures.'''
    own = pictures(place(project, 'shots')) or [p for d in sorted(project.glob('scenes/*/shots')) for p in pictures(d)]
    tiles = []
    for name in sorted(styles.available(project)):
        takes = styles.read(name, project)['vars']
        spec = {'style': name}
        if 'behind' in takes and own:
            spec['behind'] = {'shot': str(own[0])}
        if 'art' in takes and own:
            spec['art'] = str(own[0])
            spec.update({'width': 46} if 'width' in takes else {})
        if name == 'credits':
            spec['text'] = ['{name} was made by', 'the people named here.']
        ep = card_scene(project, name, cards_too={name: spec})
        im = still(ep, scale=640 / ep.size[0])
        bar = np.full((34, im.shape[1], 3), 24, np.uint8)
        cv2.putText(bar, name, (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (235, 235, 235), 1, cv2.LINE_AA)
        tiles.append(np.vstack([bar, im]))
    tiles += [np.full_like(tiles[0], 24)] * (-len(tiles) % 3)
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), np.vstack([np.hstack(tiles[i : i + 3]) for i in range(0, len(tiles), 3)]))
    return out


def add(project: Path, name: str, style: str) -> None:
    '''Writes a new card into project.yaml with all of its style's settings, leaving the rest as it is.'''
    path = project / 'project.yaml'
    if name in (read_yaml(path).get('cards') or {}) or name == 'black':
        raise SceneError(f'there is already a {name} card')
    if not re.fullmatch(r'[A-Za-z][\w-]*', name):
        raise SceneError(f'{name!r} is not a name for a card: letters, digits, - and _')
    source = styles.available(project).get(style)
    styles.read(style, project)
    body, inside = [f'  {name}:', f'    style: {style}', '    for: 4'], False
    for line in source.read_text(encoding='utf-8').splitlines():
        if re.match(r'\S', line):
            inside = line.startswith('vars:')
        elif inside and line.strip():
            body.append('  ' + line)
    text = path.read_text(encoding='utf-8')
    block = '\n'.join(body) + '\n'
    text, n = re.subn(r'^cards:[ \t]*(#.*|\{\}[ \t]*)?\n', lambda m: 'cards:\n' + block, text, count=1, flags=re.M)
    if not n:
        if re.search(r'^cards:', text, re.M):
            raise SceneError(f'{path}: cards is on one line; put each card on its own')
        text = text.rstrip('\n') + '\n\ncards:\n' + block
    path.write_text(text, encoding='utf-8')


def copy_style(project: Optional[Path], style: str, name: str) -> Path:
    '''Starts a style of your own from another: in the project, or the root's styles/ when there's no project.'''
    found = styles.available(project)
    if style not in found:
        raise SceneError(f'no card style called {style!r}; there is {", ".join(sorted(found))}')
    out = (place(project, 'styles') if project else config.root() / 'styles') / f'{name}.yaml'
    if out.exists():
        raise SceneError(f'{out} is already there')
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(found[style], out)
    return out


def freeze(project: Path, name: str) -> Path:
    '''Keeps a card as a finished clip that every scene then uses, frame for frame.'''
    ep = card_scene(project, name)
    if name == 'black' or styles.depends_on_scene(cards.resolved(ep, name)):
        raise SceneError(f'the {name} card has the title or number in it, so each scene needs its own')
    render.prepare_card(ep, name)
    folder = place(project, 'cards')
    folder.mkdir(parents=True, exist_ok=True)
    length = timeline(ep).end
    card, tmp = cards.Card(Painter(ep), name), folder / f'part-{name}.mp4'
    proc = subprocess.Popen(render.video(tmp, card.size, ep.fps, 12, 'slow'), stdin=subprocess.PIPE)
    for n in range(round(length * ep.fps)):
        proc.stdin.write(card.frame(n / ep.fps, length).tobytes())
    proc.stdin.close()
    if proc.wait():
        tmp.unlink(missing_ok=True)
        raise SceneError(f'ffmpeg stopped on the {name} card')
    note = {'made_from': cards.fingerprint(ep, name), 'card': {**ep.option(f'cards.{name}'), 'for': length}, 'size': list(ep.size)}
    tmp.replace(folder / f'{name}.mp4')
    (folder / f'{name}.json').write_text(json.dumps(note, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    return folder / f'{name}.mp4'


def thaw(project: Path, name: str) -> bool:
    was = bool(frozen_note(project, name))
    for end in ('mp4', 'json'):
        (place(project, 'cards') / f'{name}.{end}').unlink(missing_ok=True)
    return was


def stale(project: Path) -> list[str]:
    '''Frozen cards whose description has changed since.'''
    out = []
    for note in sorted(place(project, 'cards').glob('*.json')):
        made = frozen_note(project, note.stem)
        if not made:
            continue
        try:
            now = cards.fingerprint(card_scene(project, note.stem), note.stem)
        except (SceneError, styles.StyleError):
            now = ''
        if now != made.get('made_from'):
            out.append(note.stem)
    return out


# ── templates ───────────────────────────────────────────────────────────────────────────


def template(project: Path, name: str) -> Path:
    return place(project, 'templates') / name


def set_top(text: str, key: str, value: str) -> str:
    '''Sets a top-level key of a YAML file, leaving everything else as written.'''
    line = f'{key}: {value}'
    text, n = re.subn(rf'^{key}:.*$', lambda _: line, text, count=1, flags=re.M)
    return text if n else f'{line}\n{text}'


def copy_scene(source: Path, target: Path) -> None:
    '''Everything but a scene's pictures, speech and films.'''
    for p in sorted(source.iterdir()):
        if p.name in SKIP:
            continue
        if p.is_dir():
            shutil.copytree(p, target / p.name)
        else:
            shutil.copy2(p, target / p.name)


def start(target: Path, title: str, number: int, source: Optional[Path], starter: str) -> None:
    (target / 'shots').mkdir(parents=True, exist_ok=True)
    if source:
        if not (source / 'scene.yaml').is_file():
            raise SceneError(f'{source} has no scene.yaml')
        copy_scene(source, target)
        starter = (target / 'scene.yaml').read_text(encoding='utf-8')
    text = set_top(set_top(starter, 'number', str(number)), 'title', json.dumps(title, ensure_ascii=False))
    (target / 'scene.yaml').write_text(text, encoding='utf-8')


def save_template(project: Path, scene: Path, name: str) -> Path:
    out = template(project, name)
    fresh = out.with_name(f'.{name}-new')
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    copy_scene(scene, fresh)
    if out.exists():
        shutil.rmtree(out)
    fresh.rename(out)
    return out
