'''What would go wrong with a scene, one line for each thing.'''

from __future__ import annotations

from . import SLUG, cardshop, voices
from .director import Timeline, clock
from .model import Scene, SceneError, read_yaml
from .render import prepare, still
from .sound import SOUNDS, find


def problems(ep: Scene, tl: Timeline, name: str = '') -> list[str]:
    found = []
    for check in (lambda: prepare(ep, tl), *(lambda n=h.sound.name: find(ep, n) if n not in SOUNDS else None for h in tl.heard)):
        try:
            check()
        except SceneError as exc:
            found.append(str(exc))
    for at in [cut.start + cut.length / 2 for cut in tl.cuts]:
        try:
            still(ep, tl, at, scale=0.125)
        except SceneError as exc:
            found.append(str(exc))
    t = ep.target
    if t and t.longest and tl.end > t.longest:
        found.append(f'it is {clock(tl.end)}; past {clock(t.longest)}, {t.why}')
    if t and ep.shape == 'tall':
        raw = {**(read_yaml(ep.project_path).get('views') or {}), **(read_yaml(ep.path).get('views') or {})}
        for view in sorted({c.view.name for c in tl.cuts if c.view and len(c.view.who) > 1}):
            if 'tall' not in (raw.get(view) or {}) and view not in t.views:
                found.append(f'view {view} has {len(ep.views[view].who) if view in ep.views else 2} people and no framing for an upright film: give it tall: {{focus: [x, y], zoom: n}}')
    for card in cardshop.stale(ep.project_dir):
        found.append(f'the {card} card has changed since it was frozen: {SLUG} card freeze {card}, or {SLUG} card thaw {card}')
    todo, silent = voices.missing(ep)
    if todo:
        found.append(f'{len(todo)} line(s) to generate: {SLUG} speak {name or ep.id}')
    if silent:
        lacking = sorted({f'{ep.person(s.who).name or "the announcer"} ({s.mood or voices.HOME_MOOD})' for s in silent})
        found.append(f'no voice yet for {", ".join(lacking)}; their lines are captions only')
    return list(dict.fromkeys(found))
