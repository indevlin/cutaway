'''Films made from still pictures: camera moves, cuts, voices, captions and sound.'''

from pathlib import Path

from .identity import NAME, SLUG


def _read_version() -> str:
    here = Path(__file__).resolve().parent
    for path in (here.parent.parent / 'version', here / 'version'):
        if path.is_file():
            return path.read_text(encoding='utf-8').strip()
    return '0'


__version__ = _read_version()
__all__ = ['NAME', 'SLUG', '__version__']
