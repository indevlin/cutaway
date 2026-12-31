'''Drawing cards. docs/cards.md describes the layers.'''

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import styles
from .camera import ease
from .model import Scene, SceneError, View, make_view
from .sign import MARGIN, Sign, bgr, push

FONTS = Path(__file__).resolve().parent / 'fonts'
#: Fonts a project can name; Cutaway's plain one stands in.
ROLES = ('captions', 'titles', 'credits')
KINDS = ('fill', 'view', 'art', 'text', 'box', 'neon', 'paint', 'scan')
WAYS = ('cut', 'fade', 'drop', 'rise', 'slide', 'wipe')


def font(ep: Scene, name: str) -> Path:
    '''A name in the project's fonts, else one of Cutaway's, else a file.'''
    given = (ep.option('fonts', {}) or {}).get(name)
    if not given and name in ROLES:
        name = 'plain'
    p = ep.file(given) if given else FONTS / f'{name}.ttf' if (FONTS / f'{name}.ttf').is_file() else ep.file(name)
    if not p.is_file():
        own = ', '.join(sorted(f.stem for f in FONTS.glob('*.ttf')))
        raise SceneError(f'font {p} not found' if given else f'no font called {name}: name one in project.yaml fonts, or use {own}')
    return p


def words(ep: Scene) -> dict:
    return {'name': ep.option('name', ''), 'subtitle': ep.option('subtitle', ''), 'title': ep.title, 'number': ep.number}


def colour(ep: Scene, value: Any) -> np.ndarray:
    '''A #hex colour, or a name from the project's palette.'''
    value = str(value)
    return bgr(str((ep.option('palette', {}) or {}).get(value, value)))


def resolved(ep: Scene, card: str) -> dict:
    spec = ep.option(f'cards.{card}')
    if spec is None:
        raise SceneError(f'no card called {card!r} in project.yaml cards')
    out = styles.resolve(card, spec, ep.project_dir)
    for n, layer in enumerate(out['layers']):
        if not isinstance(layer, dict) or len([k for k in KINDS if k in layer]) != 1:
            raise SceneError(f'card {card!r} layer {n + 1}: needs one of {", ".join(KINDS)}')
        if layer.get('in', 'cut') not in WAYS:
            raise SceneError(f'card {card!r} layer {n + 1}: in is {", ".join(WAYS)}')
    return out


def kind(layer: dict) -> str:
    return next(k for k in KINDS if k in layer)


def shown(layer: dict) -> bool:
    '''A layer whose picture or words were left empty is not drawn.'''
    value = layer[kind(layer)]
    return value not in (None, '', False, [])


def views(ep: Scene, card: str) -> list[View]:
    '''Every view a card looks at.'''
    out = []
    for layer in filter(shown, resolved(ep, card)['layers']):
        spec = layer['view'] if 'view' in layer else layer.get('behind')
        if spec:
            out.append(make_view(spec, ep.views, f'card {card!r}', shape=ep.shape))
    return out


def files(ep: Scene, card: str) -> list[Path]:
    '''Every file a card is drawn from.'''
    out = [ep.picture(v.shot) for v in views(ep, card)]
    for layer in filter(shown, resolved(ep, card)['layers']):
        if 'art' in layer:
            p = ep.file(layer['art'])
            if not p.is_file():
                raise SceneError(f'card {card!r}: {p} not found')
            out.append(p)
        if kind(layer) in ('text', 'neon', 'paint'):
            out.append(font(ep, str(layer.get('font', {'neon': 'neon', 'paint': 'stencil'}.get(kind(layer), 'plain')))))
    return out


def fingerprint(ep: Scene, card: str) -> str:
    '''Changes when anything the card is drawn from does.'''
    h = hashlib.sha1(json.dumps([ep.option(f'cards.{card}'), resolved(ep, card), ep.option('palette'), ep.option('name'), ep.option('subtitle'), ep.size, ep.fps], default=str, sort_keys=True).encode())
    for p in files(ep, card):
        h.update(p.read_bytes())
    return h.hexdigest()


# ── frozen cards ────────────────────────────────────────────────────────────────────────


class Clip:
    '''Reads a frozen card's frames in order.'''

    def __init__(self, path: Path, size: tuple[int, int], fps: int):
        self.path, self.size, self.fps = path, size, fps
        self.proc: Optional[subprocess.Popen] = None
        self.next, self.last = 0, None

    def frame(self, n: int) -> np.ndarray:
        if self.proc is None or n != self.next:
            self.close()
            w, h = self.size
            cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', f'{n / self.fps:.5f}', '-i', str(self.path), '-vf',
                   f'scale={w}:{h}:flags=area+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-']
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        data = self.proc.stdout.read(self.size[0] * self.size[1] * 3)
        self.next = n + 1
        if len(data) == self.size[0] * self.size[1] * 3:
            self.last = np.frombuffer(data, np.uint8).reshape(self.size[1], self.size[0], 3)
        elif self.last is None:
            raise SceneError(f'{self.path} could not be read')
        return self.last

    def close(self) -> None:
        if self.proc:
            self.proc.kill()
            self.proc.stdout.close()
            self.proc.wait()
            self.proc = None


# ── drawing ─────────────────────────────────────────────────────────────────────────────


@lru_cache(maxsize=256)
def lettering(text: str, path: str, px: int, space: float, width: int, lines: int = 2) -> list[np.ndarray]:
    '''Each line of the text as a mask, wrapped to a width, and smaller when it takes more lines than it may.'''
    f = ImageFont.truetype(path, px)

    def long(s: str) -> float:
        return f.getlength(s) + space * px * max(0, len(s) - 1)

    def wrap(room: float) -> list[str]:
        rows = ['']
        for word in text.split(' '):
            trial = f'{rows[-1]} {word}' if rows[-1] else word
            if rows[-1].strip() and long(trial) > room:
                rows.append(word)
            else:
                rows[-1] = trial
        return rows

    rows = wrap(width)
    if len(rows) > lines and px > 10:
        return lettering(text, path, int(px * 0.94), space, width, lines)
    if len(rows) > 1:  # as narrow as the same number of lines allows, so they come out even
        rows = next(r for r in (wrap(width * n / 20) for n in range(6, 21)) if len(r) == len(rows) and max(map(long, r)) <= max(width, max(map(long, rows))))
    most = max(map(long, rows))
    if most > width and px > 10:
        return lettering(text, path, max(8, min(px - 1, int(px * width / most))), space, width, lines)
    out, pad = [], px // 4
    for row in rows:
        im = Image.new('L', (int(long(row)) + pad * 2 + 2, int(px * 1.36)))
        d, x = ImageDraw.Draw(im), float(pad)
        if space:
            for ch in row:
                d.text((x, px * 0.68), ch, font=f, fill=255, anchor='lm')
                x += f.getlength(ch) + space * px
        else:
            d.text((x, px * 0.68), row, font=f, fill=255, anchor='lm')
        out.append(np.array(im))
    return out


class Card:
    '''One card at one size, with what doesn't move drawn once.'''

    def __init__(self, painter, name: str):
        self.p, self.ep, self.name = painter, painter.ep, name
        self.size, self.k = painter.size, painter.k
        spec = resolved(self.ep, name)
        self.layers = [layer for layer in spec['layers'] if shown(layer)]
        self.fade = [float(v) for v in spec['fade']]
        self.words = words(self.ep)
        self.still: dict[int, Any] = {}

    def once(self, n: int, make):
        if n not in self.still:
            self.still[n] = make()
        return self.still[n]

    def number(self, layer: dict, key: str, default: float) -> float:
        try:
            return float(layer.get(key, default))
        except (TypeError, ValueError):
            raise SceneError(f'card {self.name!r}: {key} is {layer[key]!r}, not a number') from None

    def moment(self, layer: dict, key: str, default: float, length: float) -> float:
        from .camera import when

        try:
            return when(layer.get(key, default), length)
        except SceneError:
            raise SceneError(f'card {self.name!r}: {key} is {layer[key]!r}, not a time; use seconds, or end-0.5') from None

    def frame(self, s: float, length: float) -> np.ndarray:
        from .picture import dim

        w, h = self.size
        im = np.zeros((h, w, 3), np.uint8)
        for n, layer in enumerate(self.layers):
            start, end = self.moment(layer, 'start', 0, length), layer.get('end')
            if s < start or (end is not None and s >= self.moment(layer, 'end', length, length)):
                continue
            im = getattr(self, f'draw_{kind(layer)}')(n, layer, im, s - start, length - start)
        a, b = self.fade
        k = min(1.0, s / a if a else 1.0, max(0.0, length - 0.05 - s) / b if b else 1.0)
        return dim(im, k)

    # ── pictures and shapes ─────────────────────────────────────────────────────────

    def draw_fill(self, n, layer, im, s, length):
        im[:] = (colour(self.ep, layer['fill']) * 255).round()
        return im

    def draw_view(self, n, layer, im, s, length):
        from .picture import dim

        v = make_view(layer['view'], self.ep.views, f'card {self.name!r}', shape=self.ep.shape)
        return dim(self.p.blur(self.p.view(v, s, length, 0), self.number(layer, 'blur', 0)), self.number(layer, 'dim', 1))

    def draw_art(self, n, layer, im, s, length):
        w, h = self.size
        art = self.p.asset(str(layer['art']), max(2, round(w * self.number(layer, 'width', 100) / 100)))
        x, y = self.at(layer)
        top, left = y * h / 100 - art.shape[0] / 2, x * w / 100 - art.shape[1] / 2
        dx, dy, a = self.entrance(layer, s, top + art.shape[0], left + art.shape[1])
        if layer.get('shadow') and dy + top + art.shape[0] > 0:
            self.shade(im, left + dx, top + dy, art.shape[1], art.shape[0])
        self.paste(im, art, left + dx, top + dy, a)
        return im

    def draw_box(self, n, layer, im, s, length):
        w, h = self.size
        x, y, bw, bh = (float(v) for v in layer['box'])
        x, y, bw, bh = x * w / 100, y * h / 100, bw * w / 100, bh * h / 100
        dx, dy, a = self.entrance(layer, s, y + bh, x + bw)
        if layer.get('in') == 'wipe':
            bw *= ease(s / self.number(layer, 'over', 0.5))
        x0, y0, x1, y1 = (int(round(v)) for v in (max(0, x + dx), max(0, y + dy), min(w, x + dx + bw), min(h, y + dy + bh)))
        a *= self.number(layer, 'alpha', 1)
        if x1 > x0 and y1 > y0 and a > 0:
            solid = np.empty((y1 - y0, x1 - x0, 3), np.uint8)
            solid[:] = (colour(self.ep, layer.get('color', '#000000')) * 255).round()
            im[y0:y1, x0:x1] = cv2.addWeighted(solid, a, im[y0:y1, x0:x1], 1 - a, 0)
        return im

    def draw_scan(self, n, layer, im, s, length):
        '''A worn screen: dark lines, a slow bright band and a little flicker.'''
        w, h = self.size
        strength = float(layer['scan'])

        def lines():
            step = max(2, round(4 * self.k))
            rows = np.where(np.arange(h) % step < step / 2, 1.0, 1 - 0.55 * strength)
            x, y = np.linspace(-1, 1, w)[None, :], np.linspace(-1, 1, h)[:, None]
            return cv2.merge([(rows[:, None] * np.clip(1.08 - 0.45 * strength * (x**2 + y**2), 0, 1) * 255).astype(np.uint8)] * 3)

        im = cv2.multiply(im, self.once(n, lines), scale=1 / 255)
        band = int((s * 0.23 % 1.3 - 0.15) * h)
        a, b = max(0, band), min(h, band + int(h * 0.12))
        if b > a:
            im[a:b] = cv2.convertScaleAbs(im[a:b], alpha=1 + 0.25 * strength)
        return cv2.convertScaleAbs(im, alpha=1 - 0.05 * strength * (math.sin(s * 53) * math.sin(s * 17) + 1) / 2)

    # ── words ───────────────────────────────────────────────────────────────────────

    def rows(self, layer: dict, value: Any) -> list[str]:
        given = value if isinstance(value, list) else [value]
        rows = [styles.worded(v, self.words) for v in given]
        return [r.upper() for r in rows] if layer.get('case') == 'upper' else rows

    def draw_text(self, n, layer, im, s, length):
        w, h = self.size
        px = max(8, round(self.number(layer, 'size', 60) * self.k))
        path = str(font(self.ep, str(layer.get('font', 'plain'))))
        rows = [r for r in self.rows(layer, layer['text'])]
        if not any(r.strip() for r in rows):
            return im
        typed = layer.get('type')
        total = sum(map(len, rows))
        left = int(max(0, s) * float(typed)) if typed else total
        ink = (colour(self.ep, layer.get('color', '#ffffff')) * 255).round()
        across, down = self.at(layer)
        align, step = layer.get('align', 'center'), self.number(layer, 'leading', 1.22) * px

        def masks():
            room = int(w * self.number(layer, 'width', 86) / 100)
            made = [lettering(r, path, px, self.number(layer, 'space', 0), room, int(self.number(layer, 'lines', 2))) if r.strip() else [None] for r in rows]
            return made

        made = self.once(n, masks)
        count = sum(map(len, made))
        smaller = min((m.shape[0] / 1.36 / px for group in made for m in group if m is not None), default=1)
        step *= max(smaller, 0.4) if count == 1 else 1
        dx, dy, a = self.entrance(layer, s, h, w)
        y, cursor = down * h / 100 - step * (count - 1) / 2, None
        for row, group in zip(rows, made):
            for m in group:
                if m is None:
                    y += step
                    continue
                pad = m.shape[0] / 1.36 / 4
                x = across * w / 100 - {'left': pad, 'right': m.shape[1] - pad}.get(align, m.shape[1] / 2)
                part = m
                if typed:
                    share = min(1.0, max(0.0, left / max(1, len(row))))
                    left -= len(row)
                    cut = int(pad + (m.shape[1] - 2 * pad) * share)
                    part = m.copy()
                    part[:, cut:] = 0
                    if share > 0:
                        cursor = (x + cut, y, pad * 4)
                if layer.get('shadow', True) and not typed:
                    self.stamp(im, self.soft(m), x + dx, y + dy - m.shape[0] / 2, np.zeros(3), 0.75 * a)
                self.stamp(im, part, x + dx, y + dy - m.shape[0] / 2, ink, a)
                y += step
        if typed and cursor and (left < 0 or s * 1.6 % 1 < 0.55):
            x, y, size = cursor
            cv2.rectangle(im, (int(x + size * 0.12), int(y - size * 0.4)), (int(x + size * 0.6), int(y + size * 0.4)), tuple(map(float, ink)), -1)
        return im

    @staticmethod
    def soft(m: np.ndarray) -> np.ndarray:
        px = m.shape[0] / 1.36
        return cv2.convertScaleAbs(cv2.GaussianBlur(cv2.dilate(m, np.ones((3, 3), np.uint8)), (0, 0), max(0.6, px * 0.09)), alpha=1.3)

    # ── on a wall ───────────────────────────────────────────────────────────────────

    def wall(self, layer: dict) -> np.ndarray:
        from .camera import look, matrix
        from .picture import opaque

        size = tuple(int(v * MARGIN) // 2 * 2 for v in self.size)
        if not layer.get('behind'):
            out = np.empty((size[1], size[0], 3), np.uint8)
            out[:] = (colour(self.ep, layer.get('ground', '#3a3f3f')) * 255).round()
            return out
        v = make_view(layer['behind'], self.ep.views, f'card {self.name!r}', shape=self.ep.shape)
        im = opaque(str(self.ep.picture(v.shot)))
        return look(im, matrix(im.shape, size, *v.focus, v.zoom, v.roll, (0, 0), v.loose), size)

    def draw_neon(self, n, layer, im, s, length):
        def make():
            lines = []
            for line in layer['neon']:
                text = styles.worded(line.get('text'), self.words)
                lines.append({**line, 'text': text.upper() if layer.get('case') == 'upper' else text, 'color': colour(self.ep, line.get('color', '#ff5a3c'))})
            return Sign(self.wall(layer), self.number(layer, 'dark', 0.16), lines, str(font(self.ep, str(layer.get('font', 'neon')))), self.k)

        return self.once(n, make).frame(s, length, self.size)

    def draw_paint(self, n, layer, im, s, length):
        '''Words sprayed on a wall: its dirt and light show through, and they've worn.'''
        def make():
            wall = self.wall(layer).astype(np.float32) * self.number(layer, 'light', 0.6)
            h, w = wall.shape[:2]
            rnd = np.random.default_rng(7)
            grain = cv2.resize(rnd.random((h // 3, w // 3), np.float32), (w, h), interpolation=cv2.INTER_LINEAR)
            patch = cv2.resize(rnd.random((h // 60 + 2, w // 60 + 2), np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
            grey = cv2.cvtColor(wall, cv2.COLOR_BGR2GRAY)
            worn = np.clip(1.35 - self.number(layer, 'wear', 0.4) * (0.9 * grain + 1.3 * patch), 0, 1)
            even = cv2.GaussianBlur(grey, (0, 0), 40 * self.k) + 1
            shade = np.clip(grey / even, 0.35, 1.5) * np.clip(even / max(1.0, float(even.mean())), 0.55, 1.5)
            path = str(font(self.ep, str(layer.get('font', 'stencil'))))
            for line in layer['paint']:
                text = styles.worded(line.get('text'), self.words).upper()
                if not text.strip():
                    continue
                px = max(8, round(float(line.get('size', 120)) * self.k * MARGIN))
                group = lettering(text, path, px, float(line.get('space', 0.03)), int(w * 0.84))
                y = float(line.get('y', 50)) * h / 100 - px * 1.05 * (len(group) - 1) / 2
                canvas = np.zeros((h, w), np.uint8)
                for m in group:
                    self.mask_into(canvas, m, w / 2 - m.shape[1] / 2, y - m.shape[0] / 2)
                    y += px * 1.05
                halo = cv2.GaussianBlur(canvas, (0, 0), 5 * self.k + 0.5).astype(np.float32) / 255 * 0.10
                a = np.maximum(canvas.astype(np.float32) / 255 * worn, halo * grain)[..., None] * 0.94
                ink = colour(self.ep, line.get('color', '#e8e2d0')) * 255 * self.number(layer, 'light', 0.6) * 1.15
                wall = wall * (1 - a) + ink[None, None] * shade[..., None] * a
            return wall.clip(0, 255).astype(np.uint8)

        return push(self.once(n, make), s, length, self.size)

    # ── placing ─────────────────────────────────────────────────────────────────────

    @staticmethod
    def at(layer: dict) -> tuple[float, float]:
        x, y = layer.get('at', (50, 50))
        return float(x), float(y)

    def entrance(self, layer: dict, s: float, above: float, beside: float) -> tuple[float, float, float]:
        '''How far from its place a layer is, and how solid. above and beside are far enough to be off the frame.'''
        way, over = layer.get('in', 'cut'), self.number(layer, 'over', 0.5)
        u = min(1.0, max(0.0, s / over)) if over else 1.0
        if way == 'fade':
            return 0, 0, ease(u)
        if way == 'rise':
            return 0, (1 - ease(u)) * 40 * self.k, ease(u)
        if way == 'slide':
            return -beside * (1 - ease(u)), 0, 1
        if way == 'drop':
            bounce = 26 * self.k * math.exp(-(s - over) * 8) * math.sin((s - over) * 34) if s > over else 0
            return 0, -above * (1 - u * u) + bounce, 1
        return 0, 0, 1

    def shade(self, im, x, y, w, h) -> None:
        edge = np.zeros(im.shape[:2], np.uint8)
        g = int(14 * self.k)
        cv2.rectangle(edge, (int(x), int(y) - 6), (int(x + w), int(y + h) + g), 170, -1)
        small = cv2.resize(edge, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
        soft = cv2.resize(cv2.GaussianBlur(small, (0, 0), max(0.5, 4.5 * self.k)), (im.shape[1], im.shape[0]))
        im[:] = cv2.multiply(im, cv2.merge([255 - soft] * 3), scale=1 / 255)

    @staticmethod
    def overlap(im, art, x, y):
        h, w = art.shape[:2]
        x, y = int(round(x)), int(round(y))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(im.shape[1], x + w), min(im.shape[0], y + h)
        if x1 <= x0 or y1 <= y0:
            return None
        return (slice(y0, y1), slice(x0, x1)), art[y0 - y : y1 - y, x0 - x : x1 - x]

    def paste(self, im, art, x, y, a) -> None:
        from .picture import mix

        hit = self.overlap(im, art, x, y)
        if hit and a > 0:
            where, piece = hit
            alpha = piece[..., 3] if a >= 1 else cv2.convertScaleAbs(piece[..., 3], alpha=a)
            im[where] = mix(piece[..., :3].copy(), alpha, im[where])

    def stamp(self, im, mask, x, y, ink, a) -> None:
        '''A flat colour through a mask.'''
        hit = self.overlap(im, mask, x, y)
        if hit and a > 0:
            where, piece = hit
            alpha = cv2.merge([piece.copy() if a >= 1 else cv2.convertScaleAbs(piece, alpha=a)] * 3)
            solid = np.empty(alpha.shape, np.uint8)
            solid[:] = ink
            im[where] = cv2.add(cv2.multiply(solid, alpha, scale=1 / 255), cv2.multiply(im[where], 255 - alpha, scale=1 / 255))

    def mask_into(self, canvas, mask, x, y) -> None:
        hit = self.overlap(canvas, mask, x, y)
        if hit:
            canvas[hit[0]] = np.maximum(canvas[hit[0]], hit[1])
