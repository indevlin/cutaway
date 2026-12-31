'''Turns parts into a timeline: when each line is heard, and which view is on screen.

In a ``talk`` part the cuts are chosen here: to whoever speaks, away during a long line,
and never to the view already showing. The same scene always gets the same cuts.
'''

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field, replace
from typing import Callable, Optional

from .camera import when
from .model import Beat, Scene, SceneError, Line, Part, Sound, View

PACE = {
    'lead': 0.4,  # before a part's first line
    'tail': 0.5,  # after its last
    'gap': 0.35,  # between lines
    'reading': 15.0,  # characters a second, for lines with no voice yet
    'hold_seen': 2.8,  # longest look at a talking face that cannot move
    'hold_hidden': 5.5,  # the same for a mask or helmet
    'shortest': 1.1,  # no chosen cut is shorter
    'early': 0.12,  # cut this long before the speaker starts
}


@dataclass
class Spoken:
    line: Line
    start: float
    end: float
    caption_end: float
    voice: Optional[str] = None

    @property
    def captions(self) -> list[tuple[float, float, str]]:
        '''The caption in readable pieces, each shown for its share of the line.'''
        parts = split(self.line.text)
        total, at, out = sum(map(len, parts)), self.start, []
        for n, part in enumerate(parts):
            until = self.caption_end if n == len(parts) - 1 else at + (self.end - self.start) * len(part) / total
            out.append((at, until, part))
            at = until
        return out


@dataclass
class Heard:
    sound: Sound
    start: float


@dataclass
class Cut:
    '''One unbroken piece of picture.'''

    part: Part
    start: float
    end: float
    view: Optional[View] = None
    n: int = 0
    #: seconds from its part's start
    offset: float = 0.0

    @property
    def length(self) -> float:
        return self.end - self.start


@dataclass
class Timeline:
    cuts: list[Cut] = field(default_factory=list)
    spoken: list[Spoken] = field(default_factory=list)
    heard: list[Heard] = field(default_factory=list)
    parts: list[tuple[Part, float, float]] = field(default_factory=list)
    end: float = 0.0


def pace(ep: Scene) -> dict[str, float]:
    given = ep.option('pace', {}) or {}
    extra = set(given) - set(PACE)
    if extra:
        raise SceneError(f'pace: unknown {", ".join(sorted(extra))}')
    return {**PACE, **{k: float(v) for k, v in given.items()}}


def reading_time(text: str, per_second: float) -> float:
    return max(0.9, 0.3 + len(text) / per_second)


VoiceTime = Callable[[Line], Optional[tuple[str, float]]]


def timeline(ep: Scene, voice: Optional[VoiceTime] = None) -> Timeline:
    '''``voice`` gives a line's audio file and length, or None while it has none.'''
    p, out, now = pace(ep), Timeline(), 0.0
    fps = ep.fps
    for part in ep.parts:
        start = now
        at = start + (p['lead'] if part.lead is None else float(part.lead)) * bool(part.items)
        spoken: list[Spoken] = []
        beats: list[tuple[float, float, str]] = []
        previous = False
        later: list[Sound] = []  # placed from the end, once it is known
        for item in part.items:
            if isinstance(item, Sound):
                if isinstance(item.at, str):
                    later.append(item)
                else:
                    out.heard.append(Heard(item, start + item.at if item.at is not None else at))
                continue
            if isinstance(item, Beat):
                beats.append((at, at + item.length, item.view))
                at += item.length
                previous = False
                continue
            found = voice(item) if voice else None
            length = max(found[1], item.length or 0.0) if found else item.length or reading_time(item.text, p['reading'])
            gap = item.gap if item.gap is not None else (p['gap'] if previous else 0.0)
            begin = at + gap
            if item.at is not None:
                if isinstance(item.at, str) and part.length is None:
                    raise SceneError(f'part {part.name!r}: a line at {item.at} needs the part to have for: SECONDS, which is the end it counts from')
                begin = max(start + when(item.at, float(part.length or 0)), spoken[-1].end if spoken else start)
            spoken.append(Spoken(item, begin, begin + length, begin + length + 0.2, found[0] if found else None))
            at, previous = begin + length, True
        for a, b in zip(spoken, spoken[1:]):
            a.caption_end = min(a.caption_end, b.start)
        tail = p['tail'] if part.tail is None else float(part.tail)
        if part.length:
            # a set length only stretches when the lines need it to
            end = max(start + float(part.length), at + (0.15 if part.items and part.tail is None else tail if part.items else 0.0))
        else:
            end = at + (tail if part.items else 0.0)
        if end - start < 0.2:
            raise SceneError(f'part {part.name!r} has no length; give it lines, or for: SECONDS')
        end = round(end * fps) / fps
        for item in later:
            out.heard.append(Heard(item, max(start, start + when(item.at, end - start))))
        for s in spoken:
            s.caption_end = min(s.caption_end, end)
        if part.talk:
            made = cover(ep, part, spoken, beats, start, end, p)
            for c in made:
                c.offset = round(c.start - start, 6)
            out.cuts += made
        else:
            out.cuts.append(Cut(part, start, end, part.view))
        out.spoken += spoken
        out.parts.append((part, start, end))
        now = end
    out.end = now
    return out


def cover(ep: Scene, part: Part, spoken: list[Spoken], beats, start: float, end: float, p: dict) -> list[Cut]:
    views = list(part.talk)
    by_name = {v.name: v for v in views} | {k: v for k, v in ep.views.items() if k not in {x.name for x in views}}
    used: dict[str, int] = {v.name: 0 for v in views}
    marks: list[tuple[float, View]] = []
    clock = 0

    def showing() -> str:
        return marks[-1][1].name if marks else ''

    def choose(when: float, want: Callable[[View], bool], fallback: Callable[[View], bool]) -> None:
        nonlocal clock
        if marks and when - marks[-1][0] < p['shortest']:
            when = marks[-1][0] + p['shortest']
        options = [v for v in views if want(v) and v.name != showing()] or [v for v in views if fallback(v) and v.name != showing()]
        if options:
            take(when, min(options, key=lambda v: used[v.name]))

    def take(when: float, v: View) -> None:
        nonlocal clock
        clock += 1
        used[v.name] = clock
        marks.append((when, v))

    def named(name: str) -> View:
        if name not in by_name:
            raise SceneError(f'part {part.name!r}: no view named {name!r}')
        used.setdefault(name, 0)
        return by_name[name]

    events = sorted([(s.start, 0, s) for s in spoken] + [(b[0], 1, b) for b in beats if b[2]], key=lambda e: e[:2])
    first = events[0][2] if events else None
    groups = [v for v in views if len(v.who) > 1]
    if groups and part.establish and not (isinstance(first, Spoken) and first.line.view):
        take(start, groups[0])
    for _, _, e in events:
        if not isinstance(e, Spoken):
            take(max(start, e[0]), named(e[2]))
            continue
        who, opening = e.line.who, not marks
        when = start if opening else max(start, e.start - p['early'])
        if e.line.view:
            take(when, named(e.line.view))
        elif opening or who not in marks[-1][1].who or when - marks[-1][0] > p['hold_seen'] * 1.6:
            choose(when, lambda v: v.who == (who,), lambda v: who in v.who or not v.who)
        if not marks:
            take(start, views[0])
        person = ep.person(who)
        hold = p['hold_hidden'] if person.face == 'hidden' else p['hold_seen']
        left = e.end - max(marks[-1][0], e.start)
        away = False
        while left > hold + p['shortest'] and len(views) > 1:
            when = max(marks[-1][0], e.start) + min(hold, left / 2)
            before = len(marks)
            if away:
                choose(when, lambda v: v.who == (who,), lambda v: who in v.who)
            else:
                choose(when, lambda v: who not in v.who, lambda v: len(v.who) > 1)
            if len(marks) == before:
                break
            away = not away
            left = e.end - marks[-1][0]
    if not marks:
        take(start, views[0])
    marks[0] = (start, marks[0][1])
    fps, cuts = ep.fps, []
    for n, (when, v) in enumerate(marks):
        until = marks[n + 1][0] if n + 1 < len(marks) else end
        a, b = round(when * fps) / fps, round(min(until, end) * fps) / fps
        if b - a > 0.5 / fps:
            cuts.append(Cut(part, a, b, v, len(cuts)))
    return vary(cuts)


#: Moves given, in turn, to chosen cuts whose view names none.
TURNS = ('push', 'pan-left', 'drift', 'pull', 'pan-right')


def vary(cuts: list[Cut]) -> list[Cut]:
    '''A view seen again comes back closer or wider, and moving another way.'''
    seen: dict[str, int] = {}
    for n, cut in enumerate(cuts):
        times = seen.get(cut.view.name, 0)
        seen[cut.view.name] = times + 1
        v = cut.view
        zoom = v.zoom * (1.0, 1.16, 1.07)[times % 3] if not isinstance(v.move, list) else v.zoom
        cut.view = replace(v, zoom=zoom, move=v.move or TURNS[n % len(TURNS)])
    return cuts


def fingerprint(value) -> str:
    return hashlib.sha1(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()[:16]


def describe(cut: Cut) -> dict:
    return {'view': asdict(cut.view) if cut.view else None, 'length': round(cut.length, 4), 'offset': round(cut.offset, 4), 'part': {**asdict(cut.part), 'items': None, 'index': 0}}


def clock(t: float) -> str:
    return f'{int(t // 60)}:{t % 60:05.2f}'


def stamp(t: float, sep: str) -> str:
    ms = int(round(t * 1000))
    return f'{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{sep}{ms % 1000:03}'


def subtitles(ep: Scene, tl: Timeline) -> str:
    '''An .srt file.'''
    out = []
    for s in tl.spoken:
        who = ep.person(s.line.who).name
        for a, b, text in s.captions:
            out.append(f'{len(out) + 1}\n{stamp(a, ",")} --> {stamp(b, ",")}\n{who + ": " if who else ""}{text}\n')
    return '\n'.join(out)


def webvtt(ep: Scene, tl: Timeline) -> str:
    '''The same for a web page's player.'''
    out = ['WEBVTT\n']
    for s in tl.spoken:
        who = ep.person(s.line.who).name
        for a, b, text in s.captions:
            text = text.replace('&', '&amp;').replace('<', '&lt;')
            out.append(f'{stamp(a, ".")} --> {stamp(b, ".")}\n{who + ": " if who else ""}{text}\n')
    return '\n'.join(out)


def transcript(ep: Scene, tl: Timeline) -> str:
    out = []
    for s in tl.spoken:
        who = ep.person(s.line.who).name
        out.append(f'**{who}:** {plain(s.line.text)}' if who else f'*{plain(s.line.text)}*')
    return '\n\n'.join(out) + '\n'


def split(text: str, most: int = 64) -> list[str]:
    '''Breaks a caption at sentences, then at commas, then between words.'''
    text = plain(text)
    if len(text) <= most * 1.25:
        return [text]
    parts = [text]
    for pattern in (r'(?<=[.!?\u2026])\s+', r'(?<=[,;:])\s+', r'\s+'):
        pieces = []
        for part in parts:
            if len(part) <= most * 1.25:
                pieces.append([part])
                continue
            rows: list[str] = []
            for bit in re.split(pattern, part):
                if rows and len(rows[-1]) + len(bit) < most:
                    rows[-1] += ' ' + bit
                else:
                    rows.append(bit)
            pieces.append(rows)
        parts = [p for rows in pieces for p in rows]
    return parts


def plain(text: str) -> str:
    return re.sub(r'\s+', ' ', text).strip()
