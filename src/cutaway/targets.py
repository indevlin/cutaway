'''What a film is made for: its shape, and where captions may go. docs/targets.md lists these.

    targets: [youtube, shorts]                 in project.yaml, or scene.yaml for that scene alone
    targets:
      youtube:
      shorts: {captions: burn, views: {nyah: {zoom: 1.2}}}
      cinema: {size: [2048, 858], fps: 24}     one of your own

The first is the main one. The others are extra versions of the same scene.
'''

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional


class TargetError(ValueError):
    pass


@dataclass
class Target:
    name: str
    size: tuple[int, int] = (1920, 1080)
    fps: int = 0  # 0: the project's
    service: str = ''  # where it is uploaded, as addresses name it
    longest: float = 0  # seconds; 0: no limit worth knowing
    why: str = ''  # what happens past it
    about: str = ''
    captions: str = ''
    look: dict = field(default_factory=dict)
    views: dict = field(default_factory=dict)

    @property
    def shape(self) -> str:
        '''wide, tall or square: a view can be framed again for tall and square.'''
        w, h = self.size
        return 'wide' if w > h * 1.1 else 'tall' if h > w * 1.1 else 'square'

    @property
    def aspect(self) -> str:
        return aspect(self.size)


def aspect(size: tuple[int, int]) -> str:
    from math import gcd

    w, h = size
    g = gcd(w, h)
    w, h = w // g, h // g
    return f'{w}:{h}' if max(w, h) <= 40 else f'{size[0] / size[1]:.2f}:1'


#: Phones lay their own buttons and text over the bottom of a tall film, and show it smaller.
CLEAR = {'caption_bottom': 24, 'caption_size': 74}
BUILT_IN = {
    t.name: t
    for t in (
        Target('youtube', service='youtube', about='a normal YouTube video'),
        Target('shorts', (1080, 1920), service='youtube', longest=180, why='YouTube does not take it as a Short', about='YouTube Shorts', look=CLEAR),
        Target('reels', (1080, 1920), service='instagram', longest=180, why='Instagram does not recommend it to new people', about='Instagram Reels', look=CLEAR),
        Target('tiktok', (1080, 1920), service='tiktok', longest=180, why='only some TikTok accounts can post it', about='TikTok', look=CLEAR),
        Target('feed', (1080, 1350), service='instagram', about='an upright post in a feed', look={'caption_bottom': 8}),
        Target('square', (1080, 1080), about='a square post', look={'caption_bottom': 8}),
        Target('twitch', service='twitch', about='a Twitch upload'),
        Target('web', about='a film kept on your own site'),
    )
}


def make(name: str, given: Optional[dict]) -> Target:
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*', name):
        raise TargetError(f'target {name!r}: a name is lower-case letters, digits and hyphens')
    given = dict(given or {})
    base = BUILT_IN.get(name)
    if base is None and 'size' not in given:
        raise TargetError(f'no target called {name!r}: there is {", ".join(BUILT_IN)}, or give it a size')
    values: dict[str, Any] = dict(vars(base)) if base else {'name': name}
    extra = set(given) - set(Target.__dataclass_fields__) | ({'name'} & set(given))
    if extra:
        raise TargetError(f'target {name}: unknown {", ".join(sorted(map(str, extra)))}; it takes {", ".join(k for k in Target.__dataclass_fields__ if k != "name")}')
    values['look'] = {**values.get('look', {}), **(given.pop('look', None) or {})}
    values.update(given)
    try:
        w, h = (int(n) for n in values.get('size', (1920, 1080)))
    except (TypeError, ValueError):
        raise TargetError(f'target {name}: size is [width, height]') from None
    if w < 16 or h < 16 or w % 2 or h % 2:
        raise TargetError(f'target {name}: {w} x {h} will not do; a film\'s width and height are even numbers')
    values['size'] = (w, h)
    return Target(**values)


def read(data: Any) -> dict[str, Target]:
    '''targets: as a name, a list, or a mapping. Empty when there are none.'''
    if not data:
        return {}
    if isinstance(data, str):
        data = [data]
    if isinstance(data, list):
        data = {str(n): None for n in data}
    if not isinstance(data, dict):
        raise TargetError('targets is a list of names, or a mapping')
    return {str(n): make(str(n), spec) for n, spec in data.items()}
