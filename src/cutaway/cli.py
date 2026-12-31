'''The command line. See docs/usage.md.'''

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from pathlib import Path

from indevlin.appkit import debuglog, programs
from indevlin.conduits.pressroom import commands as pressroom

from .identity import ENV_PREFIX

from . import NAME, SLUG, __version__, cardshop, casting, characters, checks, config, files, layout, picker, publish, styles, targets, voices
from .camera import MOVES
from .config import ConfigError
from .director import Timeline, clock, plain, timeline
from .model import Scene, SceneError, frozen_note, load, pictures, read_yaml, voice_folder
from .picture import EFFECTS
from .render import render, still, storyboard
from .sound import ROOMS, SOUNDS
from .styles import StyleError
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
    '''Opens a file in whatever the desktop uses for it.'''
    if sys.platform.startswith('linux'):
        if shutil.which('xdg-open') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            subprocess.Popen(['xdg-open', str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        webbrowser.open(Path(path).resolve().as_uri())


def spelled_out(name: str) -> bool:
    '''Whether a name is a path to use as it is: a full path, ~/here, ./here or ../here, with either slash.'''
    first = name.replace('\\', '/').split('/')[0]
    return Path(name).is_absolute() or name.startswith(('/', '\\', '~')) or first in ('.', '..')


def current() -> Path | None:
    '''The project this is in.'''
    here = Path.cwd()
    return next((p for p in (here, *here.parents) if (p / 'project.yaml').is_file()), None)


def project_folder(name: str = '') -> Path:
    '''The named project, or the one this is in.'''
    if name:
        folder = config.projects() / name
        if not (folder / 'project.yaml').is_file():
            raise SceneError(f'no project called {name} in {folder.parent}')
        return folder
    here = current()
    if here is None:
        raise SceneError('not in a project: go to one, or add --project NAME')
    return here


def located(name: str) -> Path:
    '''A scene's folder, from its name, PROJECT/SCENE or a path.'''
    if spelled_out(name):
        return Path(name).expanduser()
    if '/' in name:
        project, scene = name.split('/', 1)
        hits = [project_folder(project) / 'scenes' / scene]
    elif current():
        hits = [current() / 'scenes' / name]
    else:
        hits = sorted(p.parent for p in config.projects().glob(f'*/scenes/{name}/scene.yaml'))
        if len(hits) > 1:
            raise SceneError(f'{name} is in {" and ".join(p.parent.parent.name for p in hits)}: say PROJECT/{name}')
    if not hits or not (hits[0] / 'scene.yaml').is_file():
        raise SceneError(f'no scene called {name}' + (f' in {hits[0].parent}' if hits else f' in any project in {config.projects()}'))
    return hits[0]


def opened(a) -> Scene:
    return load(located(a.scene), getattr(a, 'target', '') or '')


def planned(ep: Scene, a) -> Timeline:
    scratch = getattr(a, 'scratch', False)
    if scratch:
        voices.make_scratch(ep)
    return timeline(ep, voices.lookup(ep, scratch))


# ── scenes ───────────────────────────────────────────────────────────────────────────

PROJECT = '''\
name: {name}
subtitle: ''
captions: burn              # burn | file | none; file writes only the .srt
targets: [youtube]          # {slug} targets lists them; the first is the main one

palette:                    # names for colours, to use in any card
  main: '#ffc45c'
  paper: '#f2f2ee'

cast:
  host: {{name: Host, color: '#8fe08a'}}

# {slug} card styles lists the looks, and {slug} card sheet draws them all.
cards:
  series:
    style: neon
    for: 5
    sounds: [{{name: neon, at: 0.4}}]
    color: main
  scene:
    style: plain
    for: 4
    color: paper
    accent: main

# These go round every scene.
opening: [series, scene]
closing: []
'''

SCENE = '''\
title: A scene
number: 1

# {slug} frame SCENE opens a page for making these from the pictures in shots/
views: {{}}

parts:
  - name: first
    card: black
    for: 2
'''.format(slug=SLUG)

VOICE = '''\
description: >-
  Who this is, in 15 to 40 words: sex, age in years, pitch, texture, pace, accent, and who
  they are to the person they're talking to.
# speaker: chatterbox    # acts more; then a mood's act: 0.25 to 2 says how much
moods:
  calm:
    text: Two or three sentences in character, for the first clip to say.
'''


def cmd_new(a) -> int:
    here = current()
    if a.scene.count('/') == 1 and not spelled_out(a.scene):
        project, name = a.scene.split('/')
        project = config.projects() / project
    elif '/' in a.scene:
        raise SceneError('a new scene is SCENE or PROJECT/SCENE, not a path')
    elif here:
        project, name = here, a.scene
    else:
        raise SceneError(f'not in a project: give PROJECT/{a.scene}, or go to the project first')
    folder = project / 'scenes' / name
    if (folder / 'scene.yaml').exists():
        fail(f'{folder} is already there')
        return 1
    if a.like and a.template:
        fail('give --like or --template, not both')
        return 2
    for given, above in ((a.like, project / 'scenes'), (a.template, layout.place(project, 'templates'))):
        if given and not (above / given / 'scene.yaml').is_file():
            raise SceneError(f'{above / given} has no scene.yaml')
    if not (project / 'project.yaml').exists():
        host, default = layout.place(project, 'voices') / 'host', cardshop.template(project, 'default')
        for part in (host, default, project / 'scenes'):
            part.mkdir(parents=True, exist_ok=True)
        (project / 'project.yaml').write_text(PROJECT.format(name=json.dumps(project.name), slug=SLUG), encoding='utf-8')
        (default / 'scene.yaml').write_text(SCENE, encoding='utf-8')
        (host / 'voice.yaml').write_text(VOICE, encoding='utf-8')
        ok(f'new project {project}')
    number = a.number or 1 + max([int(read_yaml(p).get('number', 0)) for p in project.glob('scenes/*/scene.yaml')], default=0)
    if a.like:
        source = project / 'scenes' / a.like
    else:
        source = cardshop.template(project, a.template or 'default')
        if not (source / 'scene.yaml').is_file() and not a.template:
            source = None
    for part in layout.HOME:
        if part != 'cards':
            layout.place(project, part).mkdir(parents=True, exist_ok=True)
    cardshop.start(folder, a.title, number, source, SCENE)
    ok(f'new scene {folder}' + (f' from {source.parent.name}/{source.name}' if source else '') + f'; its pictures go in {folder / "shots"}')
    return 0


def cmd_sort(a) -> int:
    project = project_folder(a.project)
    found = layout.unsorted(project)
    if not found:
        ok(f'{project.name} is sorted already')
        return 0
    if a.go:
        layout.sort(project)
    for old, new in found:
        print(f'  {old.name + "/":14} {"is now" if a.go else "to"} {new.relative_to(project)}/')
    ok(f'{project.name} is sorted; nothing in its files had to change') if a.go else print(f'Nothing has moved. To do it: {SLUG} sort {project.name} --go')
    return 0


def cmd_rename(a) -> int:
    if spelled_out(a.what):
        path = Path(a.what).expanduser().resolve()
        if not path.exists():
            raise SceneError(f'{path} not found')
        if why := files.fixed(path):
            raise SceneError(why)
    else:
        path = located(a.what)
    ok(f'{path.name} is now {files.rename(path, a.name)}')
    return 0


def cmd_template(a) -> int:
    project = project_folder(a.project)
    if a.action == 'list':
        for p in sorted(layout.place(project, 'templates').glob('*/scene.yaml')):
            extra = sorted(q.name for q in p.parent.iterdir() if q.name != 'scene.yaml')
            print(f'{p.parent.name:16} ' + (', '.join(extra) and 'with ' + ', '.join(extra)))
        return 0
    if not a.scene:
        fail('template save needs a scene')
        return 2
    out = cardshop.save_template(project, project / 'scenes' / a.scene if not spelled_out(a.scene) else located(a.scene), a.name)
    ok(f'wrote {out}' + (f'; {SLUG} new uses it' if a.name == 'default' else f'; use it with {SLUG} new SCENE TITLE --template {a.name}'))
    return 0


def cmd_card(a) -> int:
    import cv2

    if a.action == 'copy' and a.shared:
        ok(f'wrote {cardshop.copy_style(None, *pair(a, "STYLE NEW"))}')
        return 0
    project = project_folder(a.project)
    scene = located(a.scene) if a.scene else None
    if scene and scene.resolve().parent.parent != project.resolve():
        raise SceneError(f'{a.scene} is not in {project.name}')
    if a.action == 'list':
        settings = read_yaml(project / 'project.yaml')
        around = {str(x if isinstance(x, str) else x.get('card')): k for k in ('opening', 'closing') for x in settings.get(k) or []}
        old = cardshop.stale(project)
        for name, spec in (settings.get('cards') or {}).items():
            state = 'frozen, but changed since' if name in old else 'frozen' if frozen_note(project, name) else ''
            print(f'{name:12} {str((spec or {}).get("style", "no style")):12} {float((spec or {}).get("for", 4)):4.1f} s   {around.get(name, ""):8} {state}'.rstrip())
        for p in sorted(project.glob('scenes/*/scene.yaml')):
            own = read_yaml(p).get('cards') or {}
            if own:
                print(c('2', f'{p.parent.name} has its own: {", ".join(map(str, own))}'))
    elif a.action == 'styles':
        found = styles.available(project)
        if a.names:
            if a.names[0] not in found:
                raise SceneError(f'no card style called {a.names[0]!r}')
            print(c('2', str(found[a.names[0]])))
            print(found[a.names[0]].read_text(encoding='utf-8'), end='')
            return 0
        for name, path in sorted(found.items()):
            where = '' if path.parent == styles.BUILT_IN else f'  ({path.parent})'
            print(f'{name:12} {styles.read(name, project).get("about", "")}{where}')
    elif a.action == 'sheet':
        path = cardshop.sheet(project, config.cache() / project.name / 'cards' / 'styles.jpg')
        ok(f'wrote {path}')
        if not a.no_open:
            show(path)
    elif a.action == 'add':
        name, style = pair(a, 'NAME STYLE')
        cardshop.add(project, name, style)
        ok(f'added {name} to {project / "project.yaml"}; put it in opening, closing or a scene to use it')
    elif a.action == 'copy':
        ok(f'wrote {cardshop.copy_style(project, *pair(a, "STYLE NEW"))}')
    elif not a.names:
        fail(f'card {a.action} needs a card')
        return 2
    elif a.action == 'show':
        out = Path(a.out) if a.out else config.cache() / project.name / 'cards' / f'{a.names[0]}.png'
        out.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(out), cardshop.still(cardshop.card_scene(project, a.names[0], scene), a.at)):
            raise SceneError(f'cannot write {out}')
        ok(f'wrote {out}')
        if not a.out and not a.no_open:
            show(out)
    elif a.action == 'play':
        ep = cardshop.card_scene(project, a.names[0], scene)
        out = config.cache() / project.name / 'cards' / f'{a.names[0]}.mp4'
        ok(f'wrote {render(ep, timeline(ep), out, draft=True)}')
        if not a.no_open:
            show(out)
    elif a.action == 'freeze':
        cardshop.thaw(project, a.names[0])
        ok(f'every scene now uses {cardshop.freeze(project, a.names[0])}')
    elif a.action == 'thaw':
        ok(f'{a.names[0]} is drawn from project.yaml again' if cardshop.thaw(project, a.names[0]) else f'{a.names[0]} was not frozen')
    return 0


def cmd_character(a) -> int:
    project = project_folder(a.project)
    there = getattr(a, 'from')
    there = located(there if '/' in there or spelled_out(there) else f'{project.name}/{there}') if there else None
    if there and there.resolve().parent.parent != project.resolve():
        raise SceneError(f'{there.name} is not in {project.name}')
    if a.action == 'list':
        given = read_yaml(project / 'project.yaml').get('cast') or {}
        found = characters.everyone(project)
        for who in dict.fromkeys([*found, *map(str, given)]):
            own = given.get(who) or {}
            data = {**(found[who].data if who in found else {}), **own}
            notes = ['not on the cast list'] if data.get('listed') is False else []
            if who not in found:
                notes.append('only in project.yaml')
            print(f'{who:12} {data.get("name") or who.capitalize():24} {", ".join(notes)}'.rstrip())
            for name, look in (found[who].looks if who in found else {}).items():
                start = f'from scene {look["from"]}' if 'from' in look else 'when a scene asks for it'
                print(c('2', f'{"":12} {name}: {start}'))
            views = list(dict.fromkeys(v for look in ('', *found[who].looks) for v in characters.raw_views(found[who], look))) if who in found else []
            if views:
                print(c('2', f'{"":12} views: {", ".join(views)}'))
        return 0
    if not a.who or (a.action == 'look' and not a.look):
        fail('character new needs WHO' if a.action == 'new' else 'character look needs WHO and a NAME for it')
        return 2
    name = files.good_name(a.who if a.action == 'new' else a.look, True)
    if a.action == 'new':
        who = characters.make(project, name, there)
        ok(f'{who.id} is in {who.folder}' + (f', with {len(who.data.get("views") or {})} views from {there.name}' if there else ''))
        return 0
    found = characters.everyone(project)
    if a.who not in found:
        raise SceneError(f'no character called {a.who} in {layout.place(project, "characters")}: {SLUG} character new {a.who}')
    folder = characters.add_look(found[a.who], name, a.start, there)
    ok(f'{a.who} has a look called {name}; its pictures go in {folder}')
    return 0


def pair(a, what: str) -> tuple[str, str]:
    if len(a.names) != 2:
        raise SceneError(f'card {a.action} takes {what}')
    return a.names[0], a.names[1]


def cmd_frame(a) -> int:
    given = Path(a.where).expanduser()
    if spelled_out(a.where) and given.is_dir() and not (given / 'scene.yaml').is_file():
        files, title, size, out = pictures(given.resolve()), given.resolve().name, (1920, 1080), config.cache() / f'framing-{given.resolve().name}.html'
    else:
        ep = load(located(a.where), a.target)
        files, title, size, out = [p for folder in ep.shots for p in pictures(folder)], ep.id, ep.size, ep.build / 'framing.html'
        if not files:
            raise SceneError(f'no pictures in {ep.shots[0]}')
    path = picker.write(files, title, Path(a.out) if a.out else out, size)
    ok(f'open {path}')
    if not a.no_open:
        show(path)
    return 0


def cmd_plan(a) -> int:
    ep = opened(a)
    tl = planned(ep, a)
    print(c('1', f'{ep.number}. {ep.title}') + f'   {clock(tl.end)}, {len(tl.cuts)} cuts')
    for cut in tl.cuts:
        what = cut.view.name if cut.part.talk else cut.part.card or Path(cut.view.shot).name
        move = '' if cut.view is None else cut.view.move if isinstance(cut.view.move, str) else 'path'
        print(f'{clock(cut.start)}  {cut.length:5.2f}s  {cut.part.name:14} {what:24} {move}')
        for s in tl.spoken:
            if cut.start <= s.start < cut.end:
                who = ep.person(s.line.who).name or '*'
                print(c('2', f'    {clock(s.start)}  {who}: {plain(s.line.text)}' + ('' if s.voice else '   (no voice)')))
    return 0


def cmd_check(a) -> int:
    ep = opened(a)
    tl = planned(ep, a)
    problems = checks.problems(ep, tl, a.scene)
    for p in problems:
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
    out = Path(a.out) if a.out else ep.finished / f'{ep.id}-{a.seconds:g}.png'
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), im):
        fail(f'cannot write {out}')
        return 1
    ok(f'wrote {out}')
    return 0


def cmd_render(a) -> int:
    where = located(a.scene)
    if a.all and (a.target or a.out):
        fail('--all makes every target; leave out --target and --out')
        return 2
    for name in list(load(where).targets) or [''] if a.all else [a.target or '']:
        a.target = name
        one_film(a)
    return 0


def one_film(a) -> None:
    ep = opened(a)
    if a.captions:
        ep.captions = a.captions
    tl = planned(ep, a)
    silent = [s for s in tl.spoken if not s.voice]
    if silent:
        todo = voices.missing(ep)[0]
        warn(f'{len(silent)} of {len(tl.spoken)} lines have no speech' + (f': {SLUG} speak {ep.id} makes {len(todo)} of them' if todo else ', and no voice to make it with'))
    if ep.target and ep.target.longest and tl.end > ep.target.longest:
        warn(f'{ep.target.name}: past {clock(ep.target.longest)}, {ep.target.why}')
    out = Path(a.out) if a.out else ep.build / 'draft.mp4' if a.draft else ep.finished / f'{ep.stem}.mp4'
    path = render(ep, tl, out, a.draft, workers=a.jobs)
    ok(f'{path}  {clock(tl.end)}, {ep.size[0]} x {ep.size[1]}, {path.stat().st_size / 1e6:.1f} MB')
    if a.open:
        show(path)


def cmd_targets(a) -> int:
    if a.scene:
        ep = load(located(a.scene))
        for n, t in enumerate(ep.targets.values()):
            print(f'{"*" if n == 0 else " "} {t.name:10} {t.size[0]} x {t.size[1]}  {t.aspect:6} {t.about}')
        if not ep.targets:
            print(f'none set; films are {ep.size[0]} x {ep.size[1]}. targets: [youtube, shorts] in project.yaml or scene.yaml sets them')
        return 0
    for t in targets.BUILT_IN.values():
        print(f'{t.name:10} {t.size[0]:4} x {t.size[1]:4}  {t.aspect:6} {t.about}' + (f'; past {clock(t.longest)}, {t.why}' if t.longest else ''))
    return 0


def cmd_link(a) -> int:
    ep = load(located(a.scene))
    if not a.url and not a.forget:
        for t, u in publish.links(ep).items():
            print(f'{t:10} {u}')
        return 0
    if a.forget and not a.target:
        fail('--forget needs --target')
        return 2
    t = publish.link(ep, '' if a.forget else a.url, a.target or '')
    ok(f'{ep.id} {t}: ' + ('forgotten' if a.forget else a.url))
    return 0


def export_files(what: str) -> Path:
    '''Writes the website files of a scene, or of every scene of a project. The folder.'''
    folder = Path(what).expanduser() if spelled_out(what or '') else None
    if not what or (folder and (folder / 'project.yaml').is_file()) or (not folder and config.get('root') and (config.projects() / what / 'project.yaml').is_file()):
        project = folder or (project_folder(what) if what else project_folder())
        for p in sorted(project.glob('scenes/*/scene.yaml')):
            ok(f'wrote {publish.export(load(p))}')
        ok(f'wrote {publish.index(project)}')
        return project
    scene = located(what)
    ok(f'wrote {publish.export(load(scene))}')
    return scene


def cmd_comic(a) -> int:
    '''Comic pages: made from a scene's views and lines, or from pictures; then drawn.'''
    from . import comic

    scene = located(a.scene)
    if not (scene / 'scene.yaml').is_file():
        raise SceneError(f'{scene} has no scene.yaml: start it with {SLUG} new')
    if a.action == 'list':
        for p in comic.pages(scene):
            page = comic.load(p)
            print(f'{p.name:16} {len(page.panels)} panels, {len(page.bubbles)} bubbles')
        return 0
    if a.action == 'new':
        made = [comic.from_pictures(scene, [Path(x) for x in a.pictures])] if a.pictures else comic.from_scene(load(scene))
        for p in made:
            ok(f'wrote {p}')
        print(c('2', f'move the bubbles in the window (open the page), or in the file; then {SLUG} comic draw {a.scene}'))
        return 0
    drawn = comic.render_all(scene)
    if not drawn:
        fail(f'{scene.name} has no comic pages: {SLUG} comic new {a.scene}')
        return 1
    for p in drawn:
        ok(f'drew {p}')
    ok(f'wrote {publish.export(load(scene))}')
    return 0


def cmd_export(a) -> int:
    '''A scene, or every scene of a project.'''
    export_files(a.what)
    return 0


def cmd_pressroom(a) -> int:
    '''Writes the website files, then has Pressroom make or update the pages in a site.'''
    given = a.program if os.sep in a.program or (os.altsep and os.altsep in a.program) else shutil.which(a.program) or ''
    program = programs.find(pressroom.PROGRAM, config.home(), given)
    if not program:
        fail(f'{a.program} not found: install Pressroom, or give --program with where it is')
        return 1
    folder = export_files(a.what)
    args = pressroom.from_cutaway(Path(a.site).expanduser(), folder, film=a.film, refresh=a.refresh, offline=a.offline)
    print(c('2', ' '.join([program, *args])), flush=True)
    return subprocess.run([program, *args], stdin=subprocess.DEVNULL).returncode


def cmd_help(a) -> int:
    from .helpdocs import book, command

    return command(book(), a.words, SLUG)


def cmd_tui(_a) -> int:
    try:
        from .tui import run
    except ImportError as exc:
        fail(f'the full-screen interface needs textual: pip install textual ({exc})')
        return 1
    return run()


def cmd_gui(a) -> int:
    try:
        from .gui import look

        look.start(sys.argv[:1])  # colours first: the window's modules read them as they load
        from .gui.main import run
    except ImportError as exc:
        fail(f'the window needs PySide6: pip install PySide6-Essentials ({exc})')
        return 1
    return run(a.scene or '')


def cmd_list(a) -> int:
    from .overlays import KINDS as OVERS

    print('targets  ' + ', '.join(targets.BUILT_IN) + ', or your own')
    print('moves    ' + ', '.join(MOVES) + ', or a list of steps')
    print('effects  ' + ', '.join(EFFECTS))
    print('over     ' + ', '.join(OVERS) + ', or a clip or picture file')
    print('rooms    ' + ', '.join(ROOMS) + ', none')
    print('sounds   ' + ', '.join(sorted(SOUNDS)) + ', or a file name')
    project = project_folder(a.project) if a.project or current() else None
    if project:
        scene = None
        if a.scene:
            scene = project / 'scenes' / a.scene
            if not (scene / 'scene.yaml').is_file():
                fail(f'no scene called {a.scene} in {project.name}')
        for kind, what in (('sounds', 'sounds'), ('clips', 'clips')):
            names = layout.listed(project, scene, kind)
            print(c('2', f'\n{what} in {project.name}' + (f'/{scene.name}' if scene else '') + f': {len(names)}'))
            for name in names:
                print(f'  {name}')
    return 0


# ── voices ─────────────────────────────────────────────────────────────────────────────


def cmd_voice(a) -> int:
    if a.action == 'stop':
        stopped = voices.stop_servers()
        ok(f'stopped {", ".join(stopped)}' if stopped else 'no voice server was running')
        return 0
    own = None if a.shared else project_folder(a.project) if a.project or current() else None
    shared = config.shared_voices() if own else config.root() / 'voices'
    if a.action == 'list':
        for root in filter(None, (own and layout.place(own, 'voices'), shared)):
            print(c('2', str(root)))
            for folder in sorted(p.parent for p in root.glob('*/voice.yaml')):
                v = Voice(folder)
                ready = [m for m in v.moods if v.ready(m)]
                made = str((v.moods.get(voices.HOME_MOOD) or {}).get('made') or '')
                print(f'  {v.id:16} ' + (', '.join(ready) or 'described, no clips yet') + c('2', f'   from {made}' if made and ready else ''))
                if ready and casting.credit(made):
                    print(f'  {"":16} credit: {casting.credit(made)}')
        return 0
    if a.action == 'sources':
        for name, what in casting.DESIGNERS.items():
            print(f'  {name:9} {what}' + ('' if casting.installed(name) else c('33', '   not set up')))
        for name, (_, what, credit) in casting.LIBRARIES.items():
            there = casting.installed(name)
            print(f'  {name:9} {what}' + (f': {len(casting.recordings(name))}' if there else c('33', '   not downloaded')) + (f'; credit {credit}' if credit else ''))
        print('  FILE      a recording, or a folder of them, from people who agreed to it')
        print(c('2', 'Speaking the lines (voice.yaml speaker):'))
        for name, what in voices.SPEAKERS.items():
            print(f'  {name:10} {what}' + ('' if voices.voice_python(name).is_file() else c('33', '   not set up')))
        return 0
    if a.action == 'people':
        name, one = casting.split(a.who or 'donated')
        for p in sorted(casting.people(name, one, a.pitch, a.accent, a.sex), key=lambda p: p.pitch):
            print(f'  {name}:{p.id:6} {p.about}' if name != 'file' else f'  {p.path}  {p.about}')
        return 0
    if a.action == 'compare':
        roots = dict.fromkeys(filter(None, (own and layout.place(own, 'voices'), shared)))
        found = {p.parent.name: Voice(p.parent) for root in reversed(roots) for p in sorted(root.glob('*/voice.yaml'))}
        for one, other, how in voices.compare(list(found.values())):
            print(f'  {how:.2f}  {one} and {other}' + (c('33', '   easily mixed up') if how >= voices.MATCH else ''))
        return 0
    if not a.who:
        fail(f'voice {a.action} needs a character')
        return 2
    if own is None and not a.shared:
        own = project_folder()
    v = Voice(shared / a.who if a.shared else voice_folder(own, a.who))
    if not v.path.is_file():
        fail(f'no description for {a.who}: write {v.path}')
        return 1
    if a.action == 'play':
        clips = [v.clip(a.mood)] if a.pick is None and v.clip(a.mood).is_file() else []
        clips = clips if a.pick == 'kept' else sorted(voices.auditions(v, a.mood).glob(f'{a.pick or "*"}.wav'), key=lambda p: int(p.stem)) or clips
        if not clips:
            fail(f'nothing to play for {a.who} {a.mood}')
            return 1
        for p in clips:
            print(f'  {p.stem:6} {p}')
            subprocess.run(['ffplay', '-v', 'error', '-nodisp', '-autoexit', str(p)], check=True)
        return 0
    if a.action == 'audition':
        planned_text = (v.moods.get(a.mood) or {}).get('text', '')
        text = a.text or planned_text
        if not text:
            fail(f'{v.path} has no text for {a.mood}; add it, or pass --text')
            return 1
        style = a.style if a.style is not None else (v.moods.get(a.mood) or {}).get('style', '') if a.act else ''
        done = voices.audition(v, a.mood, text, a.count, a.seed, style or '', a.source, a.add, pitch=a.pitch, accent=a.accent, sex=a.sex)
        for d in done:
            who, how = voices.nearest(d)
            print(f'  {d["out"]}   {d["seconds"]:.1f} s' + (f'   match {d["match"]:.2f}' if 'match' in d else '') + (f'   {d["made"]}' if a.mood == voices.HOME_MOOD else '')
                  + (f' ({d["about"]})' if d.get('about') else '') + (c('33' if how >= voices.MATCH else '2', f'   most like {who}, {how:.2f}') if who else ''))
        ok(f'{SLUG} voice play {a.who} {a.mood}, then {SLUG} voice keep {a.who} {a.mood} NUMBER')
        return 0
    if not a.pick:
        fail('voice keep needs an audition number or a file')
        return 2
    ok(f'{a.who} {a.mood}: {voices.keep(v, a.mood, a.pick, a.text or "")}')
    owed = casting.credit(str(v.moods[a.mood].get('made') or ''))
    if owed:
        warn(f'this voice needs a credit where the film is shown: {owed}')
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


def cmd_projects(_a) -> int:
    for project in sorted(p.parent for p in config.projects().glob('*/project.yaml')):
        scenes = sorted(p.parent.name for p in project.glob('scenes/*/scene.yaml'))
        print(f'{project.name:20} ' + (', '.join(scenes) or 'no scenes'))
    return 0


def cmd_clean(a) -> int:
    '''Empties the cache: all of it, a project's, or a scene's.'''
    root = config.cache()
    target = root / a.what if a.what else root
    if '..' in Path(a.what).parts or Path(a.what).is_absolute():
        fail('clean takes PROJECT or PROJECT/SCENE')
        return 2
    size = sum(p.stat().st_size for p in target.rglob('*') if p.is_file()) if target.is_dir() else 0
    for p in [target] if a.what else list(target.glob('*')):
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    ok(f'{size / 1e6:.0f} MB cleared from {target}')
    return 0


def cmd_config(a) -> int:
    if a.action == 'path':
        print(config.path())
    elif a.action == 'get':
        if len(a.values) != 1:
            fail('config get takes one setting')
            return 2
        value = config.home() if a.values[0] == 'home' else config.lookup(a.values[0])[0] if a.values[0] in config.NUMBERS else config.get(a.values[0])
        if value is None:
            return 1
        print(value)
    elif a.action == 'set':
        if not a.values or len(a.values) % 2:
            fail('config set takes a setting and a value, or several pairs')
            return 2
        pairs = list(zip(a.values[::2], a.values[1::2]))
        for key, _ in pairs:
            config.known(key)
        for key, value in pairs:
            config.store(key, value)
            if key == 'root' and value:
                for p in (config.projects(), config.shared_voices()):
                    p.mkdir(parents=True, exist_ok=True)
        ok(f'wrote {config.path()}')
    elif a.action == 'init':
        if config.path().exists():
            warn(f'{config.path()} is already there')
            return 1
        config.path().parent.mkdir(parents=True, exist_ok=True)
        config.path().write_text(config.template(), encoding='utf-8')
        ok(f'wrote {config.path()}')
    else:
        print(c('2', f'{config.path()}' + ('' if config.path().is_file() else '  (not written yet)')))
        for key in config.KEYS:
            value, source = config.lookup(key)
            print(f'{key:10} {value or "-":44} {source}')
    return 0


def cmd_doctor(_a) -> int:
    good = True
    p = config.get('root')
    (ok if p and p.is_dir() else warn)('root        ' + (f'not set: {SLUG} config set root FOLDER' if p is None else str(p) if p.is_dir() else f'{p} not found'))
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
    ready = [name for name in (*casting.DESIGNERS, *casting.LIBRARIES) if casting.installed(name)]
    ok('casting     ' + ', '.join(ready))
    return 0 if good else 1


# ── parser ─────────────────────────────────────────────────────────────────────────────


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog=SLUG, description=f'{NAME} {__version__}: films made from still pictures')
    ap.add_argument('--version', action='version', version=f'{NAME} {__version__}')
    ap.add_argument('--debug', action='store_true', help='write everything it does to a log file to send with a bug report, credentials left out; --debug=FILE picks the file')
    sub = ap.add_subparsers(dest='command', metavar='COMMAND')

    def add(name: str, fn, text: str, scene: bool = True):
        p = sub.add_parser(name, help=text, description=text, add_help=name != 'help')
        p.set_defaults(fn=fn)
        if scene:
            p.add_argument('scene', help='a scene: its name, PROJECT/SCENE, or a path')
            p.add_argument('--scratch', action='store_true', help='placeholder speech for lines with no voice')
            p.add_argument('--target', default='', metavar='NAME', help='the version for this target (default: the first)')
        return p

    p = add('new', cmd_new, 'start a scene', False)
    p.add_argument('scene', help='SCENE in this project, or PROJECT/SCENE; a new project is made too')
    p.add_argument('title')
    p.add_argument('--number', type=int)
    p.add_argument('--template', default='', metavar='NAME', help='start from templates/NAME instead of templates/default')
    p.add_argument('--like', default='', metavar='SCENE', help='start from another scene, without its pictures, speech and film')
    p = add('sort', cmd_sort, 'move the folders of an older project into global/ and resources/', False)
    p.add_argument('project', nargs='?', default='', help='default: the project you are in')
    p.add_argument('--go', action='store_true', help='move them; without it, only says what would move')
    p = add('rename', cmd_rename, 'rename a scene, or one of its files, and what names it', False)
    p.add_argument('what', help='SCENE, or a path to a picture, folder or project')
    p.add_argument('name')
    p = add('template', cmd_template, 'what new scenes start from', False)
    p.add_argument('action', choices=['list', 'save'])
    p.add_argument('scene', nargs='?', help='save: the scene to keep as a template')
    p.add_argument('name', nargs='?', default='default')
    p.add_argument('--project', default='')
    p = add('card', cmd_card, 'title cards: their styles, and how they look', False)
    p.add_argument('action', nargs='?', default='list', choices=['list', 'styles', 'sheet', 'show', 'play', 'add', 'copy', 'freeze', 'thaw'])
    p.add_argument('names', nargs='*', help='show, play, freeze, thaw: CARD; add: CARD STYLE; copy: STYLE NEW')
    p.add_argument('--scene', default='', help='show, play: with the title, number and cards of this scene')
    p.add_argument('--at', type=float, help='show: seconds into the card')
    p.add_argument('--out', help='show: write the picture here')
    p.add_argument('--project', default='', help='a project other than the one you are in')
    p.add_argument('--shared', action='store_true', help="copy: to the root's styles/, for every project")
    p.add_argument('--no-open', action='store_true')
    p = add('character', cmd_character, 'the people any scene of a project can use, and their looks', False)
    p.add_argument('action', nargs='?', default='list', choices=['list', 'new', 'look'])
    p.add_argument('who', nargs='?', help='a short name, as in a scene: hana')
    p.add_argument('look', nargs='?', help='look: what to call it')
    p.add_argument('--from', default='', metavar='SCENE', help='copy the views this scene has of them, and the pictures')
    p.add_argument('--start', type=int, metavar='N', help='look: the number of the first scene that has it')
    p.add_argument('--project', default='', help='a project other than the one you are in')
    p = add('frame', cmd_frame, 'open a page for framing shots by eye', False)
    p.add_argument('where', help='a scene folder, or a folder of pictures')
    p.add_argument('--target', default='', metavar='NAME', help="frame for this target's shape")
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
    p.add_argument('--all', action='store_true', help='a film for every target')
    p.add_argument('--jobs', type=int, default=0, help='cuts drawn at once (default: one per core)')
    p.add_argument('--open', action='store_true')
    p = add('list', cmd_list, 'the moves, effects, rooms and sounds there are, and your sound files and clips', False)
    p.add_argument('scene', nargs='?', default='', help="a scene, to include its own files")
    p.add_argument('--project', default='', help='a project other than the one you are in')

    p = add('voice', cmd_voice, 'make and keep character voices', False)
    p.add_argument('action', choices=['list', 'audition', 'play', 'keep', 'compare', 'sources', 'people', 'stop'], help='stop: unload the speech models now')
    p.add_argument('who', nargs='?', help='a character; people: a library')
    p.add_argument('--project', default='', help='a project other than the one you are in')
    p.add_argument('--shared', action='store_true', help="a voice every project can use, in the root's voices/")
    p.add_argument('mood', nargs='?', default=voices.HOME_MOOD)
    p.add_argument('pick', nargs='?', help='keep: an audition number, or a recording; play: one audition, or kept')
    p.add_argument('--text', help='the words of the clip')
    p.add_argument('--count', type=int, default=4)
    p.add_argument('--seed', type=int, default=1, help='another number gives other candidates')
    p.add_argument('--from', dest='source', default='', metavar='SOURCE', help="qwen, voxcpm, donated, accents, donated:ID, or a recording (default: voice.yaml's from, else qwen)")
    p.add_argument('--pitch', default='', help='from recordings: deep, low, middle, high, or a range in Hz such as 150-190')
    p.add_argument('--accent', default='', help='from accents: American, Indian, Irish and so on')
    p.add_argument('--sex', default='', choices=['', 'woman', 'man'], help='from accents')
    p.add_argument('--add', action='store_true', help='keep the candidates there are, and add to them')
    p.add_argument('--act', action='store_true', help="design the mood again with the voice's style note for it")
    p.add_argument('--style', help='the same, with this direction')
    p = add('speak', cmd_speak, "generate the scene's missing lines")
    p.add_argument('--dry-run', action='store_true')
    p.add_argument('--tries', type=int, default=4, help='most attempts at a line that strays from its voice')
    p.add_argument('--match', type=float, default=voices.MATCH, help='how alike is close enough, 0 to 1')
    p.add_argument('--prune', action='store_true', help='delete lines the scene no longer uses')
    p = add('targets', cmd_targets, 'what films can be made for, or what a scene is made for', False)
    p.add_argument('scene', nargs='?')
    p = add('link', cmd_link, 'keep the address a film was uploaded to', False)
    p.add_argument('scene')
    p.add_argument('url', nargs='?', help='leave it out to list them')
    p.add_argument('--target', default='', metavar='NAME', help='which version (default: worked out from the address)')
    p.add_argument('--forget', action='store_true')
    p = add('comic', cmd_comic, "comic pages from a scene's views and lines, or from pictures", False)
    p.add_argument('action', choices=['new', 'draw', 'list'], help='new: make pages; draw: draw them for the website; list: say what there is')
    p.add_argument('scene', help='SCENE or PROJECT/SCENE')
    p.add_argument('pictures', nargs='*', help='new: pictures for a page, such as screenshots; without them, pages come from the scene')
    p = add('export', cmd_export, 'write the files a website is made from: poster, films, addresses, cast', False)
    p.add_argument('what', nargs='?', default='', help='SCENE, PROJECT or PROJECT/SCENE (default: the project you are in)')
    p = add('pressroom', cmd_pressroom, 'make or update the pages of a Pressroom site from a scene or project', False)
    p.add_argument('what', nargs='?', default='', help='SCENE, PROJECT or PROJECT/SCENE (default: the project you are in)')
    p.add_argument('--site', required=True, help="the site's folder or name")
    p.add_argument('--program', default='pressroom', help='the pressroom program (default: the one on PATH)')
    p.add_argument('--film', action='store_true', help='with no address, put the film itself in the page')
    p.add_argument('--refresh', action='store_true', help='take the title, description, cast and transcript again')
    p.add_argument('--offline', action='store_true', help='do not look anything up')
    add('projects', cmd_projects, 'the projects there are, and their scenes', False)
    p = add('config', cmd_config, 'show or change where things are kept', False)
    p.add_argument('action', nargs='?', default='show', choices=['show', 'get', 'set', 'path', 'init'])
    p.add_argument('values', nargs='*', help='get: a setting; set: a setting and its value')
    p = add('clean', cmd_clean, 'empty the cache; everything in it can be made again', False)
    p.add_argument('what', nargs='?', default='', help='PROJECT or PROJECT/SCENE')
    add('doctor', cmd_doctor, 'check the config, ffmpeg, the GPU and the voice environment', False)
    add('tui', cmd_tui, 'the full-screen interface', False)
    p = add('gui', cmd_gui, 'the window', False)
    p.add_argument('scene', nargs='?')
    p = add('help', cmd_help, 'read or search the documentation', False)
    p.add_argument('words', nargs='*', metavar='PAGE|WORDS')
    return ap


def shows_windows() -> bool:
    '''Whether there is a desktop to open a window on.'''
    return not sys.platform.startswith('linux') or any(os.environ.get(name) for name in ('DISPLAY', 'WAYLAND_DISPLAY', 'QT_QPA_PLATFORM'))


def main(argv: list[str] | None = None) -> int:
    '''With no arguments, the window.'''
    ap = parser()
    argv, wanted = debuglog.take(sys.argv[1:] if argv is None else argv, ENV_PREFIX)
    if wanted is not None:
        debuglog.start(wanted, NAME, __version__, config.home(), argv)
    if not argv and shows_windows():
        argv = ['gui']
    a = ap.parse_args(argv)
    if not a.command:
        ap.print_help()
        return 2
    try:
        return a.fn(a)
    except BrokenPipeError:
        sys.stderr.close()
        return 0
    except (SceneError, StyleError, layout.LayoutError, VoiceError, ConfigError, targets.TargetError, OSError, subprocess.CalledProcessError) as exc:
        fail(str(exc))
        return 1
    except KeyboardInterrupt:
        return 130
