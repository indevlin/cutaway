'''Where a project keeps things.

    PROJECT/scenes/       the films
    PROJECT/global/       what any scene can use
    PROJECT/resources/    fonts and art, and notes that no film is made from

Projects from before 20261217 have these folders beside project.yaml instead, and work the same.
A path in YAML can leave out global/ or resources/, so sorting a project changes none of its files.
'''

from __future__ import annotations

from pathlib import Path
from typing import Optional

SECTIONS: dict[str, tuple[str, ...]] = {
    'global': ('characters', 'voices', 'shots', 'styles', 'templates', 'cards'),
    'resources': ('art', 'docs', 'fonts'),
}
HOME = {name: section for section, names in SECTIONS.items() for name in names}
#: What each folder is for, as the window says it.
ABOUT = {
    'scenes': 'Every scene of the project, each with its own pictures, speech and films.',
    'global': 'What any scene can use.',
    'resources': 'Fonts and art, and whatever else goes with the project. Notes, plans and blanks can go anywhere in here.',
    'characters': 'People more than one scene uses, with their pictures and looks.',
    'voices': 'What each character sounds like.',
    'shots': 'Pictures any scene can use. A picture for one scene goes in that scene.',
    'styles': 'Card styles of this project\'s own.',
    'templates': 'What a new scene starts from.',
    'cards': 'Finished title cards, kept as films.',
    'art': 'Logos and drawings for cards, named in project.yaml or a scene.',
    'docs': 'Notes and plans. Nothing is made from them.',
    'fonts': 'Fonts named in project.yaml or a scene.',
}


class LayoutError(ValueError):
    pass


def place(project: Path, name: str) -> Path:
    '''The folder a project keeps characters, voices, fonts and so on in.'''
    now, before = project / HOME[name] / name, project / name
    return before if before.is_dir() and not now.is_dir() else now


def named(project: Path, name: str) -> Optional[Path]:
    '''The file a path in YAML names, with or without global/ or resources/.'''
    return next((p for p in (project / name, *(project / s / name for s in SECTIONS)) if p.is_file()), None)


def section(path: Path) -> str:
    '''Which of a project's three parts a folder is, or nothing.'''
    return path.name if path.name in ('scenes', *SECTIONS) and (path.parent / 'project.yaml').is_file() else ''


def unsorted(project: Path) -> list[tuple[Path, Path]]:
    '''Folders still beside project.yaml, and where each goes.'''
    return [(project / name, project / home / name) for name, home in HOME.items() if (project / name).is_dir()]


def sort(project: Path) -> list[tuple[Path, Path]]:
    '''Moves them. Nothing is written over: if two files would meet, nothing moves at all.'''
    found = unsorted(project)
    for old, new in found:
        both = [p.name for p in old.iterdir() if (new / p.name).exists()] if new.is_dir() else []
        if both:
            raise LayoutError(f'{old.name}/ and {new.parent.name}/{new.name}/ both have {", ".join(sorted(both))}; move or rename one first')
    for old, new in found:
        if new.is_dir():
            for p in list(old.iterdir()):
                p.rename(new / p.name)
            old.rmdir()
        else:
            new.parent.mkdir(exist_ok=True)
            old.rename(new)
    return found


__all__ = ['ABOUT', 'HOME', 'LayoutError', 'SECTIONS', 'named', 'place', 'section', 'sort', 'unsorted']
