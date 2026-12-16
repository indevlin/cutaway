'''Changing one thing in a YAML file and leaving the rest as it was written.'''

from __future__ import annotations

import re
from typing import Any

import yaml

from .model import SceneError


def flow(value: Any) -> str:
    return yaml.safe_dump(value, default_flow_style=True, width=10**6, allow_unicode=True, sort_keys=False).strip().removesuffix('\n...')


def block(text: str, key: str, indent: int = 0, start: int = 0, stop: int | None = None) -> tuple[int, int] | None:
    '''Where a key and everything under it begin and end.'''
    stop = len(text) if stop is None else stop
    m = re.compile(rf'^ {{{indent}}}(?:{re.escape(key)}|\'{re.escape(key)}\'|"{re.escape(key)}"):', re.M).search(text, start, stop)
    if not m:
        return None
    end = re.compile(rf'^(?! {{{indent + 1},}})(?!\s*$)', re.M).search(text, text.find('\n', m.end()) + 1 if '\n' in text[m.end() : stop] else stop, stop)
    return m.start(), end.start() if end else stop


def put_view(text: str, name: str, spec: dict, shape: str = 'wide') -> str:
    '''Puts a view under views:, over one of that name. For tall and square, only its framing for that shape is changed.'''
    if not re.fullmatch(r'[\w-]+', name):
        raise SceneError(f'{name!r} is not a name for a view: letters, digits, - and _')
    before = yaml.safe_load(text) or {}
    views = before.get('views') or {}
    old = views.get(name)
    if shape != 'wide' and isinstance(old, dict):
        spec = {**old, shape: {k: v for k, v in spec.items() if k in ('focus', 'zoom', 'roll')}}
    elif isinstance(old, dict):
        spec = {**spec, **{k: old[k] for k in ('tall', 'square') if k in old}}
    line = f'  {name}: {flow(spec)}\n'
    at = block(text, 'views')
    if at is None:
        parts = block(text, 'parts')
        n = parts[0] if parts else len(text)
        new = text[:n] + ('' if not n or text[:n].endswith('\n') else '\n') + f'views:\n{line}\n' + text[n:]
    else:
        head = text.find('\n', at[0]) + 1 or len(text)
        if re.match(r'views:\s*(#.*)?$', text[at[0] : head].rstrip('\n')):
            there = block(text, name, 2, head, at[1])
            if there:
                n, end = there
                kept = text[n:end]
                tail = kept[len(kept.rstrip()) :].removeprefix('\n')
                new = text[:n] + line + tail + text[end:]
            else:
                n = head + len(text[head : at[1]].rstrip()) + (1 if text[head : at[1]].strip() else 0)
                new = text[: min(n, len(text))] + ('' if text[: min(n, len(text))].endswith('\n') else '\n') + line + text[min(n, len(text)) :]
        elif not views:
            new = text[: at[0]] + f'views:\n{line}' + text[head:]
        else:
            raise SceneError('views is on one line in scene.yaml; put each view on its own')
    want = {**before, 'views': {**views, name: spec}}
    if yaml.safe_load(new) != want:
        raise SceneError('scene.yaml is laid out in a way this cannot change; copy the view in by hand')
    return new


def put_targets(text: str, names: list[str]) -> str:
    '''Sets targets: to names. One that has settings of its own keeps them.'''
    before = yaml.safe_load(text) or {}
    old = before.get('targets', before.get('target'))
    value: Any = list(names)
    if isinstance(old, dict):
        value = {n: old.get(n) for n in names}
    line = f'targets: {flow(value)}\n'
    for key in ('targets', 'target'):
        at = block(text, key)
        if at:
            kept = text[at[0] : at[1]]
            new = text[: at[0]] + (line if names else '') + kept[len(kept.rstrip()) :].removeprefix('\n') + text[at[1] :]
            break
    else:
        first = block(text, 'views') or block(text, 'palette') or block(text, 'cast') or block(text, 'parts')
        n = first[0] if first else len(text)
        new = text[:n] + line + text[n:] if names else text
    want = {k: v for k, v in before.items() if k not in ('target', 'targets')} | ({'targets': value} if names else {})
    if (yaml.safe_load(new) or {}) != want:
        raise SceneError('that file is laid out in a way this cannot change; set targets: by hand')
    return new
