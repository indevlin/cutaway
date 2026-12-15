'''Words in lit glass tube, fixed to a picture of a wall.'''

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .model import SceneError

#: How a tube comes on: [seconds after it is switched on, brightness].
STRIKE = [(0.0, 0.0), (0.02, 0.8), (0.07, 0.8), (0.08, 0.05), (0.2, 0.05), (0.21, 0.5), (0.26, 0.1), (0.42, 0.1), (0.43, 1.15), (0.6, 1.0)]
#: The same for a tube that is giving up, repeated every FAULT seconds.
FAULT = 2.7
SAG = [(0.0, 1.0), (1.1, 1.0), (1.12, 0.12), (1.2, 0.12), (1.21, 0.9), (1.3, 0.9), (1.31, 0.08), (1.75, 0.08), (1.77, 0.6), (1.83, 0.2), (1.95, 1.0), (2.7, 1.0)]
#: A tube going out for good.
DEATH = [(0.0, 1.0), (0.02, 0.15), (0.09, 0.15), (0.1, 0.95), (0.2, 0.9), (0.21, 0.08), (0.36, 0.08), (0.37, 0.65), (0.43, 0.2), (0.5, 0.45), (0.56, 0.05), (0.7, 0.0)]
MARGIN = 1.08  # the wall is drawn this much larger than the frame, for the camera to move in


@dataclass
class Tube:
    '''Some words that light together.'''

    glow: np.ndarray  # what they add to the dark wall, at full brightness
    on: float
    faulty: bool
    dies: float = math.inf


def along(points, t: float) -> float:
    return float(np.interp(t, [p[0] for p in points], [p[1] for p in points]))


def brightness(tube: Tube, s: float) -> float:
    if s < tube.on:
        return 0.0
    k = along(STRIKE, s - tube.on)
    if tube.faulty and s > tube.on + 0.6:
        k *= along(SAG, (s - tube.on - 0.6) % FAULT)
    if s > tube.dies:
        k *= along(DEATH, s - tube.dies)
    return k * (1 + 0.025 * math.sin(s * 47))


def bgr(colour: str) -> np.ndarray:
    try:
        return np.array([int(colour[i : i + 2], 16) for i in (5, 3, 1)], np.float32) / 255
    except ValueError:
        raise SceneError(f'{colour!r} is not a colour like #ff5a3c, or a name in the palette') from None


def wide(x: np.ndarray, r: float, step: int) -> np.ndarray:
    h, w = x.shape[:2]
    small = cv2.resize(x, (w // step, h // step), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), r / step), (w, h), interpolation=cv2.INTER_LINEAR)


class Sign:
    def __init__(self, wall: np.ndarray, dark_level: float, lines: list[dict], font: str, k: float):
        '''``wall`` is a picture MARGIN times the frame; ``k`` is output pixels for each one at 1080p.'''
        self.tubes: list[Tube] = []
        h, w = wall.shape[:2]
        dark = wall.astype(np.float32) * dark_level
        for n, line in enumerate(lines):
            extra = set(line) - {'text', 'color', 'size', 'y', 'lit', 'faulty', 'fails', 'fails_at', 'space'}
            if extra:
                raise SceneError(f'neon line {n + 1}: unknown {", ".join(sorted(map(str, extra)))}')
            text = str(line.get('text', '')).strip()
            if not text:
                continue
            colour, on = line['color'], float(line.get('lit', 0.5 + 0.9 * n))
            bad, dying = (str(line.get(key) or '').upper().split() for key in ('faulty', 'fails'))
            size, space = float(line.get('size', 190)) * k * MARGIN, float(line.get('space', 0.06))
            size *= min(1.0, w * 0.9 / self.lay(text, font, size, space)[0][0][2])
            for word, name in self.lay(text, font, size, space):
                canvas = np.zeros((h, w), np.uint8)
                y = h * float(line.get('y', 42 + 22 * n)) / 100
                word_art, x, total = word
                x0, y0 = int(w / 2 - total / 2 + x), int(y - word_art.shape[0] / 2)
                a, b = max(0, x0), max(0, y0)
                piece = word_art[b - y0 : b - y0 + h - b, a - x0 : a - x0 + w - a]
                canvas[b : b + piece.shape[0], a : a + piece.shape[1]] = piece
                dark = self.glass(dark, canvas, k)
                name = name.upper()
                dies = max(on + 0.6, float(line.get('fails_at', 3))) if name in dying else math.inf
                self.tubes.append(Tube(self.light(wall, canvas, colour, k), on, name in bad, dies))
        self.dark = dark.clip(0, 255).astype(np.uint8)

    @staticmethod
    def lay(text: str, font: str, size: float, space: float):
        '''Each word's mask and place in its line; neighbours that light alike stay separate.'''
        f = ImageFont.truetype(font, max(8, round(size)))
        gap = size * space
        at, out = 0.0, []
        for word in text.split():
            pad = int(size * 0.2)
            length = sum(f.getlength(c) + gap for c in word) - gap
            im = Image.new('L', (int(length) + pad * 2, int(size * 1.6)))
            d, x = ImageDraw.Draw(im), float(pad)
            for c in word:
                d.text((x, size * 0.8), c, font=f, fill=255, anchor='lm')
                x += f.getlength(c) + gap
            out.append((np.array(im), at - pad, word))
            at += length + size * 0.42
        total = at - size * 0.42
        return [((art, x, total), word) for art, x, word in out]

    @staticmethod
    def glass(wall: np.ndarray, mask: np.ndarray, k: float) -> np.ndarray:
        '''The tube unlit: a shadow on the wall, and dull glass with a highlight.'''
        drop = np.float32([[1, 0, 5 * k], [0, 1, 12 * k]])
        shade = cv2.GaussianBlur(cv2.warpAffine(mask, drop, mask.shape[::-1]), (0, 0), max(0.5, 5 * k)).astype(np.float32) / 255
        a = mask.astype(np.float32)[..., None] / 255
        lit = cv2.subtract(mask, cv2.warpAffine(mask, np.float32([[1, 0, 0], [0, 1, 2.5 * k]]), mask.shape[::-1])).astype(np.float32)[..., None] / 255
        wall = wall * (1 - 0.6 * shade[..., None])
        return wall * (1 - 0.75 * a) + np.float32([44, 42, 40]) * a * 0.75 + lit * 46

    @staticmethod
    def light(wall: np.ndarray, mask: np.ndarray, colour: np.ndarray, k: float) -> np.ndarray:
        '''Everything the tube adds when lit: itself, its halo, and its colour on the wall.'''
        m = mask.astype(np.float32) / 255
        heart = cv2.GaussianBlur(cv2.erode(m, np.ones((3, 3), np.uint8), iterations=max(1, round(2.2 * k))), (0, 0), max(0.5, 1.6 * k))
        halo = cv2.GaussianBlur(m, (0, 0), max(0.5, 7 * k)) * 0.55 + wide(m, 26 * k, 4) * 0.5
        spill = wide(m, 95 * k, 8) * 3.4 + wide(m, 260 * k, 16) * 4.6
        out = (colour * 235)[None, None] * m[..., None] + 105 * heart[..., None] * (0.5 + 0.5 * colour)
        out += (colour * 255)[None, None] * halo[..., None]
        out += wall.astype(np.float32) * (colour * 1.25 + 0.06)[None, None] * spill[..., None]
        return out.clip(0, 255).astype(np.uint8)

    def frame(self, s: float, length: float, size: tuple[int, int]) -> np.ndarray:
        im = self.dark
        for tube in self.tubes:
            k = brightness(tube, s)
            if k > 0.004:
                im = cv2.scaleAdd(tube.glow, k, im) if k == 1 else cv2.addWeighted(tube.glow, k, im, 1, 0)
        return push(im, s, length, size)


def push(im: np.ndarray, s: float, length: float, size: tuple[int, int]) -> np.ndarray:
    '''A slow move in on a picture MARGIN larger than the frame.'''
    h, w = im.shape[:2]
    z = size[0] / w * (1 + (MARGIN - 1) * 0.9 * s / max(length, 0.1))
    m = np.float32([[z, 0, size[0] / 2 - z * w / 2], [0, z, size[1] / 2 - z * h / 2]])
    return cv2.warpAffine(im, m, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
