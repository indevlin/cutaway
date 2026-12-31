"""What the window's forms show for project.yaml and scene.yaml, and how a form's values are written as YAML."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional

import yaml

#: A field left on none: nothing is written for it.
OMIT = object()


def empty(value: Any) -> bool:
    return value is OMIT or value is None or value == '' or value == [] or value == {}


# ── what fields there are ───────────────────────────────────────────────────────────────


@dataclass
class Node:
    label: str
    hint: str = ''

    def to_form(self, value: Any) -> Any:
        return value

    def from_form(self, value: Any) -> Any:
        return value


@dataclass
class Text(Node):
    long: bool = False


@dataclass
class Value(Node):
    """A word, or a number or list as YAML has it."""


@dataclass
class Number(Node):
    whole: bool = False


@dataclass
class Moment(Value):
    """Seconds, or end and end-0.5 for that long before the end."""


@dataclass
class Choice(Node):
    """A dropdown. options is a tuple, or the name of a list the window knows (views, cast, cards…)."""

    options: Any = ()
    free: bool = False  # a value that isn't listed can be typed


@dataclass
class Flag(Node):
    pass


@dataclass
class Numbers(Node):
    names: tuple = ('X', 'Y')


@dataclass
class Curve(Node):
    """[[time, value], …]; a time can be end-0.5."""


@dataclass
class Yaml(Node):
    """Anything, as YAML."""


@dataclass
class Group(Node):
    fields: tuple = ()
    summary: Optional[Callable[[Any, int], str]] = None
    open: bool = False
    #: fields that depend on the value, such as a card style's settings
    more: Optional[Callable[[Any, Any], tuple]] = None
    #: the field whose change brings different ``more``
    more_from: str = ''
    convert: tuple = ()  # (to_form, from_form)

    def keys(self) -> list[str]:
        return [k for k, _ in self.fields]

    def to_form(self, value: Any) -> Any:
        return self.convert[0](value) if self.convert else value

    def from_form(self, value: Any) -> Any:
        return self.convert[1](value) if self.convert else value


@dataclass
class Items(Node):
    item: Node = None
    add: str = 'Add'
    summary: Optional[Callable[[Any, int], str]] = None
    new: Optional[Callable[[Any], Any]] = None  # (the list so far) -> a new item
    open: bool = False
    single: bool = False  # one item may be written without the list around it

    def to_form(self, value: Any) -> Any:
        if value is None or value is OMIT or value is False:
            return []
        return value if isinstance(value, list) else [value]

    def from_form(self, value: Any) -> Any:
        if self.single and isinstance(value, list) and len(value) == 1 and not isinstance(value[0], (dict, list)):
            return value[0]
        return value


@dataclass
class Named(Node):
    """A mapping of names to items, in the order written."""

    item: Node = None
    add: str = 'Add'
    names: Any = ()  # suggested names: a tuple or a list the window knows
    summary: Optional[Callable[[str, Any], str]] = None
    new: Optional[Callable[[str], Any]] = None
    open: bool = False
    #: a list of names when no item has settings; a mapping otherwise
    as_list: bool = False

    def to_form(self, value: Any) -> Any:
        if isinstance(value, str):
            value = [value]
        if isinstance(value, list):
            value = {str(n): None for n in value}
        return value if isinstance(value, dict) else {}

    def from_form(self, value: Any) -> Any:
        if self.as_list and isinstance(value, dict) and all(empty(v) for v in value.values()):
            return list(value)
        return value


@dataclass
class Kind:
    name: str
    test: Callable[[Any], bool]
    node: Optional[Node] = None  # None: nothing is written


@dataclass
class Variant(Node):
    """One of several shapes, picked from a dropdown."""

    kinds: tuple = ()
    summary: Optional[Callable[[Any, int], str]] = None

    def kind_of(self, value: Any) -> Kind:
        return next((k for k in self.kinds if k.test(value)), self.kinds[0])


# ── how things are summed up in a folded heading ────────────────────────────────────────


def clip(text: Any, n: int = 70) -> str:
    text = ' '.join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + '…'


LINE_KEYS = ('say', 'at', 'gap', 'take', 'view', 'for', 'length')
_WHO = re.compile(r'^([A-Za-z*][\w-]*)\s*(?:\(([\w -]+)\))?$')


def speaker(line: dict) -> Optional[str]:
    return next((str(k) for k in line if str(k) not in LINE_KEYS and str(k) not in ('pause', 'cut', 'sound')), None)


def line_summary(value: Any, n: int) -> str:
    if not isinstance(value, dict):
        return clip(value)
    if 'pause' in value:
        return f'Pause, {value["pause"]} s'
    if 'cut' in value:
        return f'Cut to {value["cut"]}' + (f' for {value["for"]} s' if 'for' in value else '')
    if 'sound' in value:
        s = value['sound']
        return f'Sound: {s.get("name", "") if isinstance(s, dict) else s}'
    who = speaker(value)
    return f'{who}: {clip(value.get(who, ""))}' if who else 'Line'


def part_summary(value: Any, n: int) -> str:
    if isinstance(value, str):
        return f'{n + 1}. {value} card'
    if not isinstance(value, dict):
        return f'{n + 1}.'
    shows = ''
    if 'view' in value:
        shows = f'view {value["view"]}' if isinstance(value['view'], str) else 'a view of its own'
    elif 'talk' in value:
        talk = value['talk'] if isinstance(value['talk'], list) else [value['talk']]
        shows = f'conversation, {len(talk)} views'
    elif 'card' in value:
        shows = f'card {value["card"]}'
    lines = [i for i in value.get('lines') or [] if isinstance(i, dict) and speaker(i)]
    bits = [b for b in (shows, f'{len(lines)} line{"s" * (len(lines) != 1)}' if lines else '') if b]
    return f'{n + 1}. {value.get("name", "")}' + (f'   {", ".join(bits)}' if bits else '')


def sound_summary(value: Any, n: int) -> str:
    if isinstance(value, dict):
        return clip(value.get('name', '') or value.get('sound', '')) + (f' at {value["at"]} s' if 'at' in value else '')
    return clip(value)


def view_summary(name: str, value: Any) -> str:
    if isinstance(value, dict):
        bits = [str(value.get('shot', '') or (f'like {value["like"]}' if value.get('like') else ''))]
        who = value.get('who')
        if who:
            bits.append(', '.join(who) if isinstance(who, list) else str(who))
        return f'{name}   {"   ".join(b for b in bits if b)}'
    return name


def card_summary(name: str, value: Any) -> str:
    style = value.get('style') if isinstance(value, dict) else ''
    return f'{name}   {style}' if style else name


# ── project.yaml and scene.yaml ─────────────────────────────────────────────────────────

WAYS = ('cut', 'fade', 'whip')
CAPTIONS = ('burn', 'file', 'none')
FACES = ('seen', 'hidden')
FILTERS = ('helmet', 'radio', 'tannoy')
KINDS = ('Talk', 'Workshop')

LOOK = Group(
    'Look',
    fields=(
        ('shake', Number('Camera shake', 'Pixels of drift; 0 is a tripod')),
        ('vignette', Number('Vignette', 'Darker corners, 0 to 1')),
        ('contrast', Number('Contrast', '1 is as it is')),
        ('warmth', Number('Warmth', 'Below 0 is cooler')),
        ('lift', Number('Lift', 'Raises the darkest parts')),
        ('caption_size', Number('Caption size', 'Pixels at 1080p', whole=True)),
        ('caption_bottom', Number('Caption height', 'Percent of the picture from the bottom')),
    ),
)
PACE = Group(
    'Pace',
    fields=(
        ('gap', Number('Gap between lines', 'Seconds')),
        ('lead', Number('Before the first line', 'Seconds')),
        ('tail', Number('After the last line', 'Seconds')),
        ('hold_seen', Number('Hold on a face', 'Seconds before cutting away from someone talking')),
        ('hold_hidden', Number('Hold on a hidden face', 'The same, for masks and helmets')),
        ('reading', Number('Reading speed', 'Characters a second, for lines with no voice')),
        ('shortest', Number('Shortest cut', 'Seconds')),
        ('early', Number('Cut early', 'How far a cut leads the speaker, in seconds')),
    ),
)
SOUND = Group(
    'Sound',
    fields=(
        ('room', Choice('Room', 'The background sound', options='rooms')),
        ('loudness', Number('Loudness', 'LUFS; -16 for most places')),
        ('room_level', Number('Room level', '1 is as it is')),
        ('voice_level', Number('Voice level', '1 is as it is')),
    ),
)
FONTS = Group(
    'Fonts',
    fields=(
        ('captions', Text('Captions', '.ttf or .otf; left out, Cutaway has its own')),
        ('titles', Text('Titles')),
        ('credits', Text('Credits')),
    ),
)

FRAMING = (
    ('focus', Numbers('Focus', 'Where the camera points: percent across and down', names=('across', 'down'))),
    ('zoom', Number('Zoom', '1 is the whole picture')),
    ('roll', Number('Roll', 'Degrees of tilt')),
)
STEP = Group(
    'Step',
    fields=(('at', Number('At', 'Seconds')), *FRAMING),
    summary=lambda v, n: f'{v.get("at", 0) if isinstance(v, dict) else ""} s',
    convert=(
        lambda v: {'at': v[0], **(v[1] or {})} if isinstance(v, list) and len(v) == 2 else (v or {}),
        lambda v: [v.pop('at', 0), v] if isinstance(v, dict) else v,
    ),
)
MOVE = Variant(
    'Move',
    'How the camera moves',
    kinds=(
        Kind('none', lambda v: empty(v)),
        Kind('A move', lambda v: isinstance(v, str), Choice('Move', options='moves')),
        Kind(
            'Steps',
            lambda v: isinstance(v, list),
            Items(
                'Steps',
                'Framings it goes through; what a step leaves out stays as it was',
                item=STEP,
                add='Add a step',
                summary=STEP.summary,
                new=lambda so_far: [len(so_far) * 2, {}],
            ),
        ),
    ),
)
CUTOUT = Group(
    'Cut-out',
    'Lifts someone off the background',
    fields=(
        ('box', Numbers('Box', 'Percent of the picture, snug around them', names=('left', 'top', 'right', 'bottom'))),
        ('bokeh', Number('Blur behind', 'How much what is behind them is blurred')),
        ('sway', Number('Sway', 'Degrees they lean, very slowly')),
        ('move', Numbers('Drift', 'Each second: percent right, percent down, growth', names=('right', 'down', 'growth'))),
        ('mask', Text('Mask', 'A picture of your own, white where they are')),
    ),
    convert=(lambda v: v if isinstance(v, dict) else {}, lambda v: v),
)
SHAPE = Group('', fields=FRAMING)


def view_fields(own_name: bool = False) -> tuple:
    return (
        ('like', Choice('Like', 'Start from another view and change some of it', options='views')),
        ('shot', Choice('Picture', 'A file name, or a part of one that matches one picture', options='shots', free=True)),
        (
            'who',
            Items('Who', 'Who is in it; none for objects and places', item=Choice('Who', options='cast', free=True), add='Add someone', single=True),
        ),
        *FRAMING,
        ('move', MOVE),
        ('amount', Number('Amount', 'How far it moves; 1 is normal')),
        ('shake', Number('Shake', 'Held-camera drift in pixels; 0 is a tripod')),
        ('loose', Flag('Loose', "The camera may look past the picture's edge")),
        ('cutout', CUTOUT),
        ('tall', Group('Upright films', 'What differs in upright films', fields=FRAMING)),
        ('square', Group('Square films', 'What differs in square films', fields=FRAMING)),
    )


VIEW = Group('View', fields=view_fields())
VIEWS = Named(
    'Views', 'Framings of pictures, by name', item=VIEW, add='Add a view', summary=view_summary, new=lambda name: {'shot': ''}, names='views'
)

SOUND_ITEM = Group(
    'Sound',
    fields=(
        ('name', Choice('Sound', 'A built-in sound or an audio file', options='sounds', free=True)),
        ('at', Moment('At', 'Seconds into the part, or end-0.5 for half a second before its end')),
        ('gain', Number('Gain', '1 is as it is')),
        ('pan', Number('Pan', '-1 left to 1 right')),
    ),
    summary=sound_summary,
    convert=(lambda v: {'name': v} if isinstance(v, str) else (v or {}), lambda v: v),
)
SOUNDS = Items('Sounds', item=SOUND_ITEM, add='Add a sound', summary=sound_summary, new=lambda so_far: {'name': '', 'at': 0})


def over_summary(value: Any, n: int) -> str:
    if isinstance(value, str):
        return clip(value)
    if not isinstance(value, dict):
        return f'Over {n + 1}'
    return clip(str(value.get('file') or value.get('effect') or f'Over {n + 1}')) + (f' at {value["at"]} s' if 'at' in value else '')


OVER_ITEM = Group(
    'Over',
    fields=(
        ('file', Choice('Clip', 'A video clip or picture: beside the scene, in its clips/, or in global/clips/', options='clips', free=True)),
        ('effect', Choice('Or an effect', 'Drawn by Cutaway, in place of a clip', options='overs')),
        ('at', Moment('At', 'Seconds into the part, or end-0.5 for half a second before its end')),
        ('for', Moment('For', "Seconds; without it, a clip's own length, a flash's half second, else to the part's end")),
        ('blend', Choice('Blend', 'screen or add for a clip shot on black: sparks, flares, smoke', options=('normal', 'screen', 'add', 'multiply'))),
        ('opacity', Value('Opacity', '0 to 1, or [[time, value], …]')),
        ('box', Value('Box', '[left, top, width, height] in percent; none is the whole frame')),
        ('fade', Number('Fade', 'Seconds in and out')),
        ('loop', Flag('Loop', 'Plays again from the start until it ends')),
        ('skip', Number('Skip', 'Seconds into the clip it starts from')),
        ('speed', Number('Speed', '1 is as it was made')),
        ('color', Text('Colour', '#rrggbb or a name from palette: flash and tint')),
        ('amount', Value('Amount', 'How strong an effect is: 0 to 1, or [[time, value], …]')),
    ),
    summary=over_summary,
    convert=(lambda v: ({'effect': v} if v in _overs() else {'file': v}) if isinstance(v, str) else (v or {}), lambda v: v),
)


def _overs() -> list[str]:
    from .overlays import KINDS

    return list(KINDS)


OVERS = Items('Over', 'Clips, pictures and effects laid over the picture', item=OVER_ITEM, add='Add a layer', summary=over_summary, new=lambda so_far: {'effect': 'flash', 'at': 0})
MUSIC_ITEM = Group(
    'Track',
    fields=(
        ('file', Choice('File', 'An audio file beside the scene, in the project or in sounds/', options='audio', free=True)),
        ('start', Choice('From', 'The first part it plays under; none for the first', options='parts')),
        ('end', Choice('To', 'The last part it plays under; none for the last', options='parts')),
        ('level', Number('Level', '0.35 sits under the voices')),
        ('fade', Number('Fade', 'Seconds in and out')),
        ('skip', Number('Skip', 'Seconds into the track it starts from')),
        ('loop', Flag('Loop', 'Plays again from the top when it runs out')),
        ('duck', Number('Duck', 'How far it drops under the voices: 0 not at all, 1 to silence')),
    ),
    summary=lambda v, n: str((v or {}).get('file') or 'a track') if isinstance(v, dict) else str(v or 'a track'),
    convert=(lambda v: {'file': v} if isinstance(v, str) else (v or {}), lambda v: v),
)
MUSIC = Items('Music', 'Tracks laid under parts, quieter while anyone speaks', item=MUSIC_ITEM, add='Add a track', new=lambda so_far: {'file': ''})


def _line_in(v: Any) -> dict:
    v = dict(v or {})
    who = speaker(v)
    out = {}
    if who is not None:
        m = _WHO.match(who)
        out = {'who': m.group(1) if m else who, 'mood': ((m.group(2) or '').strip() if m else '')}
        out['text'] = v.pop(who)
    return {**out, **v}


def _line_out(v: dict) -> dict:
    v = dict(v)
    who, mood = v.pop('who', '') or '*', v.pop('mood', '')
    text = v.pop('text', '')
    return {f'{who} ({mood})' if mood else who: '' if text is OMIT else text, **v}


def _sound_in(v: Any) -> dict:
    v = dict(v or {})
    s = v.pop('sound', '')
    return {**(s if isinstance(s, dict) else {'name': s}), **v}


def _sound_out(v: dict) -> dict:
    v = dict(v)
    return {'sound': v.pop('name', ''), **v}


LINE = Variant(
    'Line',
    kinds=(
        Kind(
            'Line',
            lambda v: isinstance(v, dict) and speaker(v) is not None,
            Group(
                'Line',
                fields=(
                    ('who', Choice('Who', 'Who says it; * is the station speaker', options='speakers', free=True)),
                    ('mood', Choice('Mood', 'A mood their voice has', options='moods', free=True)),
                    ('text', Text('Words', 'What the caption shows', long=True)),
                    ('say', Text('Say', 'Spoken differently from the caption, or a recording in lines/')),
                    ('take', Number('Take', 'Another reading of the same words', whole=True)),
                    ('at', Moment('At', 'Seconds into the part, or end-0.5 for half a second before its end')),
                    ('gap', Number('Gap', 'Seconds of silence before it')),
                    ('for', Number('Lasts', 'Seconds, when it has no voice')),
                    ('view', Choice('Cut to', 'In a conversation, the view for this line', options='views')),
                ),
                convert=(_line_in, _line_out),
            ),
        ),
        Kind(
            'Pause',
            lambda v: isinstance(v, dict) and 'pause' in v,
            Group(
                'Pause',
                fields=(
                    ('pause', Number('Seconds')),
                    ('view', Choice('Cut to', 'In a conversation, a view to show', options='views')),
                ),
            ),
        ),
        Kind(
            'Cut',
            lambda v: isinstance(v, dict) and 'cut' in v,
            Group(
                'Cut',
                fields=(
                    ('cut', Choice('View', 'A silent cut to it', options='views')),
                    ('for', Number('For', 'Seconds')),
                ),
            ),
        ),
        Kind('Sound', lambda v: isinstance(v, dict) and 'sound' in v, Group('Sound', fields=SOUND_ITEM.fields, convert=(_sound_in, _sound_out))),
    ),
    summary=line_summary,
)


def _new_line(so_far: list, ctx: Any = None) -> dict:
    last = next((speaker(i) for i in reversed(so_far) if isinstance(i, dict) and speaker(i)), None)
    return {(last or '*'): ''}


LINES = Items('Lines', 'Dialogue, pauses, cuts and sounds, in order', item=LINE, add='Add a line', summary=line_summary, new=_new_line)
WAYS_IN = Choice('In', 'How it starts', options=WAYS)
WAYS_OUT = Choice('Out', 'How it ends', options=WAYS)
CURVE_HINT = 'Times are seconds; end-0.5 is half a second before the end'


def part_fields(kind: str) -> tuple:
    shows = {
        'view': (
            (
                'view',
                Variant(
                    'View',
                    'One view throughout',
                    kinds=(
                        Kind('none', lambda v: empty(v)),
                        Kind('A view', lambda v: isinstance(v, str), Choice('View', options='views')),
                        Kind('Its own', lambda v: isinstance(v, dict), VIEW),
                    ),
                ),
            ),
            ('move', MOVE),
            ('amount', Number('Amount', 'How far it moves; 1 is normal')),
            ('shake', Number('Shake', 'Pixels; 0 is a tripod')),
        ),
        'talk': (
            (
                'talk',
                Items('Views', 'It cuts between these', item=Choice('View', options='views'), add='Add a view', single=True, new=lambda so_far: ''),
            ),
            ('establish', Flag('Open wide', 'Opens on a view with more than one person')),
        ),
        'card': (('card', Choice('Card', 'black, or a card from project.yaml', options='cards')),),
    }[kind]
    return (
        ('name', Text('Name')),
        *shows,
        ('lines', LINES),
        ('sounds', SOUNDS),
        ('for', Number('At least', 'Seconds; without it, as long as its lines')),
        ('lead', Number('Before the lines', 'Seconds')),
        ('tail', Number('After the lines', 'Seconds')),
        ('in', WAYS_IN),
        ('out', WAYS_OUT),
        ('effect', Choice('Effect', options='effects')),
        ('over', OVERS),
        ('room', Choice('Room', 'The background sound', options='rooms')),
        ('level', Curve('Room level', CURVE_HINT)),
        ('muffle', Curve('Muffle', CURVE_HINT)),
        ('blur', Curve('Blur', 'Pixels. ' + CURVE_HINT)),
        ('double', Curve('Double vision', 'Pixels. ' + CURVE_HINT)),
        ('eyes', Curve('Eyelids', '0 shut, 1 open. ' + CURVE_HINT)),
        ('dim', Curve('Dim', CURVE_HINT)),
        ('light', Curve('Failing lamp', CURVE_HINT)),
        (
            'only',
            Items('Only for', 'Targets it is in; none is all', item=Choice('Target', options='targets', free=True), add='Add a target', single=True),
        ),
        (
            'except',
            Items('Not for', 'Targets it is left out of', item=Choice('Target', options='targets', free=True), add='Add a target', single=True),
        ),
    )


def _part_in(v: Any) -> Any:
    return {'name': f'{v}-card', 'card': v} if isinstance(v, str) else (v or {})


def _card_out(v: dict) -> Any:
    return v['card'] if set(v) == {'name', 'card'} and v['name'] == f'{v["card"]}-card' else v


PART = Variant(
    'Part',
    kinds=(
        Kind('One view', lambda v: isinstance(v, dict) and 'view' in v, Group('Part', fields=part_fields('view'), convert=(_part_in, lambda v: v))),
        Kind('Conversation', lambda v: isinstance(v, dict) and 'talk' in v, Group('Part', fields=part_fields('talk'))),
        Kind(
            'Card',
            lambda v: isinstance(v, str) or (isinstance(v, dict) and 'card' in v),
            Group('Part', fields=part_fields('card'), convert=(_part_in, _card_out)),
        ),
    ),
    summary=part_summary,
)


def _new_part(so_far: list) -> dict:
    names = {p.get('name') for p in so_far if isinstance(p, dict)}
    n = len(so_far) + 1
    while f'part-{n}' in names:
        n += 1
    return {'name': f'part-{n}', 'view': ''}


PARTS = Items(
    'Parts', 'In order; each is a view, a conversation or a card', item=PART, add='Add a part', summary=part_summary, new=_new_part, open=True
)


def _style_settings(value: Any, ctx: Any) -> tuple:
    """A card style's own settings, with its defaults shown."""
    style = value.get('style') if isinstance(value, dict) else None
    known = ctx.style_vars(style) if ctx is not None and style else {}
    out = []
    for key, default in known.items():
        if key in ('behind',):
            continue
        hint = f'Left out: {clip(default, 50)}' if default not in (None, '') else ''
        out.append(
            (key, (Value if default is None or isinstance(default, (str, int, float, bool)) else Yaml)(key.replace('_', ' ').capitalize(), hint))
        )
    return tuple(out)


CARD = Group(
    'Card',
    fields=(
        ('style', Choice('Style', 'The look; each has settings of its own', options='styles')),
        ('for', Number('Lasts', 'Seconds; 4 when left out')),
        ('sounds', SOUNDS),
        (
            'behind',
            Variant(
                'Behind it',
                'A picture behind the words',
                kinds=(
                    Kind('none', lambda v: empty(v)),
                    Kind('A view', lambda v: isinstance(v, str), Choice('View', options='views')),
                    Kind('Its own', lambda v: isinstance(v, dict), VIEW),
                ),
            ),
        ),
    ),
    more=_style_settings,
    more_from='style',
)
CARDS = Named(
    'Cards',
    'Pictures made of words: titles and credits',
    item=CARD,
    add='Add a card',
    summary=card_summary,
    new=lambda name: {'style': 'plain'},
    names='cards',
)

PERSON = Group(
    'Person',
    fields=(
        ('name', Text('Name', 'Shown in captions')),
        ('color', Text('Colour', 'For captions, as #rrggbb')),
        ('face', Choice('Face', 'hidden for masks and helmets', options=FACES)),
        ('filter', Choice('Voice filter', options=FILTERS)),
        ('scratch', Text('Placeholder voice', 'Spoken until a voice is made, such as en-us+m3')),
        ('look', Choice('Look', "One of their character's looks", options='looks', free=True)),
        ('role', Text('Role', 'On the cast list')),
        ('about', Text('About', 'On the cast list', long=True)),
        ('portrait', Text('Portrait', 'A picture for the cast list')),
        ('listed', Flag('Listed', 'On the cast list with films')),
    ),
)
CAST = Named(
    'Cast',
    'Who speaks or is seen',
    item=PERSON,
    add='Add someone',
    summary=lambda n, v: f'{n}   {v.get("name", "")}' if isinstance(v, dict) else n,
    new=lambda name: {'name': name.capitalize()},
    names='cast',
)

TARGET = Group(
    'Target',
    fields=(
        ('size', Numbers('Size', 'Width and height in pixels, both even', names=('width', 'height'))),
        ('fps', Number('Frames a second', whole=True)),
        ('captions', Choice('Captions', options=CAPTIONS)),
        ('service', Choice('Uploaded to', options=('youtube', 'twitch', 'tiktok', 'instagram'), free=True)),
        ('longest', Number('Longest', 'Seconds; longer films are flagged')),
        ('why', Text('Why', 'What happens past the longest')),
        ('about', Text('About')),
        ('look', LOOK),
        ('views', Named('Views', "Changes to views in this target's films", item=Group('View', fields=FRAMING), add='Change a view', names='views')),
    ),
)
TARGETS = Named(
    'Targets', 'What films are for; the first is the main one', item=TARGET, add='Add a target', names='targets', as_list=True, new=lambda name: None
)

KEYS = Named('', item=Text('Value'), add='Add')


def pairs(label: str, hint: str, add: str, value_label: str, value_hint: str = '', names: Any = ()) -> Named:
    return Named(label, hint, item=Text(value_label, value_hint), add=add, names=names)


def ends(label: str, hint: str) -> Variant:
    return Variant(
        label,
        hint,
        kinds=(
            Kind('none', lambda v: v is None or v is OMIT),
            Kind('Leave them out', lambda v: v is False or v == []),
            Kind('These', lambda v: bool(v), Items(label, item=Choice('Card or part', options='cards', free=True), add='Add a card')),
        ),
    )


PROJECT = Group(
    'project.yaml',
    fields=(
        ('name', Text('Name')),
        ('subtitle', Text('Subtitle')),
        ('targets', TARGETS),
        ('size', Numbers('Size', 'With no targets: width and height', names=('width', 'height'))),
        ('fps', Number('Frames a second', whole=True)),
        ('captions', Choice('Captions', 'burn into the picture, a file beside the film, or none', options=CAPTIONS)),
        ('fonts', FONTS),
        ('cast', CAST),
        ('channels', pairs('Channels', 'Where films are uploaded', 'Add a channel', 'Address', names=('youtube', 'twitch', 'tiktok', 'instagram'))),
        ('views', VIEWS),
        ('pronounce', pairs('Pronounce', 'Words spoken differently from how they are written', 'Add a word', 'Spoken')),
        ('look', LOOK),
        ('pace', PACE),
        ('sound', SOUND),
        ('palette', pairs('Palette', 'Names for colours, to use in cards', 'Add a colour', 'Colour', '#rrggbb')),
        ('cards', CARDS),
        (
            'opening',
            Items('Opening', "Cards, or any parts, before every scene's own", item=Choice('Card', options='cards', free=True), add='Add a card'),
        ),
        ('closing', Items('Closing', 'And after', item=Choice('Card', options='cards', free=True), add='Add a card')),
    ),
)

SCENE_TARGETS = Variant(
    'Targets',
    "Replaces the project's",
    kinds=(
        Kind('none', lambda v: empty(v)),
        Kind('These', lambda v: bool(v), TARGETS),
    ),
)

SCENE = Group(
    'scene.yaml',
    fields=(
        ('title', Text('Title')),
        ('number', Number('Number', 'Its place in the project', whole=True)),
        ('description', Text('Description', 'Goes with the film', long=True)),
        ('tags', Items('Tags', item=Text('Tag'), add='Add a tag')),
        ('targets', SCENE_TARGETS),
        ('captions', Choice('Captions', "Replaces the project's", options=CAPTIONS)),
        ('cast', Named('Cast', "Laid over the project's", item=PERSON, add='Add someone', names='cast', summary=CAST.summary, new=lambda name: {})),
        ('views', VIEWS),
        ('parts', PARTS),
        ('music', MUSIC),
        ('cards', Named('Cards', "Laid over the project's", item=CARD, add='Add a card', summary=card_summary, names='cards', new=lambda name: {})),
        ('palette', pairs('Palette', "Laid over the project's", 'Add a colour', 'Colour', '#rrggbb')),
        ('look', LOOK),
        ('pace', PACE),
        ('sound', SOUND),
        ('fonts', FONTS),
        ('pronounce', pairs('Pronounce', "Laid over the project's", 'Add a word', 'Spoken')),
        ('opening', ends('Opening', "Replaces the project's")),
        ('closing', ends('Closing', "Replaces the project's")),
    ),
)

SCHEMAS = {'scene.yaml': SCENE, 'project.yaml': PROJECT}


# ── comments ────────────────────────────────────────────────────────────────────────────


def comments(text: str) -> int:
    """How many comments the YAML has; a form can't keep them."""
    spans = []
    try:
        for tok in yaml.scan(text):
            if isinstance(tok, yaml.ScalarToken):
                spans.append((tok.start_mark.index, tok.end_mark.index))
    except yaml.YAMLError:
        return 0
    n = 0
    for m in re.finditer(r'(?:^|(?<=\s))#', text):
        if not any(a <= m.start() < b for a, b in spans):
            n += 1
    return n


# ── writing ─────────────────────────────────────────────────────────────────────────────

WIDTH = 100


def scalar(value: Any) -> str:
    style = '"' if isinstance(value, str) and ('\n' in value or '\t' in value) else None
    text = yaml.safe_dump(value, default_flow_style=True, default_style=style, width=10**6, allow_unicode=True).strip()
    return text.removesuffix('...').strip()


def inside(value: Any) -> str:
    """A scalar inside [ ] or { }, quoted where it has to be."""
    text = scalar(value)
    if isinstance(value, str):
        try:
            same = yaml.safe_load(f'[{text}]') == [value]
        except yaml.YAMLError:
            same = False
        if not same:
            text = (
                scalar(value)
                if text[:1] in '\'"'
                else yaml.safe_dump(value, default_style='"', width=10**6, allow_unicode=True).strip().removesuffix('...').strip()
            )
    return text


def flow(value: Any) -> str:
    if isinstance(value, dict):
        return '{' + ', '.join(f'{inside(k)}: {flow(v)}' for k, v in value.items()) + '}'
    if isinstance(value, list):
        return '[' + ', '.join(flow(v) for v in value) + ']'
    return inside(value)


#: keys whose values are always blocks
BLOCK = {'parts', 'lines', 'cast', 'views', 'cards', 'targets', 'channels', 'palette', 'pronounce', 'music'}


def compact(value: Any, key: str, room: int) -> Optional[str]:
    """A value on one line, where that reads well."""
    if not isinstance(value, (dict, list)):
        return scalar(value)
    if not value:
        return '{}' if isinstance(value, dict) else '[]'
    if key in BLOCK:
        return None
    text = flow(value)
    return text if len(text) <= room and '\n' not in text else None


def emit(value: Any, indent: int = 0, key: str = '') -> list[str]:
    pad = ' ' * indent
    out: list[str] = []
    if isinstance(value, dict):
        for k, v in value.items():
            head = f'{pad}{scalar(k)}:'
            if v is None:
                out.append(head)
                continue
            one = compact(v, str(k), WIDTH - len(head) - 1)
            if one is not None:
                out.append(f'{head} {one}')
            else:
                out.append(head)
                out.extend(emit(v, indent + 2, str(k)))
        return out
    if isinstance(value, list):
        for v in value:
            one = None if key in ('parts', 'lines') and isinstance(v, dict) else compact(v, '', WIDTH - indent - 2)
            if one is not None:
                out.append(f'{pad}- {one}')
                continue
            inner = emit(v, indent + 2, key if isinstance(v, dict) else '')
            out.append(f'{pad}- {inner[0].lstrip()}' if inner else f'{pad}- {{}}')
            out.extend(inner[1:])
        return out
    return [pad + scalar(value)]


def dump(data: dict) -> str:
    """YAML that reads like a person wrote it: big blocks apart, small values on one line."""
    lines = emit(data)
    out = []
    for n, line in enumerate(lines):
        if n and not line.startswith(' ') and (lines[n - 1].startswith(' ') or line.rstrip().endswith(':')):
            out.append('')
        out.append(line)
    text = '\n'.join(out) + '\n'
    try:
        same = yaml.safe_load(text) == data
    except yaml.YAMLError:
        same = False
    if not same:
        text = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=WIDTH)
    return text


def ordered(written: list, schema_keys: list, values: dict) -> dict:
    """The keys in the order they were written; a new one before the next the form has, else after the one before it."""
    order = [k for k in written if k in values]
    for k in values:
        if k in order:
            continue
        if k not in schema_keys:
            order.append(k)
            continue
        n = schema_keys.index(k)
        after = max((order.index(b) + 1 for b in schema_keys[:n] if b in order), default=0)
        before = min((order.index(a) for a in schema_keys[n + 1 :] if a in order), default=len(order))
        order.insert(min(after, before), k)
    return {k: values[k] for k in order}


# ── what the dropdowns offer ────────────────────────────────────────────────────────────



class Known:
    """The names a project's dropdowns offer. current() is the form's value as it is now."""

    def __init__(
        self, project: Optional[Any], scene: Optional[Any] = None, current: Optional[Callable[[], dict]] = None, project_data: Optional[dict] = None
    ):
        from pathlib import Path

        self.project = Path(project) if project else None
        self.scene = Path(scene) if scene else None
        self.current = current or (lambda: {})
        self._project_data = project_data
        self._cache: dict[str, list] = {}

    def project_data(self) -> dict:
        if self.scene is None:
            return self.current() or {}
        if self._project_data is None:
            try:
                self._project_data = yaml.safe_load((self.project / 'project.yaml').read_text(encoding='utf-8')) or {}
            except (OSError, yaml.YAMLError, AttributeError):
                self._project_data = {}
        return self._project_data if isinstance(self._project_data, dict) else {}

    def scene_data(self) -> dict:
        return (self.current() or {}) if self.scene is not None else {}

    def characters(self) -> dict:
        if 'characters' not in self._cache:
            from . import characters

            try:
                self._cache['characters'] = characters.everyone(self.project) if self.project else {}
            except Exception:  # a broken character.yaml is reported elsewhere
                self._cache['characters'] = {}
        return self._cache['characters']

    def _files(self, kind: str) -> list[str]:
        if kind in self._cache:
            return self._cache[kind]
        from .layout import listed, place
        from .model import IMAGES

        if kind in ('sounds', 'clips'):
            self._cache[kind] = listed(self.project, self.scene, kind)
            return self._cache[kind]
        exts = IMAGES
        folders = []
        if self.scene:
            folders += [self.scene, self.scene / 'shots']
        if self.project:
            folders += [self.project, place(self.project, 'shots')]
            if kind == 'shots':
                for who in self.characters():
                    d = place(self.project, 'characters') / who
                    folders += [d, d / 'shots', *sorted((d / 'looks').glob('*'))] if d.is_dir() else []
        seen: list[str] = []
        for folder in folders:
            if folder.is_dir():
                for p in sorted(folder.iterdir()):
                    name = p.stem if kind == 'shots' else p.name
                    if p.suffix.lower() in exts and name not in seen:
                        seen.append(name)
        self._cache[kind] = seen
        return seen

    @staticmethod
    def _keys(*sources: Any) -> list[str]:
        out: list[str] = []
        for source in sources:
            if isinstance(source, str):
                source = [source]
            for k in source or ():
                if str(k) not in out:
                    out.append(str(k))
        return out

    def options(self, name: str) -> list[str]:
        p, s = self.project_data(), self.scene_data()
        if name in ('cast', 'speakers'):
            out = self._keys(self.characters(), p.get('cast'), s.get('cast'))
            return [*out, '*'] if name == 'speakers' else out
        if name == 'views':
            from . import characters

            theirs = []
            for c in self.characters().values():
                try:
                    theirs += list(characters.raw_views(c, ''))
                except Exception:
                    pass
            return self._keys(
                theirs, p.get('views') if isinstance(p.get('views'), dict) else {}, s.get('views') if isinstance(s.get('views'), dict) else {}
            )
        if name == 'cards':
            return self._keys(
                ['black'], p.get('cards') if isinstance(p.get('cards'), dict) else {}, s.get('cards') if isinstance(s.get('cards'), dict) else {}
            )
        if name == 'targets':
            from . import targets

            own = p.get('targets')
            return self._keys(list(targets.BUILT_IN), own if isinstance(own, (list, dict, str)) else [])
        if name == 'styles':
            from . import styles

            return sorted(styles.available(self.project))
        if name == 'effects':
            from .picture import EFFECTS

            return list(EFFECTS)
        if name == 'rooms':
            from .sound import ROOMS

            return [*ROOMS, 'none']
        if name == 'moves':
            from .camera import MOVES

            return list(MOVES)
        if name == 'sounds':
            from .sound import SOUNDS

            return [*SOUNDS, *self._files('sounds')]
        if name == 'shots':
            return self._files('shots')
        if name == 'audio':
            return self._files('sounds')
        if name == 'clips':
            return self._files('clips')
        if name == 'overs':
            from .overlays import KINDS

            return list(KINDS)
        if name == 'parts':
            return [str(x.get('name')) for x in s.get('parts') or [] if isinstance(x, dict) and x.get('name')]
        if name == 'looks':
            return self._keys(['plain'], *[c.looks for c in self.characters().values()])
        if name == 'moods':
            return self._moods()
        return []

    def _moods(self) -> list[str]:
        if 'moods' not in self._cache:
            from .model import voice_folder

            out: list[str] = []
            for who in self.options('cast'):
                try:
                    data = yaml.safe_load((voice_folder(self.project, who) / 'voice.yaml').read_text(encoding='utf-8')) or {}
                except (OSError, yaml.YAMLError, TypeError):
                    continue
                out = self._keys(out, list(data.get('moods') or {}))
            self._cache['moods'] = out
        return self._cache['moods']

    def style_vars(self, style: str) -> dict:
        from . import styles

        try:
            return dict(styles.read(str(style), self.project).get('vars') or {})
        except Exception:  # an unknown style has no settings to offer
            return {}
