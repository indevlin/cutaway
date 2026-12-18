#!/usr/bin/env python3
"""Writes the repository's documentation as wiki pages: sync_wiki.py REPO WIKI.

README.md is Home, CHANGELOG.md is Release-Notes, and each page of docs/ is named for its
title. docs/index.md gives the sidebar its headings and order. A link to another page
becomes a wiki link, a picture its address on GitHub, and anything else a link to the file.
Pages that nothing here wrote are removed.
"""

from __future__ import annotations

import os
import posixpath
import re
import sys
from pathlib import Path

REPO, WIKI = Path(sys.argv[1]), Path(sys.argv[2])
SLUG = os.environ.get('GITHUB_REPOSITORY') or f'indevlin/{REPO.resolve().name}'
PICTURE = re.compile(r'\.(png|jpe?g|gif|svg|webp)$', re.I)


def page_name(title: str) -> str:
    return re.sub(r'\s+', '-', re.sub(r'[^\w\s-]', '', title).strip())


def title_of(path: Path) -> str:
    return next(line[2:].strip() for line in path.read_text(encoding='utf-8').splitlines() if line.startswith('# '))


PAGES = {'README.md': 'Home', 'CHANGELOG.md': 'Release-Notes', 'docs/index.md': 'Contents'}
for doc in sorted((REPO / 'docs').glob('*.md')):
    PAGES.setdefault(f'docs/{doc.name}', page_name(title_of(doc)))
if len({name.lower() for name in PAGES.values()}) != len(PAGES):
    sys.exit(f'two pages have the same name: {sorted(PAGES.values())}')


def address(source: str, target: str) -> str:
    if re.match(r'[a-z][a-z0-9+.-]*:|#|//', target, re.I):
        return target
    path, _, anchor = target.partition('#')
    anchor = f'#{anchor}' if anchor else ''
    path = posixpath.normpath(posixpath.join(posixpath.dirname(source), path))
    if path in PAGES:
        return PAGES[path] + anchor
    if not (REPO / path).exists():
        sys.exit(f'{source} links to {target}, which is not there')
    if PICTURE.search(path):
        return f'https://raw.githubusercontent.com/{SLUG}/main/{path}'
    return f'https://github.com/{SLUG}/{"tree" if (REPO / path).is_dir() else "blob"}/main/{path}{anchor}'


def rewritten(source: str, text: str) -> str:
    out, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith('```'):
            fenced = not fenced
        elif not fenced:
            line = re.sub(r'\]\(([^()\s]+)\)', lambda m: f']({address(source, m[1])})', line)
        out.append(line)
    return '\n'.join(out) + '\n'


def main() -> None:
    written = {'_Sidebar.md'}
    for source, name in PAGES.items():
        text = (REPO / source).read_text(encoding='utf-8')
        if source.startswith('docs/'):  # the wiki shows the title itself
            text = re.sub(r'\A# .*\n+', '', text)
        (WIKI / f'{name}.md').write_text(rewritten(source, text), encoding='utf-8')
        written.add(f'{name}.md')
    side = ['[Home](Home)', '']
    for line in (REPO / 'docs/index.md').read_text(encoding='utf-8').splitlines():
        if line.startswith('## '):
            side += ['', f'**{line[3:]}**', '']
        elif m := re.match(r'- \[([^\]]+)\]\(([\w-]+\.md)\)', line):
            side.append(f'- [{m[1]}]({PAGES["docs/" + m[2]]})')
    side += ['', '[Release notes](Release-Notes)']
    (WIKI / '_Sidebar.md').write_text('\n'.join(side) + '\n', encoding='utf-8')
    for page in WIKI.glob('*.md'):
        if page.name not in written and not page.name.startswith('_'):
            page.unlink()
            print(f'removed {page.name}')
    print(f'{len(written)} pages')


if __name__ == '__main__':
    main()
