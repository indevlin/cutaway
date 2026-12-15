'''Drawing one frame.'''

from __future__ import annotations

import math
from functools import lru_cache
from typing import Optional

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import cutout
from .camera import ease, hand, keyed, look, matrix, place
from .director import Cut, Spoken
from .model import Scene, SceneError, View, make_view
from .sign import MARGIN, Sign


@lru_cache(maxsize=24)
def read(path: str) -> np.ndarray:
    im = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if im is None:
        raise SceneError(f'{path} is not a picture')
    if im.dtype != np.uint8:
        im = cv2.convertScaleAbs(im, alpha=1 / 257)
    return im


def opaque(path: str) -> np.ndarray:
    im = read(path)
    if im.ndim == 2:
        return cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    return im[..., :3] if im.shape[2] == 4 else im


def mix(top: np.ndarray, alpha: np.ndarray, under: np.ndarray) -> np.ndarray:
    a = cv2.merge([alpha] * 3)
    return cv2.add(cv2.multiply(top, a, scale=1 / 255), cv2.multiply(under, 255 - a, scale=1 / 255))


def dim(im: np.ndarray, k: float) -> np.ndarray:
    return im if 0.999 <= k <= 1.001 else cv2.convertScaleAbs(im, alpha=max(0.0, k))


#: Effects as keyed values, in seconds into the part.
EFFECTS = {
    'wake': {
        'eyes': [[0.2, 0], [0.7, 0.22], [1.0, 0.02], [1.5, 0.03], [2.1, 0.5], [2.7, 0.05], [3.1, 0.04], [3.8, 0.62], [4.2, 0.5], [5.0, 1.1]],
        'blur': [[0, 34], [1.0, 26], [2.4, 20], [4.6, 5], [5.6, 1.2], [6.4, 0]],
        'double': [[0, 60], [2.6, 46], [4.8, 16], [6.2, 0]],
    },
    'rise': {
        'eyes': [[0, 1.1], [1.0, 0.8], [1.3, 0.35], [1.6, 0.75], [2.5, 0.5], ['end-0.2', 0]],
        'blur': [[0, 3], [1.15, 23], [2.3, 3]],
        'double': [[0, 8], [1.15, 42], [2.3, 8]],
    },
    'come-to': {
        'eyes': [[0, 0], [0.5, 0.9], [0.75, 1.1]],
        'blur': [[0, 14], [0.9, 8], [1.8, 0]],
        'double': [[0, 34], [1.8, 0]],
    },
    'pass-out': {
        'eyes': [['end-2.4', 1.1], ['end-1.8', 0.3], ['end-1.4', 0.7], ['end-0.5', 0], ['end', 0]],
        'blur': [['end-3', 0], ['end-0.5', 26]],
        'double': [['end-3', 0], ['end-0.5', 50]],
    },
    'drunk': {'blur': [[0, 1.6]], 'double': [[0, 16]]},
    'flicker': {'light': [[0, 1]]},
    'fade-in': {'dim': [[0, 0], [0.8, 1]]},
    'fade-out': {'dim': [['end-0.8', 1], ['end', 0]]},
}


class Painter:
    '''Draws a scene's frames. One per process.'''

    def __init__(self, ep: Scene, scale: float = 1.0, captions: Optional[bool] = None):
        self.ep = ep
        self.size = (int(ep.size[0] * scale) // 2 * 2, int(ep.size[1] * scale) // 2 * 2)
        self.k = self.size[1] / 1080  # output pixels for each one at 1080p
        self.captions = ep.captions == 'burn' if captions is None else captions
        w, h = self.size
        self._x = np.linspace(-1, 1, w // 4, dtype=np.float32)[None, :]
        self._y = np.linspace(-1, 1, h // 4, dtype=np.float32)[:, None]
        v = float(ep.option('look.vignette', 0.42))
        shade = np.clip(1 + 0.285 * v - v * (self._x**2 * 0.8 + self._y**2 * 0.75), 0, 1)
        self.vignette = cv2.merge([cv2.resize((shade * 255).astype(np.uint8), self.size, interpolation=cv2.INTER_LINEAR)] * 3) if v else None
        self.table = self._grade()
        self.ends: dict[str, float] = {}

    # ── pictures ──────────────────────────────────────────────────────────────────────

    def _grade(self) -> Optional[np.ndarray]:
        '''project.yaml look: contrast, warmth (-1 to 1) and lift, as one lookup table.'''
        contrast, warmth, lift = (float(self.ep.option(f'look.{k}', d)) for k, d in (('contrast', 1.0), ('warmth', 0.0), ('lift', 0.0)))
        if contrast == 1 and not warmth and not lift:
            return None
        x = np.arange(256) / 255
        base = np.clip((x - 0.5) * contrast + 0.5 + lift * (1 - x), 0, 1)
        rows = [np.clip(base * g, 0, 1) for g in (1 - 0.12 * warmth, 1.0, 1 + 0.10 * warmth)]
        return (np.stack(rows, axis=-1) * 255).astype(np.uint8).reshape(1, 256, 3)

    def view(self, v: View, s: float, length: float, seed: float) -> np.ndarray:
        path = self.ep.picture(v.shot)
        im = opaque(str(path))
        x, y, zoom, roll = place(v, s, length)
        amp = float(self.ep.option('look.shake', 4.0)) if v.shake is None else float(v.shake)
        jx, jy, jr = hand(s + seed, amp)
        m = matrix(im.shape, self.size, x, y, zoom, roll + jr, (jx * self.k, jy * self.k), v.loose)
        if not v.cutout:
            return look(im, m, self.size)
        c = v.cutout
        mask = self.ep.path.parent / c.mask if c.mask else None
        front, back = cutout.layers(path, c, mask, self.ep.cutouts)
        plate = look(opaque(str(back)), m, self.size)
        if c.bokeh:
            plate = self.blur(plate, c.bokeh)
        # the subject swings and grows about the foot of its box
        h, w = im.shape[:2]
        fx, fy = w * (c.box[0] + c.box[2]) / 200, h * min(c.box[3], 100) / 100
        grow = cv2.getRotationMatrix2D((fx, fy), c.sway * math.sin(s * 1.25), 1 + c.move[2] * s)
        grow[0, 2] += w * c.move[0] * (s - length / 2) / 100
        grow[1, 2] += h * c.move[1] * (s - length / 2) / 100 + 0.0013 * h * math.sin(s * 2.0)
        full = np.vstack([m, [0, 0, 1]]) @ np.vstack([grow, [0, 0, 1]])
        return mix(look(im, full[:2], self.size), look(read(str(front)), full[:2], self.size, cv2.BORDER_CONSTANT), plate)

    def blur(self, im: np.ndarray, r: float) -> np.ndarray:
        r *= self.k
        if r < 0.5:
            return im
        if r < 5:
            return cv2.GaussianBlur(im, (0, 0), r)
        small = cv2.resize(im, (self.size[0] // 4, self.size[1] // 4), interpolation=cv2.INTER_AREA)
        return cv2.resize(cv2.GaussianBlur(small, (0, 0), r / 4), self.size, interpolation=cv2.INTER_LINEAR)

    def double(self, im: np.ndarray, d: float) -> np.ndarray:
        d *= self.k
        if d < 0.8:
            return im
        a, b = (cv2.warpAffine(im, np.float32([[1, 0, k], [0, 1, k * 0.18]]), self.size, borderMode=cv2.BORDER_REPLICATE) for k in (d, -d))
        return cv2.addWeighted(a, 0.55, b, 0.45, 0)

    def eyes(self, im: np.ndarray, o: float) -> np.ndarray:
        '''Eyelids: 0 shut, 1 open.'''
        if o >= 1:
            return im
        if o <= 0.005:
            return np.zeros_like(im)
        top = -o * 1.75 * (1 - 0.42 * self._x**2) + 0.10
        bottom = o * 1.35 * (1 - 0.30 * self._x**2) + 0.10
        soft = 0.10 + 0.12 * o
        m = np.clip((self._y - top) / soft, 0, 1) * np.clip((bottom - self._y) / soft, 0, 1)
        m = cv2.resize((m * 255).astype(np.uint8), self.size, interpolation=cv2.INTER_LINEAR)
        return cv2.multiply(im, cv2.merge([m] * 3), scale=1 / 255)

    def whip(self, im: np.ndarray, u: float) -> np.ndarray:
        '''A fast sideways smear, strongest at u = 1.'''
        n = int(self.size[0] * 0.22 * u)
        if n < 3:
            return im
        small = cv2.resize(im, (self.size[0] // 4, self.size[1] // 4), interpolation=cv2.INTER_AREA)
        small = cv2.blur(small, (max(3, n // 4) | 1, 1))
        shift = np.float32([[1, 0, -self.size[0] / 4 * 0.5 * u * u], [0, 1, 0]])
        small = cv2.warpAffine(small, shift, (small.shape[1], small.shape[0]), borderMode=cv2.BORDER_REFLECT)
        return cv2.resize(small, self.size, interpolation=cv2.INTER_LINEAR)

    # ── text ──────────────────────────────────────────────────────────────────────────

    def font(self, which: str) -> str:
        path = self.ep.option(f'fonts.{which}') or self.ep.option('fonts.captions')
        if not path:
            raise SceneError(f'project.yaml fonts has no {which}')
        p = self.ep.file(path)
        if not p.is_file():
            raise SceneError(f'font {p} not found')
        return str(p)

    @lru_cache(maxsize=256)
    def words(self, text: str, label: str, label_color: str, color: str, which: str, size: float) -> np.ndarray:
        '''A line of text with a soft dark edge, as BGRA; wrapped to the frame.'''
        px = max(8, round(size * self.k))
        f = ImageFont.truetype(self.font(which), px)
        measure = ImageDraw.Draw(Image.new('RGBA', (8, 8))).textlength
        rows, room = [''], self.size[0] * 0.80
        for word in text.split():
            trial = (rows[-1] + ' ' + word).strip()
            lead = measure(label, font=f) if len(rows) == 1 else 0
            if rows[-1] and lead + measure(trial, font=f) > room:
                rows.append(word)
            else:
                rows[-1] = trial
        pad, step = px, int(px * 1.22)
        widths = [measure(r, font=f) + (measure(label, font=f) if i == 0 else 0) for i, r in enumerate(rows)]
        w, h = int(max(widths)) + pad * 2, step * len(rows) + pad
        ink, dark = Image.new('RGBA', (w, h)), Image.new('L', (w, h))
        for canvas, a, b in ((dark, 255, 255), (ink, label_color, color)):
            d = ImageDraw.Draw(canvas)
            for i, row in enumerate(rows):
                x, y = (w - widths[i]) / 2, pad / 2 + i * step
                if i == 0 and label:
                    d.text((x, y), label, font=f, fill=a)
                    x += measure(label, font=f)
                d.text((x, y), row, font=f, fill=b)
        s = np.array(dark)
        n = max(1, int(px * 0.09)) | 1
        s = np.maximum(
            cv2.GaussianBlur(cv2.dilate(s, np.ones((n, n), np.uint8)), (0, 0), max(0.5, px * 0.041)),
            cv2.convertScaleAbs(cv2.GaussianBlur(s, (0, 0), max(0.5, px * 0.167)), alpha=1.5),
        )
        out = Image.merge('RGBA', [Image.new('L', (w, h))] * 3 + [Image.fromarray(s)])
        out.alpha_composite(ink)
        return cv2.cvtColor(np.array(out), cv2.COLOR_RGBA2BGRA)

    def lay(self, im: np.ndarray, art: np.ndarray, y: float, a: float = 1.0) -> None:
        '''Puts centred art on a frame with its top at y (1080p pixels).'''
        h, w = art.shape[:2]
        x, top = (self.size[0] - w) // 2, int(round(y))
        x0, y0, x1, y1 = max(0, x), max(0, top), min(self.size[0], x + w), min(self.size[1], top + h)
        if x1 <= x0 or y1 <= y0 or a <= 0:
            return
        art = art[y0 - top : y1 - top, x0 - x : x1 - x]
        alpha = art[..., 3] if a >= 1 else cv2.convertScaleAbs(art[..., 3], alpha=a)
        im[y0:y1, x0:x1] = mix(art[..., :3].copy(), alpha, im[y0:y1, x0:x1])

    def caption(self, im: np.ndarray, s: Spoken, t: float) -> None:
        a, text = min(1.0, (t - s.start) / 0.15, (s.caption_end - t) / 0.15), next((x for b, e, x in s.captions if b <= t < e), '')
        if a <= 0 or not text:
            return
        p = self.ep.person(s.line.who)
        quiet = not p.name
        art = self.words(text, '' if quiet else f'{p.name}:  ', p.color, p.color if quiet else '#ffffff', 'captions', float(self.ep.option('look.caption_size', 54)))
        self.lay(im, art, self.size[1] * 0.935 - art.shape[0] + self.k * 16, a)

    # ── cards ─────────────────────────────────────────────────────────────────────────

    @lru_cache(maxsize=8)
    def asset(self, rel: str, width: int) -> np.ndarray:
        im = read(str(self.ep.file(rel)))
        if im.ndim == 2 or im.shape[2] == 3:
            im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGRA if im.ndim == 2 else cv2.COLOR_BGR2BGRA)
        k = width / im.shape[1]
        return cv2.resize(im, (width, round(im.shape[0] * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)

    def title(self, s: float, length: float) -> np.ndarray:
        '''cards.title: a banner that drops in over a blurred view.'''
        spec = self.ep.option('cards.title', {}) or {}
        if spec.get('behind'):
            v = make_view(spec['behind'], self.ep.views, 'cards.title')
            im = dim(self.blur(self.view(v, s, length, 0), 2.2), 0.62)
        else:
            im = np.zeros((self.size[1], self.size[0], 3), np.uint8)
        text_y = 0.46
        if spec.get('banner'):
            art = self.asset(str(spec['banner']), self.size[0])
            h = art.shape[0]
            rest = self.size[1] * float(spec.get('top', 21.5)) / 100
            y = -h + (h + rest) * min(1.0, (s / 0.22) ** 2)
            if s > 0.22:
                y += 26 * self.k * math.exp(-(s - 0.22) * 8) * math.sin((s - 0.22) * 34)
            edge = np.zeros((self.size[1], 1), np.uint8)
            cv2.rectangle(edge, (0, max(0, int(y) - 6)), (0, min(self.size[1] - 1, int(y + h + 14 * self.k))), 170, -1)
            soft = cv2.GaussianBlur(edge, (1, int(61 * self.k) | 1), 18 * self.k)
            im = cv2.multiply(im, cv2.merge([255 - cv2.resize(soft, self.size)] * 3), scale=1 / 255)
            self.lay(im, art, y)
            text_y = (rest + h) / self.size[1] + 0.07
        a = ease((s - 1.5) / 0.5)
        if a > 0:
            words = str(spec.get('text', 'Episode {number}: {title}')).format(number=self.ep.number, title=self.ep.title)
            self.lay(im, self.words(words, '', '#ffffff', '#ffffff', 'titles', float(spec.get('size', 62))), self.size[1] * text_y, a)
        return dim(im, keyed([['end-0.7', 1], ['end-0.1', 0]], s, length))

    @lru_cache(maxsize=1)
    def _sign(self) -> Sign:
        spec = self.ep.option('cards.sign', {}) or {}
        size = tuple(int(v * MARGIN) // 2 * 2 for v in self.size)
        if spec.get('behind'):
            v = make_view(spec['behind'], self.ep.views, 'cards.sign')
            im = opaque(str(self.ep.picture(v.shot)))
            wall = look(im, matrix(im.shape, size, *v.focus, v.zoom, v.roll, (0, 0), v.loose), size)
        else:
            wall = np.full((size[1], size[0], 3), 70, np.uint8)
        return Sign(wall, spec, self.font('sign'), {'name': self.ep.option('name', ''), 'subtitle': self.ep.option('subtitle', ''), 'title': self.ep.title, 'number': self.ep.number}, self.k)

    def sign(self, s: float, length: float) -> np.ndarray:
        '''cards.sign: the project's name, switched on.'''
        return dim(self._sign().frame(s, length, self.size), keyed([[0, 0], [0.35, 1], ['end-0.5', 1], ['end-0.05', 0]], s, length))

    def text(self, cut: Cut, s: float) -> np.ndarray:
        '''Lines of text, with the project logo above them. Defaults to the credit.'''
        im = np.zeros((self.size[1], self.size[0], 3), np.uint8)
        a = min(ease(s / 0.5), ease((cut.length - s) / 0.6))
        spec = self.ep.option('cards.credit', {}) or {}
        rows = cut.part.text or [str(x) for x in spec.get('text', [])]
        if not rows:
            raise SceneError(f'part {cut.part.name!r} has no text, and cards.credit has none')
        size = float(spec.get('size', 34))
        arts = [self.words(r.format(number=self.ep.number, title=self.ep.title), '', '#ffffff', '#ffffff', 'credits', size) for r in rows]
        logo = None if not spec.get('logo') else self.asset(str(spec['logo']), int(220 * self.k))
        step = size * 1.42 * self.k
        height = step * len(arts) + (logo.shape[0] + 70 * self.k if logo is not None else 0)
        y = (self.size[1] - height) / 2
        if logo is not None:
            self.lay(im, logo, y, a)
            y += logo.shape[0] + 70 * self.k
        for art in arts:
            self.lay(im, art, y - size * self.k * 0.5, a * 0.9)
            y += step
        return im

    # ── the frame ─────────────────────────────────────────────────────────────────────

    def frame(self, cut: Cut, t: float, spoken: list[Spoken]) -> np.ndarray:
        s, length, part = t - cut.start, cut.length, cut.part
        if part.card == 'sign':
            im = self.sign(s, length)
        elif part.card == 'title':
            im = self.title(s, length)
        elif part.card == 'text':
            im = self.text(cut, s)
        elif part.card == 'black':
            im = np.zeros((self.size[1], self.size[0], 3), np.uint8)
        else:
            im = self.view(cut.view, s, length, part.index * 7.3 + cut.n * 3.1)
            if self.table is not None:
                im = cv2.LUT(im, self.table)
        if part.effect and part.effect not in EFFECTS:
            raise SceneError(f'part {part.name!r}: no effect called {part.effect!r}; there is {", ".join(EFFECTS)}')
        keys = {**EFFECTS.get(part.effect, {}), **part.keys}
        if 'light' in keys:
            k = keyed(keys['light'], s, length)
            wobble = math.sin(t * 31) * math.sin(t * 7.3) * math.sin(t * 2.1)
            im = dim(im, 1 - 0.45 * k * max(0.0, wobble - 0.35) / 0.65)
        if 'blur' in keys:
            im = self.blur(im, keyed(keys['blur'], s, length))
        if 'double' in keys:
            im = self.double(im, keyed(keys['double'], s, length))
        if 'eyes' in keys:
            im = self.eyes(im, keyed(keys['eyes'], s, length))
        if not part.card and self.vignette is not None:
            im = cv2.multiply(im, self.vignette, scale=1 / 255)
        if part.into == 'whip' and cut.n == 0 and s < 0.2:
            im = self.whip(im, 1 - s / 0.2)
        last = t > cut.end - 0.2 and abs(cut.end - self._part_end(cut)) < 1e-6
        if part.out == 'whip' and last:
            im = self.whip(im, 1 - (cut.end - t) / 0.2)
        if part.into == 'fade' and cut.n == 0:
            im = dim(im, ease(s / 0.6))
        if part.out == 'fade' and abs(cut.end - self._part_end(cut)) < 1e-6:
            im = dim(im, ease((cut.end - t) / 0.6))
        if 'dim' in keys:
            im = dim(im, keyed(keys['dim'], s, length))
        if self.captions:
            for line in spoken:
                if line.start <= t < line.caption_end:
                    self.caption(im, line, t)
        return im



    def _part_end(self, cut: Cut) -> float:
        return self.ends.get(cut.part.name, cut.end)



