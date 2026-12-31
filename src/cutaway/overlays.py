'''What a part lays over its picture: clips, pictures, and a few effects drawn here.

    over:
      - {file: sparks.webm, at: 1.2, blend: screen}
      - {effect: flash, at: end-0.3}
      - {effect: grain, amount: 0.4}

Times are seconds into the part, as `at` is for a line or a sound.
'''

from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from .camera import keyed, when
from .layout import PICTURES
from .model import Over, Scene, SceneError

#: the effects drawn here, and what each looks like
KINDS = {
    'flash': 'a burst of light that fades: color, for (0.5)',
    'grain': 'film grain: amount',
    'glitch': 'a broken signal, torn and colour-split: amount',
    'scanlines': 'an old screen: amount',
    'tint': 'a wash of colour: color, amount',
}
#: how long each lasts when for is left out; None is to the end of the part
LASTS = {'flash': 0.5}


def colour(ep: Scene, name: str, default: str) -> np.ndarray:
    '''BGR, 0 to 255, from #rrggbb or a name in the palette.'''
    value = str((ep.option('palette') or {}).get(name, name) if name else default)
    if not value.startswith('#') or len(value) not in (4, 7):
        raise SceneError(f'over: {name!r} is not a colour; use #rrggbb or a name from palette')
    if len(value) == 4:
        value = '#' + ''.join(ch * 2 for ch in value[1:])
    r, g, b = (int(value[i : i + 2], 16) for i in (1, 3, 5))
    return np.array([b, g, r], np.float32)


@lru_cache(maxsize=32)
def probe(path: str) -> tuple[float, bool, str]:
    '''A clip's length in seconds, whether it can be see-through, and its codec.'''
    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=codec_name,pix_fmt:format=duration:stream_tags=alpha_mode', '-of', 'json', path]
    p = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode:
        raise SceneError(f'{path} is not a clip ffmpeg can read: {p.stderr.strip()[-200:]}')
    info = json.loads(p.stdout or '{}')
    stream = (info.get('streams') or [{}])[0]
    tags = stream.get('tags') or {}
    alpha = 'a' in str(stream.get('pix_fmt', '')).replace('yuvj', 'yuv').split('p')[0] or str(tags.get('alpha_mode', tags.get('ALPHA_MODE', ''))) == '1'
    alpha = alpha or Path(path).suffix.lower() == '.gif'
    return float((info.get('format') or {}).get('duration') or 0), alpha, str(stream.get('codec_name', ''))


class Reader:
    '''A clip's frames in order, at the film's rate and the size it is laid at, with its alpha.'''

    def __init__(self, path: Path, size: tuple[int, int], fps: int, speed: float, skip: float):
        self.path, self.size, self.fps, self.speed, self.skip = path, size, fps, speed, skip
        self.length, self.alpha, self.codec = probe(str(path))
        self.proc: Optional[subprocess.Popen] = None
        self.next, self.last = -1, None

    @property
    def frames(self) -> int:
        '''How many frames it lasts in the film.'''
        return max(1, int((self.length - self.skip) / self.speed * self.fps))

    def frame(self, n: int) -> Optional[np.ndarray]:
        '''BGRA, or None past its end.'''
        if n >= self.frames:
            return None
        if self.proc is None or n != self.next:
            self.close()
            w, h = self.size
            # libvpx keeps a WebM's see-through parts; ffmpeg's own decoder drops them
            decoder = {'vp9': ['-c:v', 'libvpx-vp9'], 'vp8': ['-c:v', 'libvpx']}.get(self.codec, []) if self.alpha else []
            start = self.skip + n * self.speed / self.fps
            chain = f'setpts=PTS/{self.speed},fps={self.fps},scale={w}:{h}:flags=area' if self.speed != 1 else f'fps={self.fps},scale={w}:{h}:flags=area'
            cmd = ['ffmpeg', '-nostdin', '-v', 'error', *decoder, '-ss', f'{start:.5f}', '-i', str(self.path), '-vf', chain, '-f', 'rawvideo', '-pix_fmt', 'bgra', '-']
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        data = self.proc.stdout.read(self.size[0] * self.size[1] * 4)
        self.next = n + 1
        if len(data) == self.size[0] * self.size[1] * 4:
            self.last = np.frombuffer(data, np.uint8).reshape(self.size[1], self.size[0], 4)
        elif self.last is None:
            raise SceneError(f'{self.path} could not be read')
        return self.last

    def close(self) -> None:
        if self.proc:
            self.proc.kill()
            self.proc.stdout.close()
            self.proc.wait()
            self.proc = None


class Layers:
    '''Draws a part's over on its frames. One for each worker, so clips are read once and in order.'''

    def __init__(self, ep: Scene, size: tuple[int, int]):
        self.ep, self.size = ep, size
        self.readers: dict[tuple, Reader] = {}
        self.pictures: dict[tuple, np.ndarray] = {}

    def path(self, o: Over) -> Path:
        found = self.ep.clip(o.file)
        if not found:
            raise SceneError(f'over: {o.file} is not beside the scene, in its clips/, or in {self.ep.project_dir.name}/global/clips/')
        return found

    def place(self, o: Over) -> tuple[int, int, int, int]:
        '''Where it goes, in pixels: x, y, width, height.'''
        w, h = self.size
        left, top, width, height = o.box or (0, 0, 100, 100)
        x, y = round(w * left / 100), round(h * top / 100)
        return x, y, max(2, round(w * width / 100)), max(2, round(h * height / 100))

    def span(self, o: Over, part_length: float) -> tuple[float, float]:
        '''When it starts and ends, in seconds into the part.'''
        start = when(o.at, part_length)
        if o.length is not None:
            return start, start + when(o.length, part_length)
        if o.effect:
            last = LASTS.get(o.effect)
            return start, start + last if last else part_length
        if Path(o.file).suffix.lower() in PICTURES or o.loop:
            return start, part_length
        length, _, _ = probe(str(self.path(o)))
        return start, start + max(0.0, length - o.skip) / o.speed

    def draw(self, im: np.ndarray, part, s: float, part_length: float, seed: int) -> np.ndarray:
        '''Every over of the part at ``s`` seconds into it.'''
        for i, o in enumerate(part.over):
            a, b = self.span(o, part_length)
            if not a <= s < b:
                continue
            u = s - a
            k = keyed(o.opacity, u, b - a)
            if o.fade > 0:
                k *= min(1.0, u / o.fade, (b - s) / o.fade)
            if k <= 0.001:
                continue
            n = round(s * self.ep.fps) + seed * 1009 + i * 31
            if o.effect:
                im = getattr(self, o.effect)(im, o, u, b - a, k, n)
            else:
                im = self.lay(im, o, i, u, k)
        return im

    # ── clips and pictures ─────────────────────────────────────────────────────────────

    def lay(self, im: np.ndarray, o: Over, i: int, u: float, k: float) -> np.ndarray:
        x, y, w, h = self.place(o)
        path = self.path(o)
        if path.suffix.lower() in PICTURES:
            key = (str(path), w, h)
            if key not in self.pictures:
                pic = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
                if pic is None:
                    raise SceneError(f'{path} is not a picture')
                if pic.dtype != np.uint8:
                    pic = cv2.convertScaleAbs(pic, alpha=1 / 257)
                pic = cv2.cvtColor(pic, cv2.COLOR_GRAY2BGRA if pic.ndim == 2 else cv2.COLOR_BGR2BGRA) if pic.ndim == 2 or pic.shape[2] == 3 else pic
                self.pictures[key] = cv2.resize(pic, (w, h), interpolation=cv2.INTER_AREA)
            top = self.pictures[key]
        else:
            key = (str(path), w, h, o.speed, o.skip, i)
            if key not in self.readers:
                self.readers[key] = Reader(path, (w, h), self.ep.fps, o.speed, o.skip)
            r = self.readers[key]
            f = round(u * self.ep.fps)
            top = r.frame(f % r.frames if o.loop else f)
            if top is None:
                return im
            if not r.alpha:
                top = np.dstack([top[..., :3], np.full(top.shape[:2], 255, np.uint8)])
        return blend(im, top, x, y, o.blend, k)

    def close(self) -> None:
        for r in self.readers.values():
            r.close()
        self.readers.clear()

    # ── effects drawn here ─────────────────────────────────────────────────────────────

    def flash(self, im, o: Over, u, length, k, n):
        c = colour(self.ep, o.color, '#ffffff')
        rise = min(0.04, length / 4)
        level = (u / rise if u < rise else max(0.0, 1 - (u - rise) / max(1e-6, length - rise)) ** 1.6) * k * keyed(o.amount, u, length)
        return self.wash(im, o, c, min(1.0, level), 'add')

    def tint(self, im, o: Over, u, length, k, n):
        return self.wash(im, o, colour(self.ep, o.color, '#ff8a3d'), min(1.0, 0.35 * k * keyed(o.amount, u, length)), 'normal')

    def wash(self, im, o: Over, c: np.ndarray, level: float, how: str):
        x, y, w, h = self.place(o)
        top = np.empty((h, w, 4), np.uint8)
        top[..., :3] = np.clip(c, 0, 255).astype(np.uint8)
        top[..., 3] = 255
        return blend(im, top, x, y, how if o.blend == 'normal' else o.blend, level)

    def grain(self, im, o: Over, u, length, k, n):
        amount = keyed(o.amount, u, length) * k
        h, w = im.shape[:2]
        rng = np.random.default_rng(n & 0xFFFFFFFF)
        small = rng.normal(0, 1, (h // 2 + 1, w // 2 + 1)).astype(np.float32)
        noise = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)[:h, :w] * (22 * amount)
        return np.clip(im.astype(np.float32) + noise[..., None], 0, 255).astype(np.uint8)

    def scanlines(self, im, o: Over, u, length, k, n):
        amount = min(1.0, keyed(o.amount, u, length) * k)
        h = im.shape[0]
        step = max(2, round(h / 270))
        rows = (np.arange(h) % step < step / 2).astype(np.float32)
        roll = 0.06 * np.sin((np.arange(h) / h + u * 0.35) * 2 * np.pi)
        shade = 1 - amount * (0.28 * rows + roll + 0.06)
        return np.clip(im.astype(np.float32) * shade[:, None, None], 0, 255).astype(np.uint8)

    def glitch(self, im, o: Over, u, length, k, n):
        amount = keyed(o.amount, u, length) * k
        rng = np.random.default_rng(n & 0xFFFFFFFF)
        if rng.random() > 0.35 + 0.5 * min(1.0, amount):
            return im  # a signal that breaks now and then
        h, w = im.shape[:2]
        out = im.copy()
        shift = max(1, round(w * 0.006 * amount))
        out[..., 2] = np.roll(im[..., 2], shift, axis=1)
        out[..., 0] = np.roll(im[..., 0], -shift, axis=1)
        for _ in range(int(2 + 6 * amount)):
            y0 = int(rng.integers(0, h))
            y1 = min(h, y0 + int(rng.integers(2, max(3, h // 18))))
            out[y0:y1] = np.roll(out[y0:y1], int(rng.integers(-w // 12, w // 12 + 1) * amount), axis=1)
        return out


def blend(im: np.ndarray, top: np.ndarray, x: int, y: int, how: str, k: float) -> np.ndarray:
    '''Lays BGRA ``top`` on BGR ``im`` with its corner at x, y.'''
    H, W = im.shape[:2]
    h, w = top.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return im
    t = top[y0 - y : y1 - y, x0 - x : x1 - x].astype(np.float32)
    u = im[y0:y1, x0:x1].astype(np.float32)
    rgb, a = t[..., :3], t[..., 3:4] / 255 * min(1.0, max(0.0, k))
    if how == 'screen':
        made = 255 - (255 - rgb) * (255 - u) / 255
    elif how == 'add':
        made = np.minimum(255, rgb + u)
    elif how == 'multiply':
        made = rgb * u / 255
    else:
        made = rgb
    out = im.copy()
    out[y0:y1, x0:x1] = np.clip(made * a + u * (1 - a), 0, 255).astype(np.uint8)
    return out


def files(ep: Scene, parts) -> list[Path]:
    '''Every clip and picture the parts lay over, each found; for knowing when a cut must be drawn again.'''
    out = []
    for part in parts:
        for o in part.over:
            if o.file:
                found = ep.clip(o.file)
                if not found:
                    raise SceneError(f'part {part.name!r}: over {o.file} is not beside the scene, in its clips/, or in {ep.project_dir.name}/global/clips/')
                out.append(found)
    return out
