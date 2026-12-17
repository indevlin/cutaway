'''Character voices and the lines they speak. A voice is in its project's voices/, or in the
root's voices/ where every project can use it; a project's own comes first.

    voices/nyah/voice.yaml      who she is, in words, and the text of each clip
    voices/nyah/calm.wav        the clip every calm line is spoken from
    voices/nyah/annoyed.wav     the same voice in another mood

Spoken lines are kept in the scene's lines/ folder, named by what went into them, so a
line is only made again when its words, mood, take or clip change.
'''

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

import yaml

from . import config
from .identity import SLUG
from .model import Scene, SceneError, Line, read_yaml
from .sound import SR, load, save, trim

WORKER = Path(__file__).resolve().parent / 'voice_worker.py'
HOME_MOOD = 'calm'
SIZE = '1.7B'
MATCH = 0.75


class VoiceError(RuntimeError):
    pass


def voice_python() -> Path:
    '''The Python that has the speech model.'''
    return config.voice_env() / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def worker_env() -> dict[str, str]:
    return {**os.environ, 'HF_HOME': str(config.get('models'))}


def run_worker(task: str, jobs: list[dict], size: str = SIZE) -> list[dict]:
    py = voice_python()
    if not py.is_file():
        raise VoiceError(f'no voice environment at {py}; docs/voices.md sets it up')
    with tempfile.TemporaryDirectory(prefix=f'{SLUG}-') as d:
        order, result = Path(d) / 'jobs.json', Path(d) / 'results.json'
        order.write_text(json.dumps({'task': task, 'size': size, 'jobs': jobs}), encoding='utf-8')
        p = subprocess.run([str(py), str(WORKER), str(order), str(result)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, env=worker_env())
        done = json.loads(result.read_text(encoding='utf-8')) if result.is_file() else []
        if p.returncode or len(done) < len(jobs):
            raise VoiceError(f'the voice model stopped after {len(done)} of {len(jobs)} (exit {p.returncode}); its message is above')
        return done


def voice_id(who: str) -> str:
    '''The folder a character's voice is in; the station speaker's is announcer.'''
    return 'announcer' if who == '*' else who


class Voice:
    def __init__(self, folder: Path):
        self.folder = folder
        self.id = folder.name
        self.path = folder / 'voice.yaml'
        self.data = read_yaml(self.path) if self.path.is_file() else {}

    @property
    def moods(self) -> dict[str, dict]:
        return self.data.setdefault('moods', {})

    def clip(self, mood: str) -> Path:
        return self.folder / f'{mood}.wav'

    def ready(self, mood: str = HOME_MOOD) -> bool:
        return self.clip(mood).is_file() and bool((self.moods.get(mood) or {}).get('text'))

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path.write_text(yaml.safe_dump(self.data, sort_keys=False, allow_unicode=True, width=100), encoding='utf-8')


def auditions(voice: Voice, mood: str) -> Path:
    '''Candidates are kept in the cache, until one is kept for good.'''
    shared = voice.folder.parent == config.shared_voices()
    project = next((p.name for p in voice.folder.parents if (p / 'project.yaml').is_file()), voice.folder.parent.parent.name)
    owner = 'voices' if shared else Path(project) / 'auditions'
    return config.cache() / owner / voice.id / mood


def audition(voice: Voice, mood: str, text: str, count: int, seed: int, style: str = '') -> list[dict]:
    '''Makes candidates for a clip. The calm one is designed from the description. Another mood is
    spoken by the calm clip, so it stays the same person; with ``style`` it is designed again
    with that direction added, which acts more and can drift, so each is scored against calm.'''
    folder = auditions(voice, mood)
    folder.mkdir(parents=True, exist_ok=True)
    language = voice.data.get('language', 'English')
    out = [str(folder / f'{n + 1}.wav') for n in range(count)]
    if mood == HOME_MOOD or style:
        if not voice.data.get('description'):
            raise VoiceError(f'{voice.path} has no description')
        instruct = ' '.join(x for x in (voice.data['description'].strip(), style) if x)
        jobs = [{'text': text, 'instruct': instruct, 'language': language, 'seed': seed + n, 'out': o} for n, o in enumerate(out)]
        done = run_worker('design', jobs)
        if mood != HOME_MOOD and voice.ready():
            done = run_worker('compare', [{'home': str(voice.clip(HOME_MOOD)), 'audio': o} for o in out], voice.data.get('size', SIZE))
    else:
        if not voice.ready():
            raise VoiceError(f'{voice.id} needs a {HOME_MOOD} clip first')
        home = voice.clip(HOME_MOOD)
        jobs = [{'ref': str(home), 'ref_text': voice.moods[HOME_MOOD]['text'], 'home': str(home), 'text': text, 'language': language,
                 'seed': seed + n, 'tries': 1, 'match': 0.0, 'out': o} for n, o in enumerate(out)]
        done = run_worker('clone', jobs, voice.data.get('size', SIZE))
    (folder / 'text.txt').write_text(text, encoding='utf-8')
    return done


def keep(voice: Voice, mood: str, pick: str, text: str = '') -> Path:
    '''Makes an audition, or a recording of yours, the clip for a mood.'''
    folder = auditions(voice, mood)
    source = folder / f'{pick}.wav' if pick.isdigit() else Path(pick).expanduser()
    if not source.is_file():
        raise VoiceError(f'{source} not found')
    if not text:
        if not pick.isdigit():
            raise VoiceError('a recording needs --text with the exact words spoken in it')
        text = (folder / 'text.txt').read_text(encoding='utf-8')
    x = trim(load(source).mean(axis=1))
    seconds = len(x) / SR
    if seconds < 3:
        raise VoiceError(f'{source.name} holds {seconds:.1f} s of speech; a clip needs at least 3')
    voice.moods[mood] = {**(voice.moods.get(mood) or {}), 'text': text}
    voice.save()
    save(voice.clip(mood), x)
    return voice.clip(mood)


# ── lines ───────────────────────────────────────────────────────────────────────────────


def spoken_text(ep: Scene, line: Line) -> str:
    '''The words as they should sound: ``say``, else the caption with project.yaml pronounce applied.'''
    if line.say:
        return line.say
    text = line.text
    for written, sound in (ep.option('pronounce', {}) or {}).items():
        text = text.replace(str(written), str(sound))
    return text


def mood_of(voice: Voice, line: Line) -> str:
    return line.mood or HOME_MOOD


def line_path(ep: Scene, line: Line) -> Optional[Path]:
    '''Where this line's recording is or will be; None for a character with no voice.'''
    voice = Voice(ep.voice(voice_id(line.who)))
    mood = mood_of(voice, line)
    if not voice.ready(mood):
        return None
    h = hashlib.sha1(voice.clip(mood).read_bytes())
    h.update(json.dumps([voice.moods[mood]['text'], spoken_text(ep, line), line.take, voice.data.get('size', SIZE)]).encode())
    return ep.takes / f'{voice_id(line.who)}-{h.hexdigest()[:12]}.wav'


def scratch_path(ep: Scene, line: Line) -> Path:
    h = hashlib.sha1(json.dumps([ep.person(line.who).scratch, spoken_text(ep, line)]).encode()).hexdigest()[:12]
    return config.cache() / ep.project_dir.name / ep.id / 'scratch' / f'{voice_id(line.who)}-{h}.wav'


def own_recording(ep: Scene, line: Line) -> Optional[Path]:
    '''lines/NAME.wav given as the line's ``say: NAME.wav``.'''
    if line.say.lower().endswith(('.wav', '.flac', '.mp3')):
        p = ep.takes / line.say
        if not p.is_file():
            raise SceneError(f'{p} not found')
        return p
    return None


#: Seconds of speech in each recording read so far, by path and when it was written.
LENGTHS: dict[tuple[str, int], float] = {}


def lookup(ep: Scene, scratch: bool = False) -> Callable[[Line], Optional[tuple[str, float]]]:
    def find(line: Line) -> Optional[tuple[str, float]]:
        path = own_recording(ep, line) or line_path(ep, line)
        if path is None or not path.is_file():
            path = scratch_path(ep, line) if scratch else None
        if path is None or not path.is_file():
            return None
        key = (str(path), path.stat().st_mtime_ns)
        if key not in LENGTHS:
            LENGTHS[key] = len(trim(load(path).mean(axis=1))) / SR
        return str(path), LENGTHS[key]

    return find


def all_lines(ep: Scene) -> list[Line]:
    return [line for part in ep.parts for line in part.lines]


def missing(ep: Scene) -> tuple[list[tuple[Line, Path]], list[Line]]:
    '''Lines to generate, and lines whose character or mood has no voice.'''
    todo, silent, seen = [], [], set()
    for line in all_lines(ep):
        if own_recording(ep, line):
            continue
        path = line_path(ep, line)
        if path is None:
            silent.append(line)
        elif not path.is_file() and path not in seen:
            seen.add(path)
            todo.append((line, path))
    return todo, silent


def speak(ep: Scene, tries: int = 4, match: float = MATCH) -> list[dict]:
    '''Generates the missing lines and records how well each matches its voice.'''
    todo, _ = missing(ep)
    if not todo:
        return []
    ep.takes.mkdir(exist_ok=True)
    by_size: dict[str, list[dict]] = {}
    for line, path in todo:
        voice = Voice(ep.voice(voice_id(line.who)))
        mood = mood_of(voice, line)
        job = {'ref': str(voice.clip(mood)), 'ref_text': voice.moods[mood]['text'], 'home': str(voice.clip(HOME_MOOD if voice.ready() else mood)),
               'text': spoken_text(ep, line), 'language': voice.data.get('language', 'English'), 'seed': 7 + line.take, 'tries': tries, 'match': match, 'out': str(path)}
        by_size.setdefault(str(voice.data.get('size', SIZE)), []).append(job)
    done = []
    for size, jobs in by_size.items():
        for job, result in zip(jobs, run_worker('clone', jobs, size)):
            done.append({**result, 'text': job['text'], 'who': Path(job['out']).name.rsplit('-', 1)[0]})
    book = ep.takes / 'lines.json'
    notes = json.loads(book.read_text(encoding='utf-8')) if book.is_file() else {}
    for d in done:
        notes[Path(d['out']).name] = {'text': d['text'], 'match': d['match'], 'seconds': round(d['seconds'], 2)}
    book.write_text(json.dumps(notes, indent=1, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')
    return done


def prune(ep: Scene) -> list[Path]:
    '''Deletes generated lines the scene no longer uses.'''
    used = {p for p in (line_path(ep, line) for line in all_lines(ep)) if p}
    book = ep.takes / 'lines.json'
    notes = json.loads(book.read_text(encoding='utf-8')) if book.is_file() else {}
    gone = [ep.takes / name for name in notes if ep.takes / name not in used]
    for p in gone:
        p.unlink(missing_ok=True)
        notes.pop(p.name)
    if gone:
        book.write_text(json.dumps(notes, indent=1, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')
    return gone


def make_scratch(ep: Scene) -> int:
    '''Placeholder speech for every line without a voice, for timing.'''
    if not shutil.which('espeak-ng'):
        raise VoiceError('scratch voices need espeak-ng')
    made = 0
    for line in all_lines(ep):
        path = own_recording(ep, line) or line_path(ep, line)
        if path and path.is_file():
            continue
        out = scratch_path(ep, line)
        if out.is_file():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['espeak-ng', '-v', ep.person(line.who).scratch, '-s', '165', '-w', str(out), '--', spoken_text(ep, line)], check=True, stdin=subprocess.DEVNULL, capture_output=True)
        made += 1
    return made
