'''The config file: where projects, pictures, output and the speech model are.

$CUTAWAY_CONFIG, else cutaway/config.yaml in $XDG_CONFIG_HOME or ~/.config. An environment
variable named for a key (CUTAWAY_PROJECTS, CUTAWAY_SHOTS...) wins over the file.
'''

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

import yaml

from .identity import ENV_PREFIX, NAME, SLUG

#: key: (default, what it holds)
KEYS: dict[str, tuple[str, str]] = {
    'projects': ('', 'Video projects. A project is a folder with a series.yaml; it holds its own voices/ and episodes.'),
    'shots': ('', 'Screenshots. A "shots: NAME" line in a series or episode is a folder in here.'),
    'build': ('build', 'Drawn cuts. A plain name is a folder in each project; a full path gets a folder for each project.'),
    'dist': ('dist', 'Finished films, placed the same way.'),
    'voice_env': ('', "The speech model's Python environment."),
    'models': ('', "The speech models. Empty: Hugging Face's own cache."),
}
IN_PROJECT = ('build', 'dist')


class ConfigError(ValueError):
    pass


def path() -> Path:
    given = os.environ.get(f'{ENV_PREFIX}_CONFIG')
    base = Path(os.environ.get('XDG_CONFIG_HOME') or '~/.config').expanduser()
    return Path(given).expanduser() if given else base / SLUG / 'config.yaml'


def template() -> str:
    out = [f'# {NAME} config. ~ and $VARIABLES work in paths.\n']
    for key, (default, about) in KEYS.items():
        out.append(f'\n# {about}\n{key}:{" " + default if default else ""}\n')
    return ''.join(out)


def read() -> dict[str, str]:
    p = path()
    if not p.is_file():
        return {}
    try:
        data = yaml.safe_load(p.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f'{p}: {exc}') from exc
    if not isinstance(data, dict):
        raise ConfigError(f'{p}: expected KEY: VALUE lines')
    for key in data:
        known(str(key), f'{p}: ')
    return {k: str(v) for k, v in data.items() if v not in (None, '')}


def known(key: str, where: str = '') -> None:
    if key not in KEYS:
        raise ConfigError(f'{where}unknown setting {key!r}; there is {", ".join(KEYS)}')


def lookup(key: str) -> tuple[str, str]:
    '''The value as written, and where it came from.'''
    known(key)
    variable = f'{ENV_PREFIX}_{key.upper()}'
    if os.environ.get(variable):
        return os.environ[variable], f'${variable}'
    value = read().get(key)
    return (value, 'config') if value else (KEYS[key][0], 'default' if KEYS[key][0] else 'not set')


def get(key: str) -> Optional[Path]:
    '''The setting as a path, or None when it isn't set.'''
    value, source = lookup(key)
    if not value:
        return None
    p = Path(os.path.expandvars(value)).expanduser()
    if not p.is_absolute() and key not in IN_PROJECT:
        raise ConfigError(f'{key} is {value!r} ({source}); it needs a full path')
    return p


def need(key: str) -> Path:
    p = get(key)
    if p is None:
        raise ConfigError(f'{key} is not set: {SLUG} config set {key} FOLDER')
    return p


def store(key: str, value: str) -> Path:
    '''Writes one setting, leaving the rest of the file as it is.'''
    known(key)
    read()
    p = path()
    text = p.read_text(encoding='utf-8') if p.is_file() else template()
    if value and key not in IN_PROJECT and not value.startswith(('~', '$')):
        value = str(Path(value).absolute())
    line = f'{key}:' + (' ' + yaml.safe_dump(value, width=10**6, allow_unicode=True).splitlines()[0] if value else '')
    text, n = re.subn(rf'^{key}[ \t]*:.*$', lambda _: line, text, count=1, flags=re.M)
    if not n:
        text = text.rstrip('\n') + f'\n{line}\n'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return p


def project_name(folder: Path) -> Path:
    '''A project's place in the projects folder, or just its folder name when it's kept elsewhere.'''
    root = get('projects')
    try:
        return folder.relative_to(root.resolve()) if root and folder != root.resolve() else Path(folder.name)
    except ValueError:
        return Path(folder.name)


def output(key: str, project: Path) -> Path:
    '''The build or dist folder for a project.'''
    p = need(key)
    return p / project_name(project) if p.is_absolute() else project / p
