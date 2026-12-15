'''Rendering: one encoded file per cut, reused until something in it changes.'''

from __future__ import annotations

import hashlib
import multiprocessing
import os
import subprocess
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Optional

import cv2

from . import cutout, sound
from .director import Cut, Timeline, describe, fingerprint, subtitles, timeline, transcript
from .model import Episode, EpisodeError, make_view
from .picture import Painter

CODE = ('camera.py', 'cutout.py', 'picture.py', 'render.py')

_painter: Optional[Painter] = None


def setup(ep: Episode, scale: float, ends: dict[str, float]) -> None:
    global _painter
    cv2.setNumThreads(1)
    _painter = Painter(ep, scale)
    _painter.ends = ends


def video(path: Path, size: tuple[int, int], fps: int, quality: int, preset: str) -> list[str]:
    tags = ['-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-video_track_timescale', str(fps * 512)]
    return ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{size[0]}x{size[1]}', '-r', str(fps), '-i', '-',
            '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', preset, '-crf', str(quality), '-pix_fmt', 'yuv420p', *tags, str(path)]


def encode(job: tuple[Cut, list, str, int, str]) -> str:
    cut, spoken, out, quality, preset = job
    p, fps = _painter, _painter.ep.fps
    tmp = Path(out).with_name(f'part-{os.getpid()}-{Path(out).name}')
    proc = subprocess.Popen(video(tmp, p.size, fps, quality, preset), stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for n in range(round(cut.start * fps), round(cut.end * fps)):
            proc.stdin.write(p.frame(cut, n / fps, spoken).tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    error = proc.stderr.read().decode(errors='replace')
    if proc.wait():
        tmp.unlink(missing_ok=True)
        raise EpisodeError(f'ffmpeg stopped on scene {cut.scene.name!r}: {error.strip()[-300:]}')
    tmp.replace(out)
    return out


def digest(path: Path, seen: dict[Path, str] = {}) -> str:  # noqa: B006
    if path not in seen:
        seen[path] = hashlib.sha1(path.read_bytes()).hexdigest() if path.is_file() else ''
    return seen[path]


def sources(ep: Episode, cut: Cut) -> list[str]:
    '''Digests of every file a cut is drawn from.'''
    files = []
    if cut.view:
        files.append(ep.picture(cut.view.shot))
        if cut.view.cutout and cut.view.cutout.mask:
            files.append(ep.path.parent / cut.view.cutout.mask)
    for key in ('title.banner', 'credit.logo', 'fonts.captions', 'fonts.titles', 'fonts.credits'):
        rel = ep.option(key)
        if rel and (key.startswith('fonts') or cut.scene.card):
            files.append(Path(rel) if Path(str(rel)).is_absolute() else ep.series_dir / str(rel))
    if cut.scene.card == 'title' and ep.option('title.behind'):
        files.append(ep.picture(make_view(ep.option('title.behind'), ep.views, 'series.yaml title').shot))
    return [digest(f) for f in files]


def cut_key(ep: Episode, cut: Cut, spoken: list, scale: float, quality: int, preset: str, last: bool) -> str:
    code = [digest(Path(__file__).resolve().parent / f) for f in CODE]
    words = [[asdict(s.line), round(s.start - cut.start, 4), round(s.caption_end - cut.start, 4), asdict(ep.person(s.line.who))] for s in spoken]
    looks = [ep.option(k) for k in ('look', 'title', 'credit', 'fonts')] + [ep.size, ep.fps, ep.captions, ep.title, ep.number]
    wobble = round(cut.start, 3) if 'light' in cut.scene.keys or cut.scene.effect == 'flicker' else 0
    return fingerprint([describe(cut), cut.n, cut.scene.index, words, sources(ep, cut), looks, code, scale, quality, preset, last, wobble])


def captions_in(tl: Timeline, cut: Cut) -> list:
    return [s for s in tl.spoken if s.start < cut.end and s.caption_end > cut.start]


def prepare(ep: Episode, tl: Timeline) -> None:
    '''Makes the cut-outs up front, so the workers share them.'''
    views = [c.view for c in tl.cuts if c.view]
    if any(c.scene.card == 'title' for c in tl.cuts) and ep.option('title.behind'):
        views.append(make_view(ep.option('title.behind'), ep.views, 'series.yaml title'))
    for v in views:
        path = ep.picture(v.shot)
        if v.cutout:
            mask = ep.path.parent / v.cutout.mask if v.cutout.mask else None
            if mask and not mask.is_file():
                raise EpisodeError(f'view {v.name!r}: {mask} not found')
            cutout.layers(path, v.cutout, mask, ep.series_dir / 'build' / 'cutouts')


def render(ep: Episode, tl: Timeline, out: Path, draft: bool = False, log: Callable[[str], None] = print, workers: int = 0) -> Path:
    scale, quality, preset = (0.5, 28, 'veryfast') if draft else (1.0, 18, 'medium')
    folder = ep.build / ('draft' if draft else 'cuts')
    folder.mkdir(parents=True, exist_ok=True)
    prepare(ep, tl)
    ends = {s.name: b for s, _, b in tl.scenes}
    files, jobs = [], []
    for cut in tl.cuts:
        spoken = captions_in(tl, cut) if ep.captions == 'burn' else []
        last = abs(cut.end - ends[cut.scene.name]) < 1e-6
        path = folder / f'{cut.scene.name}-{cut.n}-{cut_key(ep, cut, spoken, scale, quality, preset, last)}.mp4'
        files.append(path)
        if not path.is_file():
            jobs.append((cut, spoken, str(path), quality, preset))
    log(f'{len(tl.cuts)} cuts, {len(jobs)} to draw')
    if jobs:
        jobs.sort(key=lambda j: -j[0].length)
        count = min(workers or os.cpu_count() or 2, len(jobs))
        with ProcessPoolExecutor(count, multiprocessing.get_context('spawn'), setup, (ep, scale, ends)) as pool:
            for n, path in enumerate(pool.map(encode, jobs), 1):
                log(f'  {n}/{len(jobs)} {Path(path).name.rsplit("-", 1)[0]}')
    for stale in folder.glob('*.mp4'):
        if stale not in files:
            stale.unlink()
    wav = sound.write(ep, tl, ep.build / 'sound.wav')
    listing = folder / 'list.txt'
    listing.write_text(''.join("file '{}'\n".format(str(f).replace("'", "'\\''")) for f in files), encoding='utf-8')
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f'part-{out.name}')
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(listing), '-i', str(wav), '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
           '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(tmp)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise EpisodeError(f'ffmpeg could not join the cuts: {p.stderr.strip()[-300:]}')
    tmp.replace(out)
    if not draft:
        out.with_suffix('.srt').write_text(subtitles(ep, tl), encoding='utf-8')
        out.with_suffix('.transcript.md').write_text(transcript(ep, tl), encoding='utf-8')
    return out


def still(ep: Episode, tl: Timeline, when: float, captions: Optional[bool] = None, scale: float = 1.0):
    '''One frame, as an array.'''
    prepare(ep, tl)
    p = Painter(ep, scale, captions)
    p.ends = {s.name: b for s, _, b in tl.scenes}
    cut = next((c for c in tl.cuts if c.start <= when < c.end), tl.cuts[-1])
    return p.frame(cut, min(when, cut.end - 1 / ep.fps), captions_in(tl, cut))


def storyboard(ep: Episode, tl: Timeline, out: Path, columns: int = 4) -> Path:
    '''Every cut's middle frame on one sheet, with its time and view.'''
    import numpy as np

    prepare(ep, tl)
    p = Painter(ep, 480 / ep.size[0])
    p.ends = {s.name: b for s, _, b in tl.scenes}
    w, h = p.size
    tiles = []
    for c in tl.cuts:
        im = p.frame(c, c.start + c.length * 0.5, captions_in(tl, c))
        bar = np.full((34, w, 3), 24, np.uint8)
        label = f'{int(c.start // 60)}:{c.start % 60:04.1f}  {c.length:.1f}s  {c.scene.name}' + (f' / {c.view.name}' if c.scene.talk else '')
        cv2.putText(bar, label, (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (235, 235, 235), 1, cv2.LINE_AA)
        tiles.append(np.vstack([bar, im]))
    blank = np.full((h + 34, w, 3), 24, np.uint8)
    tiles += [blank] * (-len(tiles) % columns)
    sheet = np.vstack([np.hstack(tiles[i : i + columns]) for i in range(0, len(tiles), columns)])
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), sheet)
    return out


__all__ = ['render', 'still', 'storyboard', 'timeline']
