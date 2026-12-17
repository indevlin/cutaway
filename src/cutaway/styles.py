'''Card styles: where they are, and how a card fills one in.

A style is a YAML file of layers with named settings. Cutaway's own are in its styles folder;
the root's styles/ are for every project, and a project's styles/ come before both.

A card in project.yaml names a style and gives it settings:

    cards:
      series: {style: neon, for: 6, color: red, small: '{subtitle}'}
'''

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

from . import config
from .layout import place

BUILT_IN = Path(__file__).resolve().parent / 'styles'
#: Card settings that belong to the part it makes, not to the style.
TIMING = ('for', 'sounds', 'room', 'lead', 'tail')
WORDS = ('name', 'subtitle', 'title', 'number')


class StyleError(ValueError):
    pass


def folders(project: Optional[Path]) -> list[Path]:
    shared = config.get('root')
    return [BUILT_IN, *([shared / 'styles'] if shared else []), *([place(project, 'styles')] if project else [])]


def available(project: Optional[Path]) -> dict[str, Path]:
    '''Every style by name; a project's replaces a shared one, and that a built-in one.'''
    return {p.stem: p for folder in folders(project) for p in sorted(folder.glob('*.yaml'))}


def read(name: str, project: Optional[Path]) -> dict:
    from .model import read_yaml

    found = available(project)
    if name not in found:
        raise StyleError(f'no card style called {name!r}; there is {", ".join(sorted(found))}')
    data = read_yaml(found[name])
    if not isinstance(data.get('layers'), list) or not data['layers']:
        raise StyleError(f'{found[name]}: a style needs layers')
    data.setdefault('vars', {})
    return data


def fill(value: Any, settings: dict, where: str) -> Any:
    '''Puts settings in place of $names. A value that is only a $name keeps its type.'''
    if isinstance(value, dict):
        return {k: fill(v, settings, where) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, settings, where) for v in value]
    if not isinstance(value, str) or '$' not in value:
        return value

    def named(key: str) -> Any:
        if key not in settings:
            raise StyleError(f'{where}: ${key} is not one of its vars')
        return settings[key]

    whole = re.fullmatch(r'\$(\w+)', value)
    if whole:
        return named(whole.group(1))
    return re.sub(r'\$(\w+)', lambda m: str(named(m.group(1))), value)


def resolve(card: str, spec: dict, project: Optional[Path]) -> dict:
    '''The card's style with its settings in place: layers and fade.'''
    if not isinstance(spec, dict) or not spec.get('style'):
        raise StyleError(f'card {card!r} needs a style; there is {", ".join(sorted(available(project)))}')
    name = str(spec['style'])
    style = read(name, project)
    given = {k: v for k, v in spec.items() if k != 'style' and k not in TIMING}
    extra = set(map(str, given)) - set(style['vars'])
    if extra:
        raise StyleError(f'card {card!r}: style {name} has no {", ".join(sorted(extra))}; it takes {", ".join(style["vars"])}')
    where = f'style {name}'
    settings = {**style['vars'], **given}
    settings = {k: fill(v, settings, where) for k, v in settings.items()}
    return {'layers': fill(style['layers'], settings, where), 'fade': fill(style.get('fade', [0.35, 0.5]), settings, where)}


def worded(text: Any, words: dict) -> str:
    '''{name}, {subtitle}, {title} and {number} filled in; other braces are left alone.'''
    return re.sub(r'\{(' + '|'.join(WORDS) + r')\}', lambda m: str(words.get(m.group(1), '')), '' if text is None else str(text))


def depends_on_scene(resolved: dict) -> bool:
    return bool(re.search(r'\{(title|number)\}', repr(resolved)))
