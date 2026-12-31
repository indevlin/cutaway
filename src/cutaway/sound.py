'''The sound track: rooms, effects, music and voices.

Rooms and effects are synthesised here, the same every time. A sound name that ends in a
file suffix is read from the scene folder, then from the project folder.
'''

from __future__ import annotations

import json
import re
import subprocess
import zlib
from pathlib import Path
from typing import Callable

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from .camera import keyed
from .director import Timeline
from .model import Scene, SceneError

SR = 48000


def rng(*what) -> np.random.Generator:
    return np.random.default_rng(zlib.crc32(repr(what).encode()))


def t(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR)) / SR


def sine(f: float, sec: float) -> np.ndarray:
    return np.sin(2 * np.pi * f * t(sec))


def fall(sec: float, rate: float) -> np.ndarray:
    return np.exp(-t(sec) * rate)


def band(x, lo, hi, order=2):
    if lo <= 0:
        return sosfilt(butter(order, hi, 'low', fs=SR, output='sos'), x)
    return sosfilt(butter(order, (lo, hi), 'band', fs=SR, output='sos'), x)


def env(n: int, a: float, r: float) -> np.ndarray:
    e = np.ones(n)
    a, r = min(n, int(a * SR)), min(n, int(r * SR))
    e[:a] *= np.linspace(0, 1, a) ** 2
    e[n - r :] *= np.linspace(1, 0, r) ** 2
    return e


def put(mix, x, at, gain=1.0, pan=0.0) -> None:
    i = int(at * SR)
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), mix.shape[0] - i)
    if n <= 0:
        return
    if x.ndim == 2:
        mix[i : i + n] += x[:n] * gain
    else:
        mix[i : i + n, 0] += x[:n] * gain * np.sqrt((1 - pan) / 2) * 1.414
        mix[i : i + n, 1] += x[:n] * gain * np.sqrt((1 + pan) / 2) * 1.414


def reverb(x, sec=1.4, wet=0.3, seed=0):
    ir = band(rng('room', sec, seed).standard_normal(int(sec * SR)) * np.exp(-t(sec) * 5 / sec), 200, 5200)
    ir /= np.sqrt(np.sum(ir**2))
    return np.concatenate([x, np.zeros(int(sec * SR * 0.6))]) + wet * fftconvolve(x, ir)[: len(x) + int(sec * SR * 0.6)]


def bell(f, sec, parts=((1, 1), (2.76, 0.5), (5.4, 0.25), (8.9, 0.12))):
    x = t(sec)
    return sum(g * np.sin(2 * np.pi * f * k * x) * np.exp(-x * (3 + 2.2 * k) / sec * 1.4) for k, g in parts)


def sweep(a: float, b: float, sec: float, rate: float) -> np.ndarray:
    return np.sin(2 * np.pi * np.cumsum(b + (a - b) * np.exp(-t(sec) * rate)) / SR)


# ── rooms ───────────────────────────────────────────────────────────────────────────────


def hum(total: float, notes=((46, 0.5, 0), (69.3, 0.3, 1), (92.4, 0.18, 2), (138, 0.07, 1.4))) -> np.ndarray:
    x = t(total)
    return sum(g * np.sin(2 * np.pi * f * x + p) for f, g, p in notes) * (1 + 0.15 * np.sin(2 * np.pi * 0.13 * x))


def crowd(total: float, seed: int, busy: float = 7) -> np.ndarray:
    '''A room talking, with no words in it.'''
    r, out = rng('crowd', seed), np.zeros(int(total * SR))
    for _ in range(int(total * busy)):
        d = r.uniform(0.12, 0.42)
        x = t(d)
        f = r.choice([105, 125, 150, 190, 215]) * r.uniform(0.9, 1.1) * (1 + 0.06 * np.sin(2 * np.pi * r.uniform(2, 5) * x + r.uniform(0, 6)))
        s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.5 + 0.15 * r.standard_normal(len(x))
        c1, c2 = r.uniform(350, 750), r.uniform(1000, 1900)
        s = band(s, c1 * 0.8, c1 * 1.25) + 0.5 * band(s, c2 * 0.85, c2 * 1.2)
        i = int(r.uniform(0, max(0.01, total - d)) * SR)
        n = min(len(s), len(out) - i)
        out[i : i + n] += (s * np.hanning(len(s)) * r.uniform(0.2, 1))[:n]
    return out


def air(total: float, lo: float, hi: float, seed: int) -> np.ndarray:
    return band(rng('air', seed).standard_normal(int(total * SR)), lo, hi)


def room_bar(total: float) -> np.ndarray:
    out, r = np.zeros((int(total * SR), 2)), rng('bar')
    put(out, hum(total), 0, 0.06)
    put(out, air(total, 120, 900, 1), 0, 0.022, -0.3)
    put(out, air(total, 300, 1600, 2), 0, 0.012, 0.4)
    put(out, crowd(total, 1), 0, 0.10, -0.45)
    put(out, crowd(total, 2), 0, 0.10, 0.5)
    at = r.uniform(3, 8)
    while at < total - 1:
        put(out, glass(), at, 0.05, r.uniform(-0.7, 0.7))
        at += r.uniform(4, 10)
    beat = np.zeros(int(total * SR))
    for k in range(int(total / 0.52)):
        b = sine((55, 55, 65.4, 49)[(k // 8) % 4], 0.4) * fall(0.4, 9)
        i = int(k * 0.52 * SR)
        n = min(len(b), len(beat) - i)
        beat[i : i + n] += b[:n]
    put(out, band(beat, 30, 300), 0, 0.10, 0.2)
    return out


def room_hangar(total: float) -> np.ndarray:
    out, r = np.zeros((int(total * SR), 2)), rng('hangar')
    put(out, hum(total, ((38, 0.6, 0), (57.1, 0.3, 1), (76, 0.15, 2))), 0, 0.085)
    put(out, air(total, 60, 420, 3), 0, 0.06, -0.2)
    put(out, air(total, 200, 900, 4), 0, 0.016, 0.3)
    at = r.uniform(2, 5)
    while at < total - 1:
        hit = bell(r.uniform(180, 420), 1.1, ((1, 1), (1.53, 0.6), (2.31, 0.4), (3.9, 0.2)))
        put(out, reverb(hit, 2.6, 1.1), at, r.uniform(0.012, 0.03), r.uniform(-0.8, 0.8))
        at += r.uniform(3, 9)
    return out


def room_cockpit(total: float) -> np.ndarray:
    out, r = np.zeros((int(total * SR), 2)), rng('cockpit')
    put(out, hum(total, ((62, 0.4, 0), (93.5, 0.3, 1), (124, 0.2, 2), (187, 0.12, 0.6))), 0, 0.07)
    put(out, air(total, 400, 2600, 5), 0, 0.014)
    at = r.uniform(2, 6)
    while at < total - 1:
        put(out, beep(r.choice([880, 1175, 1318])), at, 0.015, r.uniform(-0.6, 0.6))
        at += r.uniform(4, 11)
    return out


def room_quiet(total: float) -> np.ndarray:
    out = np.zeros((int(total * SR), 2))
    put(out, hum(total), 0, 0.03)
    put(out, air(total, 100, 700, 6), 0, 0.012)
    return out


ROOMS: dict[str, Callable[[float], np.ndarray]] = {'bar': room_bar, 'hangar': room_hangar, 'cockpit': room_cockpit, 'quiet': room_quiet}


# ── effects ─────────────────────────────────────────────────────────────────────────────


def glass():
    return bell(2350, 0.9, ((1, 1), (1.47, 0.7), (2.13, 0.5), (3.3, 0.3))) * 0.5


def beep(f=1175.0):
    return sine(f, 0.11) * env(int(0.11 * SR), 0.01, 0.05)


def chime():
    out = np.zeros((int(3.2 * SR), 2))
    for i, f in enumerate((659.3, 523.3, 784)):
        put(out, reverb(band(bell(f, 1.5), 300, 3000), 1.8, 0.5), i * 0.22, 0.07)
    return out


def tannoy():
    '''A station speaker mumbling, about three seconds.'''
    out = np.zeros((int(4.2 * SR), 2))
    for k, at in enumerate(np.arange(0, 2.85, 0.155)):
        if k not in (5, 11):
            x = t(0.13)
            s = np.sign(np.sin(2 * np.pi * (185 + 22 * np.sin(k * 1.7)) * x)) * np.hanning(len(x))
            put(out, reverb(band(s, 500 + 130 * (k % 4), 1500 + 200 * (k % 3)), 1.2, 0.6), at, 0.028, 0.1)
    return out


def heartbeat():
    out = np.zeros(int(0.5 * SR))
    h = np.sin(2 * np.pi * (52 - 16 * t(0.22)) * t(0.22)) * fall(0.22, 16)
    out[: len(h)] += h * 0.42
    out[int(0.2 * SR) : int(0.2 * SR) + len(h)] += h * 0.29
    return out


def heartbeats():
    '''Eight beats that fade.'''
    out = np.zeros(int(8.2 * SR))
    for k in range(8):
        b, i = heartbeat() * (1 - k * 0.09), int(k * 0.92 * SR)
        out[i : i + len(b)] += b
    return out


def ringing():
    x = sine(3150, 9) + 0.6 * sine(3162, 9)
    return x * env(len(x), 0.6, 6) * 0.010


def cloth():
    x = band(rng('cloth').standard_normal(int(1.6 * SR)), 500, 2600)
    return x * env(len(x), 0.5, 0.7) * 0.022


def scrape():
    x = t(0.75)
    s = np.sign(np.sin(2 * np.pi * np.cumsum(210 + 60 * np.sin(2 * np.pi * 3 * x)) / SR)) * (0.5 + 0.5 * rng('scrape').random(len(x)))
    return reverb(band(s, 600, 3400) * env(len(x), 0.1, 0.3)) * 0.05


def thump():
    return (sine(70, 0.3) * fall(0.3, 18) + band(rng('thump').standard_normal(int(0.3 * SR)), 100, 900) * fall(0.3, 40) * 0.5) * 0.40


def snap():
    x = band(rng('snap').standard_normal(int(0.22 * SR)), 900, 6000) * fall(0.22, 26) * 0.16
    return x + sine(120, 0.22) * fall(0.22, 24) * 0.28


def whoosh():
    n = int(0.55 * SR)
    x = band(rng('whoosh').standard_normal(n), 350, 3800)
    return x * np.hanning(n) ** 2 * 0.16


def swell():
    x = sine(58, 2.6)
    return x * env(len(x), 1.8, 0.6) * 0.10


def riser():
    x = np.sin(2 * np.pi * np.cumsum(90 + 260 * (t(2.4) / 2.4) ** 2) / SR) + 0.6 * band(rng('riser').standard_normal(int(2.4 * SR)), 400, 4000)
    return x * (t(2.4) / 2.4) ** 2 * env(len(x), 0.01, 0.03) * 0.12


def boom():
    n = int(1.4 * SR)
    x = np.sin(2 * np.pi * np.cumsum(90 * np.exp(-t(1.4) * 5) + 36) / SR) * fall(1.4, 2.6) * 0.75
    x[: int(0.5 * SR)] += band(rng('boom').standard_normal(int(0.5 * SR)), 60, 1800) * fall(0.5, 16) * 0.45
    return x[:n]


def alarm():
    out = np.zeros(int(1.8 * SR))
    for k in range(3):
        b = np.sign(sine(620 if k % 2 == 0 else 490, 0.42)) * env(int(0.42 * SR), 0.02, 0.08)
        i = int(k * 0.6 * SR)
        out[i : i + len(b)] += band(b, 300, 2400)
    return reverb(out, 1.6, 0.4) * 0.07


def sleighbells():
    out = np.zeros(int(5.4 * SR))
    for k in range(32):
        i = int(k / 6.25 * SR)
        h = band(rng('bells', k).standard_normal(int(0.16 * SR)), 5200, 11000) * fall(0.16, 30) + 0.25 * sine(6700, 0.16) * fall(0.16, 38)
        n = min(len(h), len(out) - i)
        out[i : i + n] += h[:n] * (1 if k % 2 == 0 else 0.55)
    return reverb(out[: int(5.2 * SR)] * env(int(5.2 * SR), 0.2, 1.4), 1.0, 0.2) * 0.075


def brass(notes, sec):
    x = t(sec)
    s = sum(np.sin(2 * np.pi * f * k * x * (1 + d)) / k**1.1 for f in notes for k in range(1, 12) for d in (-0.0015, 0.0015))
    return band(s, 40, 2400) * np.minimum(1, x / 0.05) * np.exp(-x * 1.2 / sec)


def sting():
    '''The title fanfare, about seven seconds.'''
    out = np.zeros((int(8 * SR), 2))
    put(out, boom(), 0)
    for at, notes, sec in (
        (0.02, (73.4, 110, 146.8), 1.5), (1.30, (69.3, 103.8, 138.6), 0.5), (1.62, (73.4, 110, 174.6), 0.5), (1.94, (58.3, 116.5, 146.8, 174.6), 1.0),
        (2.75, (55, 110, 138.6, 164.8), 1.0), (3.55, (36.7, 73.4, 110, 146.8, 174.6), 3.2),
    ):
        put(out, reverb(brass(notes, sec), 1.6, 0.35), at, 0.038)
    return out


def neon():
    '''A sign coming on: the switch, two false starts, then its hum.'''
    rnd, sec = rng('neon'), 2.6
    x = np.zeros(int(sec * SR))
    for at, gain in ((0.0, 0.5), (0.02, 0.5), (0.21, 0.35), (0.43, 1.0)):
        n = int(0.03 * SR)
        x[int(at * SR) : int(at * SR) + n] += band(rnd.normal(size=n), 1800, 9000) * fall(0.03, 160)[:n] * gain
    u = t(sec)[: len(x)]
    buzz = np.tanh(3 * np.sin(2 * np.pi * 120 * u)) * 0.5 + 0.35 * np.sin(2 * np.pi * 240 * u + 1) + 0.2 * np.sin(2 * np.pi * 1080 * u)
    gate = np.interp(u, [0, 0.02, 0.07, 0.08, 0.2, 0.21, 0.26, 0.27, 0.42, 0.43, 0.6, 1.4, sec], [0, 0.9, 0.9, 0.05, 0.05, 0.6, 0.6, 0.05, 0.05, 1, 0.6, 0.35, 0])
    return reverb(band(buzz, 100, 5000) * gate * 0.5 + x, 0.9, 0.25) * 0.10


def fizzle():
    '''A tube going out: a crackle, a last hum and a tick.'''
    rnd, sec = rng('fizzle'), 1.1
    u = t(sec)
    gate = np.interp(u, [0, 0.02, 0.09, 0.1, 0.2, 0.21, 0.36, 0.37, 0.43, 0.5, 0.56, 0.7, sec], [0.5, 0.05, 0.05, 0.6, 0.6, 0.02, 0.02, 0.45, 0.1, 0.3, 0, 0, 0])
    x = band(np.tanh(3 * np.sin(2 * np.pi * 120 * u)), 100, 5000) * gate * 0.5
    for at, gain in ((0.0, 0.8), (0.1, 0.4), (0.2, 0.6), (0.37, 0.4), (0.56, 1.0)):
        n, i = int(0.02 * SR), int(at * SR)
        x[i : i + n] += band(rnd.normal(size=n), 2200, 10000) * fall(0.02, 220)[:n] * gain
    return reverb(x, 0.9, 0.25) * 0.10


def note():
    return reverb(bell(587.3, 2.2), 1.8, 0.5) * 0.05


SOUNDS: dict[str, Callable[[], np.ndarray]] = {
    f.__name__: f
    for f in (glass, beep, chime, tannoy, heartbeat, heartbeats, ringing, cloth, scrape, thump, snap, whoosh, swell, riser, boom, alarm, sleighbells, sting, note, neon, fizzle)
}


# ── files and voices ────────────────────────────────────────────────────────────────────


def load(path: Path) -> np.ndarray:
    '''Any audio file, as mono or stereo at the mix rate.'''
    p = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-f', 'f32le', '-ac', '2', '-ar', str(SR), '-'], stdin=subprocess.DEVNULL, capture_output=True)
    if p.returncode:
        raise SceneError(f'{path}: {p.stderr.decode(errors="replace").strip().splitlines()[-1:] or "ffmpeg could not read it"}')
    return np.frombuffer(p.stdout, '<f4').reshape(-1, 2).astype(np.float64)


def trim(x: np.ndarray, floor: float = 0.012) -> np.ndarray:
    '''Cuts silence from both ends, leaving a breath.'''
    loud = np.abs(x) > floor * max(1e-9, np.abs(x).max()) * 2
    if not loud.any():
        return x
    a, b = np.argmax(loud), len(loud) - np.argmax(loud[::-1])
    return x[max(0, a - int(0.03 * SR)) : min(len(x), b + int(0.08 * SR))]


def speech(path: Path, how: str = '') -> np.ndarray:
    '''A spoken line: trimmed, levelled and, for ``how``, heard through something.'''
    x = trim(load(path).mean(axis=1))
    x = band(x, 70, 14000)
    if how == 'helmet':
        x = band(x, 120, 3000) + 0.5 * band(x, 420, 760)
    elif how in ('radio', 'tannoy'):
        x = np.tanh(band(x, 420, 2900) * 9 / max(1e-9, np.abs(x).max())) * 0.4
    elif how:
        raise SceneError(f'no voice filter called {how!r}; there is helmet, radio, tannoy')
    active = x[np.abs(x) > 0.02 * np.abs(x).max()]
    x = x * 0.115 / max(1e-9, float(np.sqrt(np.mean(active**2))))
    x = np.tanh(x * 1.4) / 1.4
    x *= env(len(x), 0.004, 0.02)
    return reverb(x, 2.0, 0.55) if how == 'tannoy' else reverb(x, 0.5, 0.10)


def find(ep: Scene, name: str) -> np.ndarray:
    if name in SOUNDS:
        return SOUNDS[name]()
    if re.search(r'\.(wav|mp3|ogg|flac|m4a|opus)$', name, re.I):
        path = ep.sound(name)
        if path:
            return load(path)
        raise SceneError(f'sound {name} is not beside the scene, in its sounds/, or in {ep.project_dir.name}/global/sounds/')
    raise SceneError(f'no sound called {name!r}; there is {", ".join(sorted(SOUNDS))}, or give a file name')


def curve(points, start: float, end: float, n: int) -> np.ndarray:
    ticks = np.arange(0, end - start + 0.02, 0.02)
    values = [keyed(points, float(u), end - start) for u in ticks]
    return np.interp(np.arange(n) / SR, ticks, values)


def mix(ep: Scene, tl: Timeline) -> np.ndarray:
    n = int(tl.end * SR)
    default = ep.option('sound.room', 'quiet')
    wanted = {str(s.room if s.room is not None else default) for s, _, _ in tl.parts} - {'none', 'False'}
    room = np.zeros((n, 2))
    for name in sorted(wanted):
        if name not in ROOMS:
            raise SceneError(f'no room called {name!r}; there is {", ".join(ROOMS)}, none')
        bed = ROOMS[name](tl.end)[:n]
        gate, clear = np.zeros(n), np.ones(n)
        for part, a, b in tl.parts:
            i, j = int(a * SR), min(n, int(b * SR))
            if str(part.room if part.room is not None else default) != name or j <= i:
                continue
            gate[i:j] = curve(part.level, a, b, j - i) if part.level is not None else 1.0
            if part.muffle is not None:
                clear[i:j] = 1 - curve(part.muffle, a, b, j - i)
        k = int(0.12 * SR)
        gate = np.convolve(np.pad(gate, (k // 2, k - k // 2 - 1), mode='edge'), np.ones(k) / k, 'valid') if n > k else gate
        if clear.min() < 1:
            low = np.column_stack([band(bed[:, c], 0, 420, 3) for c in (0, 1)])
            bed = low * (1 - clear[:, None]) + bed * clear[:, None]
        room += bed * gate[:, None]
    room *= 1.5 * float(ep.option('sound.room_level', 1.0))

    effects = np.zeros((n, 2))
    made: dict[str, np.ndarray] = {}
    for h in tl.heard:
        x = made.setdefault(h.sound.name, find(ep, h.sound.name))
        put(effects, x, h.start, h.sound.gain, h.sound.pan)

    music = np.zeros((n, 2))
    for m in ep.music:
        music += track(ep, m, tl, n)

    voices = np.zeros(n)
    for s in tl.spoken:
        if s.voice:
            x = speech(Path(s.voice), ep.person(s.line.who).filter)
            i = int(s.start * SR)
            m = min(len(x), n - i)
            voices[i : i + m] += x[:m]
    if voices.any():
        duck = np.clip(band(np.abs(voices), 0, 4) * 14, 0, 1)
        room *= (1 - 0.6 * duck)[:, None]
        effects *= (1 - 0.25 * duck)[:, None]
        if music.any():
            # slower than the room: the track sinks before a line and comes back after it
            k = int(0.4 * SR)
            held = np.convolve(np.pad(duck, (k // 2, k - k // 2 - 1), mode='edge'), np.ones(k) / k, 'valid') if n > k else duck
            music *= (1 - np.clip(np.maximum(duck, held) * ducks(ep, tl, n), 0, 1))[:, None]
    out = room + effects + music + voices[:, None] * float(ep.option('sound.voice_level', 1.0)) * 1.6
    return out * env(n, 0.05, 0.4)[:, None]


def span(m, tl: Timeline) -> tuple[float, float]:
    '''When a track plays: from its first part's start to its last part's end.'''
    first = next((a for p, a, _ in tl.parts if p.name == m.start), tl.parts[0][1] if tl.parts else 0.0) if m.start else 0.0
    last = next((b for p, _, b in tl.parts if p.name == m.end), tl.end) if m.end else tl.end
    return first, max(first, last)


def ducks(ep: Scene, tl: Timeline, n: int) -> np.ndarray:
    '''How far the music drops under a voice, at each sample: each track's own, where it plays.'''
    out = np.zeros(n)
    for m in ep.music:
        a, b = span(m, tl)
        out[int(a * SR) : min(n, int(b * SR))] = np.maximum(out[int(a * SR) : min(n, int(b * SR))], min(1.0, max(0.0, float(m.duck))))
    return out


def track(ep: Scene, m, tl: Timeline, n: int) -> np.ndarray:
    '''One music track laid where it plays, looped or ending, faded in and out.'''
    path = ep.sound(m.file)
    if not path:
        raise SceneError(f'music {m.file} is not beside the scene, in its sounds/, or in {ep.project_dir.name}/global/sounds/')
    x = load(path)[int(max(0.0, m.skip) * SR) :]
    a, b = span(m, tl)
    i, j = int(a * SR), min(n, int(b * SR))
    out = np.zeros((n, 2))
    if j <= i or not len(x):
        return out
    want = j - i
    if m.loop and len(x) < want:
        x = np.concatenate([x] * (want // len(x) + 1))
    x = x[:want]
    f = min(int(max(0.0, m.fade) * SR), len(x) // 2)
    if f:
        ramp = np.linspace(0, 1, f) ** 2
        x[:f] *= ramp[:, None]
        x[-f:] *= ramp[::-1][:, None]
    out[i : i + len(x)] = x * float(m.level)
    return out


def loudness(x: np.ndarray) -> float:
    '''Integrated loudness in LUFS.'''
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-nostats', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-af', 'loudnorm=print_format=json', '-f', 'null', '-']
    p = subprocess.run(cmd, input=x.astype('<f4').tobytes(), capture_output=True)
    found = re.search(rb'\{[^{}]*"input_i"[^{}]*\}', p.stderr)
    try:
        return float(json.loads(found.group(0))['input_i'])
    except (AttributeError, ValueError):
        return float('-inf')


def write(ep: Scene, tl: Timeline, path: Path) -> Path:
    '''The finished track, at the project loudness with peaks held under full scale.'''
    x = mix(ep, tl)
    now, want = loudness(x), float(ep.option('sound.loudness', -16))
    if np.isfinite(now):
        x = x * 10 ** (min(want - now, 24) / 20)
    ceiling = 0.89
    over = np.abs(x) > ceiling * 0.7
    k = ceiling * 0.7
    x = np.where(over, np.sign(x) * (k + (ceiling - k) * np.tanh((np.abs(x) - k) / (ceiling - k))), x)
    save(path, x)
    return path


def save(path: Path, x: np.ndarray, rate: int = SR) -> None:
    import wave

    x = np.atleast_2d(x.T).T
    tmp = path.with_suffix('.part')
    with wave.open(str(tmp), 'wb') as w:
        w.setnchannels(x.shape[1])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    tmp.replace(path)
