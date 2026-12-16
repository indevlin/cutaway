'''Documentation as a book: docs/index.md lists its pages in order, and every help screen reads it from here.'''

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Page:
    name: str
    title: str
    path: Path

    @property
    def text(self) -> str:
        return self.path.read_text(encoding='utf-8')


class Book:
    def __init__(self, folder: Path, title: str = ''):
        self.folder, self.title = Path(folder), title

    def pages(self) -> list[Page]:
        '''index.md, then each page it links to.'''
        index = self.folder / 'index.md'
        if not index.is_file():
            return []
        out = [Page('index', self.title or 'Contents', index)]
        for title, link in re.findall(r'\[([^\]]+)\]\(([\w-]+\.md)\)', index.read_text(encoding='utf-8')):
            p = self.folder / link
            if p.is_file() and p not in [x.path for x in out]:
                out.append(Page(p.stem, title, p))
        return out

    def page(self, name: str) -> Optional[Page]:
        wanted = name.lower().removesuffix('.md')
        pages = self.pages()
        return next((p for p in pages if p.name == wanted), None) or next((p for p in pages if p.title.lower() == wanted), None)

    def search(self, words: str) -> list[tuple[Page, str, str]]:
        '''(page, heading, line) for each section with every word in it, best first.'''
        wanted = [w.lower() for w in words.split()]
        hits = []
        for n, page in enumerate(self.pages()):
            heading, lines = page.title, []
            sections = []
            fenced = False
            for line in page.text.splitlines():
                fenced ^= line.startswith('```')
                m = None if fenced else re.match(r'#+\s+(.*)', line)
                if m:
                    sections.append((heading, lines))
                    heading, lines = re.sub(r'[`*]', '', m.group(1)), []
                else:
                    lines.append(line)
            sections.append((heading, lines))
            for title, body in sections:
                text = ' '.join([title, *body]).lower()
                if wanted and all(w in text for w in wanted):
                    line = next((x.strip() for x in body if any(w in x.lower() for w in wanted)), '')
                    score = sum(w in title.lower() for w in wanted) * 10 + sum(text.count(w) for w in wanted)
                    hits.append((-score, n, page, title, line[:160]))
        return [(p, t, line) for _, _, p, t, line in sorted(hits, key=lambda h: h[:2])]


def show(text: str) -> None:
    '''Markdown in the terminal: glow when it is installed, else Rich, else as it is.'''
    if sys.stdout.isatty() and shutil.which('glow'):
        subprocess.run(['glow', '-p', '-'], input=text, text=True)
        return
    try:
        from rich.console import Console
        from rich.markdown import Markdown
    except ImportError:
        print(text)
        return
    console = Console()
    if not console.is_terminal:
        print(text)
        return
    with console.pager(styles=True):
        console.print(Markdown(text))


def command(book: Book, words: list[str], program: str) -> int:
    '''`help`, `help PAGE`, `help SOME WORDS`.'''
    if not words:
        page = book.page('index')
        if page is None:
            print('the documentation is not installed', file=sys.stderr)
            return 1
        print(f'{page.title}\n')
        for p in book.pages()[1:]:
            print(f'  {p.name:16} {p.title}')
        print(f'\n{program} help PAGE shows one; {program} help WORDS searches them')
        return 0
    page = book.page(' '.join(words))
    if page:
        show(page.text)
        return 0
    hits = book.search(' '.join(words))
    for p, heading, line in hits[:12]:
        print(f'{p.name}: {heading}\n    {line}')
    if not hits:
        print(f'nothing about {" ".join(words)!r}')
    return 0 if hits else 1


def book() -> Book:
    from . import NAME

    here = Path(__file__).resolve().parent
    inside = here / 'docs'
    return Book(inside if inside.is_dir() else here.parent.parent / 'docs', NAME)
