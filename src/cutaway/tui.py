'''The full-screen interface. Long work runs Cutaway's own commands.'''

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Optional

from rich.markup import escape
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen, Screen
from textual.widgets import DataTable, Footer, Header, Input, Label, MarkdownViewer, OptionList, RichLog, SelectionList, Static, TabbedContent, TabPane, Tree

from . import NAME, checks, config, edit, publish, targets, voices
from .config import ConfigError
from .director import clock, plain, timeline
from .helpdocs import Book, book
from .model import Scene, SceneError, load, read_yaml
from .styles import StyleError

ERRORS = (SceneError, StyleError, ConfigError, targets.TargetError, voices.VoiceError, OSError, ValueError)


class Ask(ModalScreen[Optional[str]]):
    BINDINGS = [Binding('escape', 'cancel', 'Cancel')]

    def __init__(self, title: str, value: str = '', placeholder: str = ''):
        super().__init__()
        self.heading, self.value, self.placeholder = title, value, placeholder

    def compose(self) -> ComposeResult:
        with Vertical(classes='dialog'):
            yield Label(f'[b]{escape(self.heading)}[/b]')
            yield Input(value=self.value, placeholder=self.placeholder)
            yield Label('[b]enter[/b] ok   [b]esc[/b] cancel', classes='hint')

    def on_input_submitted(self, e: Input.Submitted) -> None:
        self.dismiss(e.value.strip())

    def action_cancel(self) -> None:
        self.dismiss(None)


class Targets(ModalScreen[Optional[list]]):
    BINDINGS = [Binding('enter', 'use', 'Use these', priority=True), Binding('escape', 'cancel', 'Cancel')]

    def __init__(self, now: dict):
        super().__init__()
        self.now = now

    def compose(self) -> ComposeResult:
        with Vertical(classes='dialog'):
            yield Label('[b]A film for each of these[/b]')
            rows = {**targets.BUILT_IN, **self.now}
            names = [*self.now, *(n for n in rows if n not in self.now)]
            yield SelectionList(*((f'{n:10} {rows[n].size[0]} x {rows[n].size[1]}  {escape(rows[n].about)}', n, n in self.now) for n in names))
            yield Label('[b]space[/b] tick   [b]enter[/b] use these   [b]esc[/b] cancel. The first ticked is the main one', classes='hint')

    def action_use(self) -> None:
        listed = self.query_one(SelectionList)
        order = [o.value for o in (listed.get_option_at_index(i) for i in range(listed.option_count))]
        self.dismiss([n for n in order if n in listed.selected])

    def action_cancel(self) -> None:
        self.dismiss(None)


class HelpScreen(Screen):
    BINDINGS = [Binding('escape,q', 'close', 'Close'), Binding('slash', 'search', 'Search')]

    def __init__(self, pages: Book):
        super().__init__()
        self.book = pages
        self.rows: list = []

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id='contents'):
                yield Input(placeholder='search', id='words')
                yield OptionList(id='pages')
            yield MarkdownViewer('', show_table_of_contents=False)
        yield Footer()

    async def on_mount(self) -> None:
        self.fill('')
        self.query_one('#pages').focus()
        if self.rows:
            await self.show(self.rows[0][1])

    def fill(self, words: str) -> None:
        found = [(p, '') for p in self.book.pages()] if not words.strip() else [(p, h) for p, h, _ in self.book.search(words)[:24]]
        self.rows = [(f'{p.title}: {h}' if h and h != p.title else p.title, p) for p, h in found]
        listed = self.query_one('#pages', OptionList)
        listed.clear_options()
        listed.add_options([escape(title) for title, _ in self.rows])

    async def show(self, page) -> None:
        viewer = self.query_one(MarkdownViewer)
        await viewer.document.update(page.text)
        viewer.scroll_home(animate=False)

    def on_input_changed(self, e: Input.Changed) -> None:
        self.fill(e.value)

    async def on_option_list_option_selected(self, e: OptionList.OptionSelected) -> None:
        await self.show(self.rows[e.option_index][1])

    async def on_markdown_link_clicked(self, e) -> None:
        e.stop()
        e.prevent_default()
        name = e.href.split('#')[0]
        page = self.book.page(name) if name else None
        if page:
            await self.show(page)
        elif e.href.startswith('http'):
            self.app.open_url(e.href)

    def action_search(self) -> None:
        self.query_one('#words').focus()

    def action_close(self) -> None:
        self.dismiss()


class CutawayApp(App):
    TITLE = NAME
    CSS = '''
    #left { width: 34; border-right: solid $accent 40%; }
    #about { padding: 0 1 1 1; height: auto; }
    #state { padding: 0 1; height: auto; }
    Ask, Targets { align: center middle; }
    .dialog { width: 84; height: auto; max-height: 80%; padding: 1 2; border: thick $accent; background: $surface; }
    .hint { color: $text-muted; }
    HelpScreen #contents { width: 38; border-right: solid $accent 40%; }
    '''
    BINDINGS = [
        Binding('n', 'new', 'New'), Binding('e', 'edit', 'Edit'), Binding('E', 'edit_project', 'Project file', show=False), Binding('f', 'frame', 'Frame'),
        Binding('b', 'board', 'Board'), Binding('c', 'check', 'Check'), Binding('s', 'speak', 'Speak'), Binding('d', 'draft', 'Draft'), Binding('r', 'render', 'Render'),
        Binding('a', 'render_all', 'All targets'), Binding('t', 'target', 'Target'), Binding('T', 'targets', 'Set targets', show=False), Binding('l', 'link', 'Address'),
        Binding('x', 'stop', 'Stop', show=False), Binding('question_mark,f1', 'help', 'Help', key_display='?'), Binding('q', 'quit', 'Quit'),
    ]

    def __init__(self):
        super().__init__()
        self.scene: Optional[Path] = None
        self.project: Optional[Path] = None
        self.ep: Optional[Scene] = None
        self.want = ''
        self.process = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            with Vertical(id='left'):
                tree: Tree = Tree('projects', id='tree')
                tree.show_root = False
                yield tree
            with Vertical():
                yield Static('', id='about')
                with TabbedContent(id='tabs'):
                    with TabPane('Plan', id='tab-plan'):
                        yield DataTable(id='plan', cursor_type='row', zebra_stripes=True)
                    with TabPane('Films', id='tab-films'):
                        yield DataTable(id='films', cursor_type='row', zebra_stripes=True)
                    with TabPane('Output', id='tab-output'):
                        yield RichLog(id='log', wrap=True, markup=False, highlight=False)
                yield Static('', id='state')
        yield Footer()

    def on_mount(self) -> None:
        self.query_one('#plan', DataTable).add_columns('at', 'for', 'part', 'seen', 'said')
        self.query_one('#films', DataTable).add_columns('target', 'shape', 'length', 'film', 'address')
        self.fill_tree()
        self.query_one('#tree').focus()

    # ── showing ──────────────────────────────────────────────────────────────────────────

    def fill_tree(self) -> None:
        tree = self.query_one('#tree', Tree)
        tree.clear()
        try:
            root = config.projects()
        except ConfigError as exc:
            self.query_one('#about', Static).update(f'{escape(str(exc))}\n\nPress n to choose a folder and make the first scene.')
            return
        for project in sorted(p.parent for p in root.glob('*/project.yaml')):
            node = tree.root.add(project.name, data=(project, None), expand=True)
            for p in sorted(project.glob('scenes/*/scene.yaml')):
                leaf = node.add_leaf(p.parent.name, data=(project, p.parent))
                if self.scene in (None, p.parent):
                    self.project, self.scene = project, p.parent
                    self.call_after_refresh(tree.move_cursor, leaf)
        self.fill()

    def on_tree_node_highlighted(self, e: Tree.NodeHighlighted) -> None:
        if e.node.data and e.node.data[1] and e.node.data[1] != self.scene:
            self.project, self.scene = e.node.data
            self.want = ''
            self.fill()
        elif e.node.data:
            self.project = e.node.data[0]

    def fill(self) -> None:
        about, plan, films = self.query_one('#about', Static), self.query_one('#plan', DataTable), self.query_one('#films', DataTable)
        plan.clear()
        films.clear()
        if self.scene is None:
            about.update('No scenes yet: n makes one.')
            return
        try:
            ep = load(self.scene, self.want)
            tl = timeline(ep, voices.lookup(ep))
        except ERRORS as exc:
            self.ep = None
            about.update(f'[b]{escape(self.scene.name)}[/b]\n[red]{escape(str(exc))}[/red]')
            return
        self.ep = ep
        silent = sum(not s.voice for s in tl.spoken)
        made_for = f'   [cyan]{ep.target.name}[/]' + (f' of {len(ep.targets)}' if len(ep.targets) > 1 else '') if ep.target else ''
        over = f'\n[yellow]past {clock(ep.target.longest)}: {escape(ep.target.why)}[/]' if ep.target and ep.target.longest and tl.end > ep.target.longest else ''
        about.update(f'[b]{ep.number}. {escape(ep.title)}[/b]\n{clock(tl.end)}   {len(tl.cuts)} cuts   {ep.size[0]} x {ep.size[1]}{made_for}' + (f'   [yellow]{silent} of {len(tl.spoken)} lines have no voice[/]' if silent else '') + over)
        for cut in tl.cuts:
            said = [f'{ep.person(s.line.who).name or "*"}: {plain(s.line.text)}' for s in tl.spoken if cut.start <= s.start < cut.end]
            plan.add_row(clock(cut.start), f'{cut.length:.1f}', escape(cut.part.name), escape(cut.view.name if cut.view else cut.part.card), escape('\n'.join(said)), height=max(1, len(said)))
        data = publish.read_json(publish.manifest(ep))
        there, links = {f.get('target'): f for f in data.get('films') or []}, publish.links(ep)
        for name in dict.fromkeys([*(ep.targets or ['web']), *there, *links]):
            t, f = ep.targets.get(name), there.get(name) or {}
            films.add_row(name, t.aspect if t else '', clock(f['seconds']) if f else '', f.get('file', 'not rendered'), links.get(name, ''))

    # ── work ─────────────────────────────────────────────────────────────────────────────

    def ready(self) -> bool:
        if self.ep is None:
            self.notify('no scene to work on' if self.scene is None else 'the scene cannot be read: e edits it', severity='warning')
        return self.ep is not None

    def command(self, title: str, args: list[str], then=None) -> None:
        if self.process is not None:
            self.notify('still busy: x stops it', severity='warning')
            return
        self.process = True
        self.run_command(title, args, then)

    @work(group='command')
    async def run_command(self, title: str, args: list[str], then) -> None:
        log, state = self.query_one('#log', RichLog), self.query_one('#state', Static)
        self.query_one('#tabs', TabbedContent).active = 'tab-output'
        log.write(f'── {title}')
        state.update(f'[cyan]{title}…[/]')
        own = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-u', '-m', __package__]
        import indevlin.appkit

        kit = str(Path(indevlin.appkit.__file__).resolve().parents[2])
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'PYTHONPATH': os.pathsep.join(filter(None, (str(Path(__file__).resolve().parent.parent), kit, os.environ.get('PYTHONPATH'))))}
        try:
            p = self.process = await asyncio.create_subprocess_exec(*own, *args, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=env)
            async for line in p.stdout:
                log.write(line.decode('utf-8', 'replace').rstrip())
            code = await p.wait()
        except OSError as exc:
            log.write(str(exc))
            code = 1
        self.process = None
        state.update('' if code == 0 else f'[yellow]{title}: see the output[/]')
        log.write(f'── {title}: ' + ('done' if code == 0 else 'stopped'))
        if then:
            then()
        self.fill()

    def target_args(self) -> list[str]:
        return ['--target', self.ep.target.name] if self.ep and self.ep.target else []

    def action_draft(self) -> None:
        if self.ready():
            self.command('draft', ['render', str(self.scene), '--draft', '--open', *self.target_args()])

    def action_render(self) -> None:
        if self.ready():
            self.command('render', ['render', str(self.scene), *self.target_args()])

    def action_render_all(self) -> None:
        if self.ready():
            self.command('render every target', ['render', str(self.scene), '--all'])

    def action_speak(self) -> None:
        if self.ready():
            self.command('speak the lines', ['speak', str(self.scene)])

    def action_board(self) -> None:
        if self.ready():
            self.command('storyboard', ['board', str(self.scene), *self.target_args()])

    def action_frame(self) -> None:
        if self.ready():
            self.command('framing page', ['frame', str(self.scene), *self.target_args()])

    @work(thread=True, group='check')
    def action_check(self) -> None:
        if self.ep is None:
            self.call_from_thread(self.ready)
            return
        ep = self.ep
        try:
            found = checks.problems(ep, timeline(ep, voices.lookup(ep)))
        except ERRORS as exc:
            found = [str(exc)]

        def show() -> None:
            self.query_one('#tabs', TabbedContent).active = 'tab-output'
            log = self.query_one('#log', RichLog)
            log.write('── check')
            for p in found or ['nothing wrong']:
                log.write(p)

        self.call_from_thread(show)

    def action_stop(self) -> None:
        if self.process not in (None, True):
            self.process.terminate()

    # ── files ────────────────────────────────────────────────────────────────────────────

    def edit_file(self, path: Path) -> None:
        import shlex
        import subprocess

        editor = os.environ.get('VISUAL') or os.environ.get('EDITOR') or ('notepad' if os.name == 'nt' else 'vi')
        with self.suspend():
            subprocess.run([*shlex.split(editor), str(path)])
        self.fill()

    def action_edit(self) -> None:
        if self.scene:
            self.edit_file(self.scene / 'scene.yaml')

    def action_edit_project(self) -> None:
        if self.project:
            self.edit_file(self.project / 'project.yaml')

    def action_new(self) -> None:
        try:
            config.projects()
        except ConfigError:
            def chosen(folder: Optional[str]) -> None:
                if folder:
                    config.store('root', str(Path(folder).expanduser()))
                    self.action_new()

            self.push_screen(Ask('A folder for projects and voices', '~/cutaway'), chosen)
            return

        def named(name: Optional[str]) -> None:
            if not name:
                return

            def titled(title: Optional[str]) -> None:
                if title:
                    where = name if '/' in name else f'{self.project.name}/{name}' if self.project else name
                    self.scene = None
                    self.command('new scene', ['new', where, title], self.fill_tree)

            self.push_screen(Ask('Its title'), titled)

        self.push_screen(Ask('New scene: PROJECT/SCENE', f'{self.project.name}/' if self.project else ''), named)

    def action_target(self) -> None:
        '''The next of the scene's targets.'''
        if self.ready():
            names = list(self.ep.targets)
            if len(names) < 2:
                self.notify('it has one target: T sets more')
                return
            self.want = names[(names.index(self.ep.target.name) + 1) % len(names)]
            self.fill()

    def action_targets(self) -> None:
        if not self.ready():
            return
        path = self.ep.path if 'targets' in read_yaml(self.ep.path) else self.ep.project_path

        def chosen(names: Optional[list]) -> None:
            if names:
                try:
                    path.write_text(edit.put_targets(path.read_text(encoding='utf-8'), names), encoding='utf-8')
                except ERRORS as exc:
                    self.notify(str(exc), severity='error', timeout=8)
                self.want = ''
                self.fill()

        self.push_screen(Targets(self.ep.targets), chosen)

    def action_link(self) -> None:
        if not self.ready():
            return
        name = self.ep.target.name if self.ep.target else 'web'

        def typed(url: Optional[str]) -> None:
            if url is not None:
                try:
                    publish.link(self.ep, url, name)
                except ERRORS as exc:
                    self.notify(str(exc), severity='error')
                self.fill()

        self.push_screen(Ask(f'Where the {name} film was uploaded', publish.links(self.ep).get(name, ''), 'https://'), typed)

    def action_help(self) -> None:
        self.push_screen(HelpScreen(book()))


def run() -> int:
    CutawayApp().run()
    return 0
