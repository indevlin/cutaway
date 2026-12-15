'''The command line. See docs/usage.md.'''

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import NAME, SLUG, __version__, picker, voices
from .camera import MOVES
from .director import Timeline, clock, plain, timeline
from .model import Episode, EpisodeError, find_series, load
from .picture import EFFECTS
from .render import prepare, render, still, storyboard
from .sound import ROOMS, SOUNDS, find
from .voices import Voice, VoiceError

TTY = sys.stdout.isatty()


def c(code: str, s: str) -> str:
    return f'\033[{code}m{s}\033[0m' if TTY else s


def ok(s: str) -> None:
    print(c('32', '✓ ') + s)


def warn(s: str) -> None:
    print(c('33', '! ') + s, file=sys.stderr)


def fail(s: str) -> None:
    print(c('31', '✗ ') + s, file=sys.stderr)


def show(path: Path) -> None:
    if shutil.which('xdg-open') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        subprocess.Popen(['xdg-open', str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def opened(a) -> Episode:
    where = Path(a.episode)
    if not where.exists():
        series = find_series(Path.cwd())
        if series and (series.parent / a.episode).exists():
            where = series.parent / a.episode
    return load(where, a.shots)


def planned(ep: Episode, a) -> Timeline:
    scratch = getattr(a, 'scratch', False)
    if scratch:
        voices.make_scratch(ep)
    return timeline(ep, voices.lookup(ep, scratch))


# ── episodes ───────────────────────────────────────────────────────────────────────────

SERIES = '''\
name: {name}
shots: ~/screenshots        # an episode can name its own folder
captions: burn              # burn | file | none; file writes only the .srt

fonts:
  captions: fonts/captions.ttf
  titles: fonts/titles.ttf
  credits: fonts/credits.ttf

cast:
  host: {{name: Host, color: '#8fe08a'}}

title:
  text: 'Episode {{number}}: {{title}}'

credit:
  text: []
'''

EPISODE = '''\
title: {title}
number: {number}
# shots: ~/screenshots/{id}

views: {{}}
  # {slug} frame {id} opens a page for making these

scenes:
  - name: opening
    card: black
    for: 2
'''


def cmd_new(a) -> int:
    folder = Path(a.folder).expanduser().resolve()
    if (folder / 'episode.yaml').exists():
        fail(f'{folder} already has an episode')
        return 1
    series = find_series(folder.parent if not folder.exists() else folder)
    if series is None:
        series = folder.parent / 'series.yaml'
        series.parent.mkdir(parents=True, exist_ok=True)
        series.write_text(SERIES.format(name=folder.parent.name), encoding='utf-8')
        ok(f'wrote {series}; put three fonts in {series.parent / "fonts"}')
    number = a.number or 1 + max([int(load(p).number) for p in series.parent.glob('*/episode.yaml')], default=0)
    folder.mkdir(parents=True, exist_ok=True)
    text = EPISODE.format(title=a.title, number=number, id=folder.name, slug=SLUG)
    (folder / 'episode.yaml').write_text(text, encoding='utf-8')
    ok(f'wrote {folder / "episode.yaml"}')
    return 0


def cmd_frame(a) -> int:
    where = Path(a.where).expanduser()
    if where.is_dir() and not (where / 'episode.yaml').is_file():
        shots, size, out = where.resolve(), (1920, 1080), Path.cwd() / f'framing-{where.resolve().name}.html'
    else:
        ep = load(where, a.shots)
        shots, size, out = ep.shots, ep.size, ep.build / 'framing.html'
    path = picker.write(shots, Path(a.out) if a.out else out, size)
    ok(f'open {path}')
    if not a.no_open:
        show(path)
    return 0


def cmd_plan(a) -> int:
    ep = opened(a)
    tl = planned(ep, a)
    print(c('1', f'{ep.number}. {ep.title}') + f'   {clock(tl.end)}, {len(tl.cuts)} cuts')
    for cut in tl.cuts:
        what = cut.view.name if cut.scene.talk else cut.scene.card or cut.view.shot
        move = '' if cut.view is None else cut.view.move if isinstance(cut.view.move, str) else 'path'
        print(f'{clock(cut.start)}  {cut.length:5.2f}s  {cut.scene.name:14} {what:24} {move}')
        for s in tl.spoken:
            if cut.start <= s.start < cut.end:
                who = ep.person(s.line.who).name or '*'
                print(c('2', f'    {clock(s.start)}  {who}: {plain(s.line.text)}' + ('' if s.voice else '   (no voice)')))
    return 0


def cmd_check(a) -> int:
    ep = opened(a)
    tl = planned(ep, a)
    problems = []
    for check in (lambda: prepare(ep, tl), *(lambda n=h.sound.name: find(ep, n) if n not in SOUNDS else None for h in tl.heard)):
        try:
            check()
        except EpisodeError as exc:
            problems.append(str(exc))
    for at in [cut.start + cut.length / 2 for cut in tl.cuts]:
        try:
            still(ep, tl, at, scale=0.125)
        except EpisodeError as exc:
            problems.append(str(exc))
    todo, silent = voices.missing(ep)
    if todo:
        problems.append(f'{len(todo)} line(s) to generate: {SLUG} speak {a.episode}')
    if silent:
        lacking = sorted({f'{ep.person(s.who).name or "the announcer"} ({s.mood or voices.HOME_MOOD})' for s in silent})
        problems.append(f'no voice yet for {", ".join(lacking)}; their lines are captions only')
    for p in dict.fromkeys(problems):
        warn(p)
    if not problems:
        ok('nothing wrong')
    return 1 if problems else 0


def cmd_board(a) -> int:
    ep = opened(a)
    path = storyboard(ep, planned(ep, a), Path(a.out) if a.out else ep.build / 'storyboard.jpg', a.columns)
    ok(f'wrote {path}')
    if not a.no_open:
        show(path)
    return 0


def cmd_still(a) -> int:
    import cv2

    ep = opened(a)
    im = still(ep, planned(ep, a), a.seconds, False if a.clean else None)
    out = Path(a.out or f'{ep.id}-{a.seconds:g}.png')
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), im):
        fail(f'cannot write {out}')
        return 1
    ok(f'wrote {out}')
    return 0


def cmd_render(a) -> int:
    ep = opened(a)
    if a.captions:
        ep.captions = a.captions
    tl = planned(ep, a)
    silent = [s for s in tl.spoken if not s.voice]
    if silent and len(silent) < len(tl.spoken):
        warn(f'{len(silent)} of {len(tl.spoken)} lines have no voice')
    out = Path(a.out) if a.out else ep.dist / f'{ep.id}{"-draft" if a.draft else ""}.mp4'
    path = render(ep, tl, out, a.draft, workers=a.jobs)
    ok(f'{path}  {clock(tl.end)}, {path.stat().st_size / 1e6:.1f} MB')
    if a.open:
        show(path)
    return 0


def cmd_list(_a) -> int:
    print('moves    ' + ', '.join(MOVES) + ', or a list of steps')
    print('effects  ' + ', '.join(EFFECTS))
    print('rooms    ' + ', '.join(ROOMS) + ', none')
    print('sounds   ' + ', '.join(sorted(SOUNDS)) + ', or a file name')
    return 0


# ── voices ─────────────────────────────────────────────────────────────────────────────


def voice_folder(who: str) -> Path:
    series = find_series(Path.cwd())
    if series is None:
        raise EpisodeError('run this inside a series folder')
    return series.parent / 'voices' / who


def cmd_voice(a) -> int:
    if a.action == 'list':
        root = voice_folder('x').parent
        for folder in sorted(p for p in root.glob('*') if p.is_dir()):
            v = Voice(folder)
            ready = [m for m in v.moods if v.ready(m)]
            print(f'{v.id:16} ' + (', '.join(ready) or 'described, no clips yet'))
        return 0
    if not a.who:
        fail(f'voice {a.action} needs a character')
        return 2
    v = Voice(voice_folder(a.who))
    if a.action == 'audition':
        planned_text = (v.moods.get(a.mood) or {}).get('text', '')
        text = a.text or planned_text
        if not text:
            fail(f'{v.path} has no text for {a.mood}; add it, or pass --text')
            return 1
        style = a.style if a.style is not None else (v.moods.get(a.mood) or {}).get('style', '') if a.act else ''
        done = voices.audition(v, a.mood, text, a.count, a.seed, style or '')
        for d in done:
            print(f'  {d["out"]}   {d["seconds"]:.1f} s' + (f'   match {d["match"]:.2f}' if 'match' in d else ''))
        ok(f'listen, then: {SLUG} voice keep {a.who} {a.mood} NUMBER')
        return 0
    if not a.pick:
        fail('voice keep needs an audition number or a file')
        return 2
    ok(f'{a.who} {a.mood}: {voices.keep(v, a.mood, a.pick, a.text or "")}')
    return 0


def cmd_speak(a) -> int:
    ep = opened(a)
    if a.prune:
        ok(f'deleted {len(voices.prune(ep))} unused line(s)')
        return 0
    todo, silent = voices.missing(ep)
    if a.dry_run:
        for line, _ in todo:
            print(f'{line.who} ({line.mood or voices.HOME_MOOD}): {voices.spoken_text(ep, line)}')
        return 0
    if silent:
        warn(f'{len(silent)} line(s) have no voice to use: {", ".join(sorted({s.who + " " + (s.mood or voices.HOME_MOOD) for s in silent}))}')
    done = voices.speak(ep, a.tries, a.match)
    for d in done:
        if d['match'] < a.match:
            warn(f'{d["match"]:.2f}  {d["who"]}: {d["text"]}  (listen to {Path(d["out"]).name}; give the line take: 1 for another try)')
    ok(f'{len(done)} line(s) generated' if done else 'every line has its recording')
    return 0


def cmd_doctor(_a) -> int:
    good = True
    for tool in ('ffmpeg', 'espeak-ng', 'nvidia-smi'):
        found = shutil.which(tool)
        (ok if found else warn)(f'{tool:11} {found or "not found" + (" (needed)" if tool == "ffmpeg" else "")}')
        good &= bool(found) or tool != 'ffmpeg'
    py = voices.voice_python()
    if not py.is_file():
        warn(f'voices      no environment at {py}; docs/voices.md sets it up')
        return 0 if good else 1
    probe = 'import torch, qwen_tts, sys; g = torch.cuda.is_available(); print(torch.__version__, (torch.cuda.get_device_name(0) + " %.1f GB" % (torch.cuda.get_device_properties(0).total_memory / 1e9)) if g else "no CUDA device")'
    p = subprocess.run([str(py), '-c', probe], capture_output=True, text=True)
    if p.returncode:
        fail('voices      ' + (p.stderr.strip().splitlines() or ['the environment does not start'])[-1])
        return 1
    said = p.stdout.strip().splitlines()[-1]
    (warn if 'no CUDA' in said else ok)('voices      torch ' + said)
    return 0 if good else 1


# ── parser ─────────────────────────────────────────────────────────────────────────────


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog=SLUG, description=f'{NAME} {__version__}: films made from still pictures')
    ap.add_argument('--version', action='version', version=f'{NAME} {__version__}')
    sub = ap.add_subparsers(dest='command', metavar='COMMAND')

    def add(name: str, fn, text: str, episode: bool = True):
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(fn=fn)
        if episode:
            p.add_argument('episode', help='an episode folder')
            p.add_argument('--shots', type=Path, help='read pictures from this folder instead')
            p.add_argument('--scratch', action='store_true', help='placeholder speech for lines with no voice')
        return p

    p = add('new', cmd_new, 'start an episode', False)
    p.add_argument('folder')
    p.add_argument('title')
    p.add_argument('--number', type=int)
    p = add('frame', cmd_frame, 'open a page for framing shots by eye', False)
    p.add_argument('where', help='an episode folder, or a folder of pictures')
    p.add_argument('--shots', type=Path)
    p.add_argument('--out')
    p.add_argument('--no-open', action='store_true')
    add('plan', cmd_plan, 'print the timeline: every cut, line and time')
    add('check', cmd_check, 'look for missing pictures, sounds and voices')
    p = add('board', cmd_board, 'draw every cut on one sheet')
    p.add_argument('--out')
    p.add_argument('--columns', type=int, default=4)
    p.add_argument('--no-open', action='store_true')
    p = add('still', cmd_still, 'draw one frame')
    p.add_argument('seconds', type=float)
    p.add_argument('out', nargs='?')
    p.add_argument('--clean', action='store_true', help='without its caption')
    p = add('render', cmd_render, 'make the film')
    p.add_argument('--draft', action='store_true', help='half size, quickly')
    p.add_argument('--out')
    p.add_argument('--captions', choices=['burn', 'file', 'none'])
    p.add_argument('--jobs', type=int, default=0, help='cuts drawn at once (default: one per core)')
    p.add_argument('--open', action='store_true')
    add('list', cmd_list, 'the moves, effects, rooms and sounds there are', False)

    p = add('voice', cmd_voice, 'make and keep character voices', False)
    p.add_argument('action', choices=['list', 'audition', 'keep'])
    p.add_argument('who', nargs='?')
    p.add_argument('mood', nargs='?', default=voices.HOME_MOOD)
    p.add_argument('pick', nargs='?', help='keep: an audition number, or a recording')
    p.add_argument('--text', help='the words of the clip')
    p.add_argument('--count', type=int, default=4)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--act', action='store_true', help="design the mood again with the voice's style note for it")
    p.add_argument('--style', help='the same, with this direction')
    p = add('speak', cmd_speak, "generate the episode's missing lines")
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--tries', type=int, default=4, help='most attempts at a line that strays from its voice')
    p.add_argument('--match', type=float, default=voices.MATCH, help='how alike is close enough, 0 to 1')
    p.add_argument('--prune', action='store_true', help='delete lines the episode no longer uses')
    add('doctor', cmd_doctor, 'check ffmpeg, the GPU and the voice environment', False)
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = parser()
    a = ap.parse_args(argv)
    if not a.command:
        ap.print_help()
        return 2
    try:
        return a.fn(a)
    except BrokenPipeError:
        sys.stderr.close()
        return 0
    except (EpisodeError, VoiceError, OSError, subprocess.CalledProcessError) as exc:
        fail(str(exc))
        return 1
    except KeyboardInterrupt:
        return 130
