'''Cutaway's documentation, as a book.'''

from pathlib import Path

from indevlin.appkit.helpdocs import Book, Page, command, show

__all__ = ['Book', 'Page', 'book', 'command', 'show']


def book() -> Book:
    from . import NAME

    here = Path(__file__).resolve().parent
    inside = here / 'docs'
    return Book(inside if inside.is_dir() else here.parent.parent / 'docs', NAME)
