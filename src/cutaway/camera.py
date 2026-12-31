'''Where the camera is at a moment of a view.'''

from __future__ import annotations

import math
from typing import Any

import cv2
import numpy as np

from .model import SceneError, View

MOVES = ('hold', 'drift', 'push', 'pull', 'pan-left', 'pan-right', 'tilt-up', 'tilt-down', 'snap')


def ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def settle(u: float) -> float:
    '''Moves at a steady speed and slows only at the ends.'''
    e = 0.12
    u = min(1.0, max(0.0, u))
    if u < e:
        d = u * u / (2 * e)
    elif u > 1 - e:
        d = 1 - e - (1 - u) ** 2 / (2 * e)
    else:
        d = u - e / 2
    return d / (1 - e)


def when(value: Any, length: float) -> float:
    '''Seconds from a time as written: a number, 'end', or 'end-0.5' before a length that ends there.'''
    if isinstance(value, str):
        text = value.strip().replace(' ', '')
        if not text.startswith('end'):
            try:
                return float(text)
            except ValueError:
                raise SceneError(f'{value!r} is not a time (use seconds, or end-0.5)') from None
        try:
            return length + float(text[3:] or 0)
        except ValueError:
            raise SceneError(f'{value!r} is not a time (use seconds, or end-0.5)') from None
    return float(value)


def keyed(points: Any, t: float, length: float = 0.0) -> float:
    '''Eased value at ``t`` from [[time, value], ...]. A time may be 'end-0.5'.'''
    if not isinstance(points, list):
        return float(points)
    pts = [(when(w, length), float(value)) for w, value in points]
    if t <= pts[0][0]:
        return pts[0][1]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if t <= b:
            return va + (vb - va) * ease((t - a) / (b - a)) if b > a else vb
    return pts[-1][1]


def hand(t: float, amp: float) -> tuple[float, float, float]:
    '''A held camera's slow drift: x and y in output pixels at 1080p, roll in degrees.'''
    return (
        amp * (math.sin(t * 0.9) + 0.5 * math.sin(t * 1.7 + 1)),
        amp * 0.7 * (math.sin(t * 1.15 + 2) + 0.4 * math.sin(t * 2.3)),
        amp * 0.035 * math.sin(t * 0.7 + 0.5),
    )


def place(view: View, s: float, length: float) -> tuple[float, float, float, float]:
    '''Focus x and y (percent), zoom and roll, ``s`` seconds into a view ``length`` long.'''
    x, y = view.focus
    z, roll = float(view.zoom), float(view.roll)
    move, k = view.move or 'push', float(view.amount)
    u = settle(s / length) if length > 0 else 0.0
    if isinstance(move, list):
        # [[time, {focus, zoom, roll}], ...]; what a step leaves out stays as it was
        state = {'x': float(x), 'y': float(y), 'zoom': z, 'roll': roll}
        tracks: dict[str, list] = {key: [] for key in state}
        for when, step in move:
            if 'focus' in step:
                state['x'], state['y'] = map(float, step['focus'])
            state['zoom'], state['roll'] = float(step.get('zoom', state['zoom'])), float(step.get('roll', state['roll']))
            for key in state:
                tracks[key].append([when, state[key]])
        return tuple(keyed(tracks[key], s, length) for key in ('x', 'y', 'zoom', 'roll'))
    if move not in MOVES:
        raise SceneError(f'view {view.name!r}: no move called {move!r}; there is {", ".join(MOVES)}')
    travel = 1.9 * min(length, 8.0) * k / z  # percent of the picture
    if move == 'push':
        z *= 1 + 0.026 * min(length, 10.0) * k * u
    elif move == 'pull':
        z *= 1 + 0.026 * min(length, 10.0) * k * (1 - u)
    elif move == 'drift':
        x += travel * 0.4 * (u - 0.5)
        z *= 1 + 0.012 * length * k * u
    elif move == 'pan-left':
        x -= travel * (u - 0.5)
    elif move == 'pan-right':
        x += travel * (u - 0.5)
    elif move == 'tilt-up':
        y -= travel * 1.4 * (u - 0.5)
    elif move == 'tilt-down':
        y += travel * 1.4 * (u - 0.5)
    elif move == 'snap':
        z *= 1 + 0.22 * k * math.exp(-s * 9)
        x += 0.2 * s
        y -= 0.7 * s
    return x, y, z, roll


def fit(shape: tuple[int, ...], size: tuple[int, int]) -> float:
    '''The scale at which a picture just covers the frame: zoom 1.'''
    return max(size[0] / shape[1], size[1] / shape[0])


def matrix(shape, size, x: float, y: float, zoom: float, roll: float, jog=(0.0, 0.0), loose: bool = False) -> np.ndarray:
    '''The transform that puts focus (percent) in the middle of the frame.'''
    h, w = shape[:2]
    scale = fit(shape, size) * max(zoom, 1.0 if not loose else 0.05)
    cx, cy = w * x / 100 + jog[0] / scale, h * y / 100 + jog[1] / scale
    if not loose:
        a = abs(math.radians(roll))
        half_w = (size[0] * math.cos(a) + size[1] * math.sin(a)) / (2 * scale)
        half_h = (size[1] * math.cos(a) + size[0] * math.sin(a)) / (2 * scale)
        cx = min(max(cx, half_w), w - half_w) if half_w * 2 <= w else w / 2
        cy = min(max(cy, half_h), h - half_h) if half_h * 2 <= h else h / 2
    m = cv2.getRotationMatrix2D((cx, cy), roll, scale)
    m[0, 2] += size[0] / 2 - cx
    m[1, 2] += size[1] / 2 - cy
    return m


def look(im: np.ndarray, m: np.ndarray, size: tuple[int, int], border=cv2.BORDER_REPLICATE) -> np.ndarray:
    scale = math.hypot(m[0, 0], m[0, 1])
    how = cv2.INTER_CUBIC if scale > 1.05 else cv2.INTER_AREA if scale < 0.6 else cv2.INTER_LINEAR
    return cv2.warpAffine(im, m, size, flags=how if how != cv2.INTER_AREA else cv2.INTER_LINEAR, borderMode=border)
