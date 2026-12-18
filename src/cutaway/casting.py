'''Where candidates for a voice come from: a model working from the description, or a recording
of someone who agreed to it. Recordings are in the models folder:

    library/voice-donations/*.wav   voices given to the public, CC0
    library/vctk/*.wav              speakers with many accents, CC BY 4.0
    library/*.json                  the pitch and words of each recording, once they're known
'''

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np

from . import config
from .model import SceneError, read_yaml
from .sound import SR, load, trim

#: name: what it is. These invent a voice from the description.
DESIGNERS = {
    'qwen': 'Qwen3-TTS, from the description',
    'voxcpm': 'VoxCPM2, from the description',
}
#: name: (folder, what it is, the credit it asks for). These are recordings of people.
LIBRARIES = {
    'donated': ('voice-donations', 'people who donated their voices', ''),
    'accents': ('vctk', 'people with many English accents', 'CSTR VCTK Corpus, University of Edinburgh, CC BY 4.0'),
}
#: Average speaking pitch, in Hz.
PITCHES = {'deep': (0, 120), 'low': (120, 165), 'middle': (165, 200), 'high': (200, 600)}


class CastingError(SceneError):
    pass


@dataclass
class Person:
    id: str
    path: Path
    pitch: float = 0.0
    age: int = 0
    sex: str = ''
    accent: str = ''
    place: str = ''

    @property
    def about(self) -> str:
        known = [x for x in (self.accent + (f' ({self.place})' if self.place else ''), self.sex, str(self.age or '')) if x]
        return ', '.join([*known, f'{self.pitch:.0f} Hz'])


def split(source: str) -> tuple[str, str]:
    '''donated:0a67 is one person in a library; a path is a recording, or a folder of them.'''
    name, _, one = source.partition(':')
    if name in DESIGNERS or name in LIBRARIES:
        return name, one
    p = Path(source).expanduser()
    if p.exists():
        return 'file', str(p)
    raise CastingError(f'no source called {source!r}; there is {", ".join([*DESIGNERS, *LIBRARIES])}, or a recording')


def installed(name: str) -> bool:
    if name in LIBRARIES:
        return any(folder(name).glob('*.wav'))
    from .voices import voice_python

    return voice_python(name).is_file()


def library() -> Path:
    return config.get('models') / 'library'


def folder(name: str) -> Path:
    return library() / LIBRARIES[name][0]


def recordings(name: str, where: str = '') -> dict[str, Path]:
    '''Each person's recording, the cleaned-up one when there are two.'''
    if name == 'file':
        p = Path(where)
        return {x.stem: x for x in ([p] if p.is_file() else sorted(x for x in p.iterdir() if x.suffix.lower() in ('.wav', '.flac', '.mp3')))}
    found: dict[str, Path] = {}
    for p in sorted(folder(name).glob('*.wav')):
        who = re.sub(r'(_0\d\d)?(_mic\d)?(_enhanced)?$', '', p.stem)
        if who not in found or p.stem.endswith('_enhanced'):
            found[who] = p
    return found


def pitch(x: np.ndarray, rate: int) -> float:
    '''The median pitch of speech in Hz, or 0 when there is none to measure.'''
    step = max(1, rate // 8000)
    x = x[: len(x) // step * step].reshape(-1, step).mean(axis=1)
    rate = rate / step
    size, low, high = int(rate * 0.05), int(rate / 400), int(rate / 65)
    if len(x) < size * 2:
        return 0.0
    loud = np.sqrt(np.mean(x**2)) * 0.7
    found = []
    for at in range(0, len(x) - size, size // 2):
        w = x[at : at + size] - x[at : at + size].mean()
        if np.sqrt(np.mean(w**2)) < loud:
            continue
        a = np.fft.irfft(np.abs(np.fft.rfft(w, size * 2)) ** 2)[:size] / np.arange(size, 0, -1)
        part = a[low:high]
        best = part.max()
        if best < 0.5 * a[0]:
            continue
        peaks = np.flatnonzero((part[1:-1] >= part[:-2]) & (part[1:-1] >= part[2:]) & (part[1:-1] > 0.9 * best)) + 1
        if len(peaks):
            found.append(rate / (low + peaks[0]))
    return float(np.median(found)) if found else 0.0


class Notes:
    '''What has been worked out about recordings, until one changes.'''

    def __init__(self, what: str):
        self.path = library() / f'{what}.json'
        self.data = json.loads(self.path.read_text(encoding='utf-8')) if self.path.is_file() else {}

    @staticmethod
    def key(p: Path) -> str:
        return f'{p.resolve()}@{p.stat().st_mtime_ns}'

    def get(self, p: Path):
        return self.data.get(self.key(p))

    def put(self, p: Path, value) -> None:
        self.data[self.key(p)] = value

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding='utf-8')


def band(words: str) -> tuple[float, float]:
    '''deep, low, middle or high, or a range such as 150-190.'''
    if not words:
        return 0, 1e9
    if words in PITCHES:
        return PITCHES[words]
    m = re.fullmatch(r'(\d+)-(\d+)', words)
    if not m or int(m[1]) >= int(m[2]):
        raise CastingError(f'pitch {words!r} should be {", ".join(PITCHES)}, or a range in Hz such as 150-190')
    return float(m[1]), float(m[2])


def accents() -> list[str]:
    return sorted({row[2] for row in speakers().values()})


def speakers() -> dict[str, list]:
    return read_yaml(Path(__file__).resolve().parent / 'data' / 'accents.yaml')


def people(name: str, where: str = '', pitched: str = '', accent: str = '', sex: str = '') -> list[Person]:
    '''Who is in a library, in an order that stays the same and mixes them up.'''
    if name in LIBRARIES and not installed(name):
        raise CastingError(f'{name} is not downloaded; scripts/install-voices.sh --library does that')
    if (accent or sex) and name != 'accents':
        raise CastingError(f'--accent and --sex are for accents: nobody wrote them down for {name}')
    if accent and accent.lower() not in (x.lower() for x in accents()):
        raise CastingError(f'no accent {accent!r}; there is {", ".join(accents())}')
    low, high = band(pitched)
    known, notes, out = speakers() if name == 'accents' else {}, Notes('pitch'), []
    found = recordings(name, where if name == 'file' else '')
    fresh = False
    for who, p in found.items():
        if name != 'file' and where and who != where:
            continue
        age, of, how, place = known.get(who) or (0, '', '', '')
        if accent and how.lower() != accent.lower() or sex and of != sex:
            continue
        hz = notes.get(p)
        if hz is None:
            hz = round(pitch(trim(load(p).mean(axis=1)), SR), 1)
            notes.put(p, hz)
            fresh = True
        if low <= hz < high:
            out.append(Person(who, p, hz, age, of, how, str(place or '')))
    if fresh:
        notes.save()
    if where and name != 'file' and not out:
        raise CastingError(f'nobody called {where} in {name}' if where not in found else f'{where} is outside that pitch or accent')
    return sorted(out, key=lambda x: hashlib.sha1(x.id.encode()).hexdigest())


def page(found: list[Person], count: int, number: int) -> list[Person]:
    '''The first COUNT people, or the next, so nobody is heard twice.'''
    if not found:
        raise CastingError('nobody there is like that')
    number = max(1, number)
    some = found[(number - 1) * count : number * count]
    if not some:
        raise CastingError(f'that is everyone: {len(found)} in all, {-(-len(found) // count)} times {count}')
    return some


def words(chosen: list[Person]) -> dict[str, str]:
    '''What each of them says in their recording, written down once.'''
    from .voices import run_worker

    notes = Notes('words')
    todo = [p for p in chosen if notes.get(p.path) is None]
    if todo:
        for p, done in zip(todo, run_worker('transcribe', [{'audio': str(x.path)} for x in todo])):
            notes.put(p.path, done['text'])
        notes.save()
    return {p.id: notes.get(p.path) for p in chosen}


def credit(made: Optional[str]) -> str:
    '''The credit a kept voice asks for.'''
    name = (made or '').partition(':')[0]
    return LIBRARIES[name][2] if name in LIBRARIES else ''
