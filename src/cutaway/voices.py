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
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

import yaml

from . import casting, config
from .identity import SLUG
from .model import Scene, SceneError, Line, read_yaml
from .sound import SR, load, save, trim

WORKER = Path(__file__).resolve().parent / 'voice_worker.py'
HOME_MOOD = 'calm'
SIZE = '1.7B'
MATCH = 0.75


#: what can speak a voice's lines, set by voice.yaml's speaker
SPEAKERS = {
    'qwen': 'Qwen3-TTS, Apache 2.0',
    'chatterbox': 'Chatterbox by Resemble AI, MIT: acts more; a mood\'s act sets how much',
}


class VoiceError(RuntimeError):
    pass


def voice_python(designer: str = 'qwen') -> Path:
    '''The Python that has a speech model. Qwen's speaks the lines, whoever designed the voice.'''
    return config.voice_env(designer) / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def worker_env() -> dict[str, str]:
    return {**os.environ, 'HF_HOME': str(config.get('models'))}


def needs(designer: str) -> Path:
    py = voice_python(designer)
    if not py.is_file():
        raise VoiceError(f'no voice environment at {py}; docs/voices.md sets it up')
    return py


#: the environments the voice servers run from, by name
ENVS = ('qwen', 'voxcpm', 'chatterbox')


def idle_seconds() -> int:
    '''How long a voice server keeps its models after the last order; 0 runs each order on its own.'''
    value, _ = config.lookup('voice_idle')
    try:
        return max(0, int(float(value) * 60))
    except ValueError:
        raise config.ConfigError(f'voice_idle is {value!r}; it is a number of minutes') from None


def state_file(designer: str) -> Path:
    return config.home() / 'run' / f'voice-{designer}.json'


def log_file(designer: str) -> Path:
    return config.home() / 'run' / f'voice-{designer}.log'


def _talk(designer: str, order: dict, on_say: Optional[Callable[[str], None]] = None, timeout: float = 5) -> Optional[list]:
    '''Sends an order to a running server. None when there is none to answer.'''
    from multiprocessing.connection import Client

    state = state_file(designer)
    try:
        info = json.loads(state.read_text(encoding='utf-8'))
        conn = Client(('127.0.0.1', int(info['port'])), authkey=bytes.fromhex(info['key']))
    except (OSError, ValueError, KeyError, EOFError):
        return None
    except Exception:
        state.unlink(missing_ok=True)
        return None
    out: list = []
    with conn:
        conn.send(order)
        while True:
            try:
                kind, value = conn.recv()
            except (EOFError, OSError):
                raise VoiceError(f'the voice server stopped after {len(out)} of {len(order.get("jobs", []))}; see {log_file(designer)}') from None
            if kind == 'say':
                (on_say or (lambda t: print(t, file=sys.stderr, flush=True)))(value)
            elif kind == 'result':
                out.append(value)
            elif kind == 'error':
                raise VoiceError(f'the voice model failed after {len(out)} of {len(order.get("jobs", []))}: {value}; see {log_file(designer)}')
            else:
                if value:
                    (on_say or (lambda t: print(t, file=sys.stderr, flush=True)))(value)
                return out


def start_server(designer: str, py: Path) -> None:
    key = secrets.token_hex(32)
    state, log = state_file(designer), log_file(designer)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.unlink(missing_ok=True)
    flags = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS} if os.name == 'nt' else {'start_new_session': True}
    with open(log, 'w', encoding='utf-8') as out:
        p = subprocess.Popen([str(py), str(WORKER), '--serve', str(state), '--idle', str(idle_seconds())], stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                             env={**worker_env(), 'CUTAWAY_VOICE_KEY': key}, **flags)
    print(f'starting the {designer} voice server', file=sys.stderr, flush=True)
    for _ in range(1200):
        if state.is_file():
            info = json.loads(state.read_text(encoding='utf-8'))
            info['key'] = key
            state.write_text(json.dumps(info), encoding='utf-8')
            if os.name != 'nt':
                state.chmod(0o600)
            return
        if p.poll() is not None:
            tail = log.read_text(encoding='utf-8', errors='replace').strip().splitlines()[-5:]
            raise VoiceError(f'the voice server did not start (exit {p.returncode}):\n' + '\n'.join(tail))
        time.sleep(0.1)
    p.kill()
    raise VoiceError(f'the voice server did not start in two minutes; see {log}')


def stop_servers() -> list[str]:
    '''Asks every running voice server to stop, freeing its memory. Their names.'''
    return [d for d in ENVS if _talk(d, {'task': 'quit'}) is not None]


def run_worker(task: str, jobs: list[dict], size: str = SIZE, designer: str = 'qwen') -> list[dict]:
    py = needs(designer)
    if idle_seconds():
        for other in ENVS:
            if other != designer:
                _talk(other, {'task': 'free'})
        order = {'task': task, 'size': size, 'jobs': jobs}
        done = _talk(designer, order)
        if done is None:
            start_server(designer, py)
            done = _talk(designer, order)
        if done is None or len(done) < len(jobs):
            raise VoiceError(f'the voice server answered {0 if done is None else len(done)} of {len(jobs)}; see {log_file(designer)}')
        return done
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

    @property
    def speaker(self) -> str:
        '''The model that speaks this voice's lines.'''
        name = str(self.data.get('speaker') or 'qwen')
        if name not in SPEAKERS:
            raise VoiceError(f'{self.path}: speaker is {name!r}; there is {", ".join(SPEAKERS)}')
        return name

    def act(self, mood: str) -> float:
        '''How much a Chatterbox voice acts in a mood: 0.5 is plain, 1 is a lot.'''
        return float((self.moods.get(mood) or {}).get('act') or 0.5)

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


def cast(voice: Voice) -> dict[str, Path]:
    '''The calm clip of everyone else who has one, in the same project and in the shared voices.'''
    found: dict[str, Path] = {}
    for root in dict.fromkeys((voice.folder.parent, config.shared_voices() or voice.folder.parent)):
        for p in sorted(root.glob('*/voice.yaml')):
            other = Voice(p.parent)
            if other.id != voice.id and other.ready():
                found.setdefault(other.id, other.clip(HOME_MOOD))
    return found


def candidates(voice: Voice, mood: str) -> dict[str, dict]:
    '''What is known of each audition there is, by its number.'''
    folder = auditions(voice, mood)
    book = folder / 'candidates.json'
    notes = json.loads(book.read_text(encoding='utf-8')) if book.is_file() else {}
    before = {'text': (folder / 'text.txt').read_text(encoding='utf-8')} if (folder / 'text.txt').is_file() else {}
    return {p.stem: notes.get(p.stem, before) for p in sorted(folder.glob('[0-9]*.wav'), key=lambda p: int(p.stem))}


def nearest(found: dict) -> tuple[str, float]:
    '''Who in the cast a candidate sounds most like, and how much.'''
    return max((found.get('alike') or {'': 0.0}).items(), key=lambda x: x[1])


def made_by(voice: Voice) -> str:
    '''Where the voice was cast from.'''
    return str((voice.moods.get(HOME_MOOD) or {}).get('made') or 'qwen')


def audition(voice: Voice, mood: str, text: str, count: int, seed: int, style: str = '', source: str = '', add: bool = False, **wanted: str) -> list[dict]:
    '''Makes candidates for a clip. The calm one is designed from the description, or is a person
    from a library saying the text; ``source`` says which, and ``wanted`` what they should be like.
    Another mood is spoken by the calm clip, so it stays the same person; with ``style`` it is
    designed again with that direction added, which acts more and can drift, so each is scored
    against calm. ``add`` keeps the candidates that are there already.'''
    home = mood == HOME_MOOD
    source, one = casting.split(source or (str(voice.data.get('from') or 'qwen') if home else made_by(voice).split(':')[0] if style else 'qwen'))
    if not home and style and source not in casting.DESIGNERS:
        raise VoiceError(f'{voice.id} was cast from a recording, so there is no description to act from. Write the text of {mood} so it is hard to say calmly, and leave out --act')
    language = voice.data.get('language', 'English')
    others = cast(voice) if home else {}
    folder = auditions(voice, mood)
    there = candidates(voice, mood) if add else {}
    first = max(map(int, there), default=0)
    work = {'language': language, 'others': {who: str(p) for who, p in others.items()}}
    made, said = [source] * count, [{}] * count
    if source not in casting.DESIGNERS:
        if not home:
            raise VoiceError(f'only {HOME_MOOD} is cast from a recording; the other moods are spoken by that voice')
        chosen = casting.page(casting.people(source, one, wanted.get('pitch', ''), wanted.get('accent', ''), wanted.get('sex', '')), count, seed)
        told = casting.words(chosen)
        made, said = [f'{source}:{p.id}' for p in chosen], [{'about': p.about} for p in chosen]
        jobs = [{'ref': str(p.path), 'ref_text': told[p.id], 'home': str(p.path), 'text': text, 'seed': 7, 'tries': 2, 'match': MATCH, **work} for p in chosen]
        task = 'clone'
    elif any(wanted.values()):
        raise VoiceError(f'pitch, accent and sex pick from {" and ".join(casting.LIBRARIES)}; for {source}, put them in the description')
    elif home or style:
        if not voice.data.get('description'):
            raise VoiceError(f'{voice.path} has no description')
        instruct = ' '.join(x for x in (voice.data['description'].strip(), style) if x)
        jobs = [{'text': text, 'instruct': instruct, 'language': language, 'seed': seed + n} for n in range(count)]
        task = 'design'
    else:
        if not voice.ready():
            raise VoiceError(f'{voice.id} needs a {HOME_MOOD} clip first')
        clip = str(voice.clip(HOME_MOOD))
        jobs = [{'ref': clip, 'ref_text': voice.moods[HOME_MOOD]['text'], 'home': clip, 'text': text, 'seed': seed + n, 'tries': 1, 'match': 0.0, 'act': voice.act(mood), **work} for n in range(count)]
        task = 'clone' if voice.speaker == 'qwen' else f'clone_{voice.speaker}'
    needs(source if task == 'design' else voice.speaker if task.startswith('clone_') else 'qwen')
    folder.mkdir(parents=True, exist_ok=True)
    if not add:
        for p in [*folder.glob('[0-9]*.wav'), folder / 'candidates.json', folder / 'text.txt']:
            p.unlink(missing_ok=True)
    for n, job in enumerate(jobs):
        job['out'] = str(folder / f'{first + n + 1}.wav')
    size = voice.data.get('size', SIZE)
    if task == 'design':
        done = run_worker('design' if source == 'qwen' else f'design_{source}', jobs, designer=source)
        calm = str(voice.clip(HOME_MOOD)) if not home and voice.ready() else ''
        if calm or others:
            scored = run_worker('compare', [{'home': calm, 'audio': j['out'], 'others': work['others']} for j in jobs], size)
            done = [{**d, **x} for d, x in zip(done, scored)]
    else:
        done = run_worker(task, jobs, size, designer=task.split('_')[1] if '_' in task else 'qwen')
    done = [{**d, 'made': m, **about} for d, m, about in zip(done, made, said)]
    notes = {**there, **{Path(d['out']).stem: {**{k: v for k, v in d.items() if k != 'out'}, 'text': text} for d in done}}
    (folder / 'candidates.json').write_text(json.dumps(notes, indent=1, ensure_ascii=False), encoding='utf-8')
    return done


def compare(found: list[Voice]) -> list[tuple[str, str, float]]:
    '''Each pair of voices and how alike they are, the most alike first.'''
    ready = [v for v in found if v.ready()]
    jobs = [{'audio': str(v.clip(HOME_MOOD)), 'others': {w.id: str(w.clip(HOME_MOOD)) for w in ready[n + 1 :]}} for n, v in enumerate(ready[:-1])]
    if not jobs:
        raise VoiceError('comparing needs two voices with clips')
    done = run_worker('compare', jobs)
    return sorted(((v.id, who, how) for v, d in zip(ready, done) for who, how in d['alike'].items()), key=lambda x: -x[2])


def keep(voice: Voice, mood: str, pick: str, text: str = '') -> Path:
    '''Makes an audition, or a recording of yours, the clip for a mood.'''
    source = auditions(voice, mood) / f'{pick}.wav' if pick.isdigit() else Path(pick).expanduser()
    if not source.is_file():
        raise VoiceError(f'{source} not found')
    known = candidates(voice, mood).get(pick, {}) if pick.isdigit() else {'made': 'recording'}
    text = text or known.get('text') or ((voice.moods.get(mood) or {}).get('text', '') if pick.isdigit() else '')
    if not text:
        raise VoiceError(f'{"a recording" if not pick.isdigit() else source} needs --text with the exact words spoken in it')
    x = trim(load(source).mean(axis=1))
    seconds = len(x) / SR
    if seconds < 3:
        raise VoiceError(f'{source.name} holds {seconds:.1f} s of speech; a clip needs at least 3')
    voice.moods[mood] = {**(voice.moods.get(mood) or {}), 'text': text}
    voice.moods[mood].pop('made', None)
    if mood == HOME_MOOD and known.get('made'):
        voice.moods[mood]['made'] = known['made']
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
    made = [voice.moods[mood]['text'], spoken_text(ep, line), line.take, voice.data.get('size', SIZE)]
    if voice.speaker != 'qwen':
        made += [voice.speaker, voice.act(mood)]
    h.update(json.dumps(made).encode())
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
    by_model: dict[tuple[str, str], list[dict]] = {}
    for line, path in todo:
        voice = Voice(ep.voice(voice_id(line.who)))
        mood = mood_of(voice, line)
        job = {'ref': str(voice.clip(mood)), 'ref_text': voice.moods[mood]['text'], 'home': str(voice.clip(HOME_MOOD if voice.ready() else mood)),
               'text': spoken_text(ep, line), 'language': voice.data.get('language', 'English'), 'seed': 7 + line.take, 'tries': tries, 'match': match,
               'act': voice.act(mood), 'out': str(path)}
        by_model.setdefault((voice.speaker, str(voice.data.get('size', SIZE))), []).append(job)
    for speaker, _ in by_model:
        needs(speaker)
    done = []
    for (speaker, size), jobs in by_model.items():
        for job, result in zip(jobs, run_worker('clone' if speaker == 'qwen' else f'clone_{speaker}', jobs, size, designer=speaker)):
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
