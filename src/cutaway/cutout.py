'''Lifting a subject off its background, and filling in behind it.'''

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import cv2
import numpy as np

from .model import Cutout, EpisodeError


def key(shot: Path, c: Cutout, mask: Path | None) -> str:
    h = hashlib.sha1(shot.read_bytes())
    h.update(repr(tuple(c.box)).encode())
    if mask:
        h.update(mask.read_bytes())
    return h.hexdigest()[:14]


def subject(im: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    '''A mask of what stands out from the background inside the box.'''
    h, w = im.shape[:2]
    x0, y0, x1, y1 = (int(round(v)) for v in (box[0] * w / 100, box[1] * h / 100, box[2] * w / 100, box[3] * h / 100))
    if x1 - x0 < 20 or y1 - y0 < 20:
        raise EpisodeError(f'cutout box {list(box)} is too small')
    k = min(1.0, 960 / w)
    small = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    mask = np.full(small.shape[:2], cv2.GC_BGD, np.uint8)
    rect = tuple(int(v * k) for v in (x0, y0, x1 - x0, y1 - y0))
    cv2.grabCut(small, mask, rect, np.zeros((1, 65)), np.zeros((1, 65)), 8, cv2.GC_INIT_WITH_RECT)
    a = np.where((mask == 1) | (mask == 3), 255, 0).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(a)
    if count < 2:
        raise EpisodeError(f'nothing stands out inside cutout box {list(box)}; move the box, or give a mask picture')
    a = np.where(labels == 1 + np.argmax(stats[1:, 4]), 255, 0).astype(np.uint8)
    a = cv2.morphologyEx(a, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    a = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)
    return cv2.threshold(a, 127, 255, cv2.THRESH_BINARY)[1]


def layers(shot: Path, c: Cutout, mask: Path | None, cache: Path) -> tuple[Path, Path]:
    '''Paths of the subject's mask and the picture without it, made once.'''
    ident = key(shot, c, mask)
    front, back = cache / f'{ident}-mask.png', cache / f'{ident}-back.png'
    if front.is_file() and back.is_file():
        return front, back
    cache.mkdir(parents=True, exist_ok=True)
    im = cv2.imread(str(shot))
    if mask:
        a = cv2.imread(str(mask), cv2.IMREAD_UNCHANGED)
        if a is None:
            raise EpisodeError(f'{mask} is not a picture')
        a = a[..., 3] if a.ndim == 3 and a.shape[2] == 4 else a[..., 0] if a.ndim == 3 else a
        a = cv2.resize(a, (im.shape[1], im.shape[0])) if a.shape != im.shape[:2] else a
    else:
        a = subject(im, c.box)
        r = im.shape[1] / 1920
        a = cv2.GaussianBlur(cv2.erode(a, np.ones((3, 3), np.uint8)), (0, 0), 1.3 * r)
    r = im.shape[1] / 1920
    n = int(13 * r) | 1
    hole = cv2.dilate(np.where(a > 10, 255, 0).astype(np.uint8), np.ones((n, n), np.uint8))
    k = 480 / im.shape[1]
    small = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    gap = cv2.resize(hole, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
    fill = cv2.resize(cv2.inpaint(small, gap, 9, cv2.INPAINT_TELEA), (im.shape[1], im.shape[0]), interpolation=cv2.INTER_CUBIC)
    soft = cv2.merge([cv2.GaussianBlur(hole, (0, 0), 2 * r)] * 3)
    plate = cv2.add(cv2.multiply(im, 255 - soft, scale=1 / 255), cv2.multiply(fill, soft, scale=1 / 255))
    for path, data in ((front, a), (back, plate)):
        tmp = path.with_name(f'{os.getpid()}-{path.name}')
        cv2.imwrite(str(tmp), data)
        tmp.replace(path)
    return front, back
