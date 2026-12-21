'''Where everything is.

    ~/.local/share/cutaway/     this application's own files: $CUTAWAY_HOME, or under $XDG_DATA_HOME;
                                ~/Library/Application Support/Cutaway or %LOCALAPPDATA%\\Cutaway elsewhere
      config.yaml
      voice/  voice-voxcpm/  voice-chatterbox/   the speech models' Python environments
      run/                      the voice servers' ports and logs
      models/                   the speech models, and library/ for recorded voices
      cache/PROJECT/SCENE/      everything that can be made again
    ROOT/                       your work: the config's root
      voices/NAME/              voices any project can use
      projects/PROJECT/         project.yaml, global/ and resources/
        scenes/SCENE/           scene.yaml, shots/, lines/, masks/, render/

An environment variable named for a setting, such as CUTAWAY_ROOT, wins over the file.
'''

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Optional

import yaml

from .identity import ENV_PREFIX, NAME, SLUG

#: setting: (default, what it holds)
KEYS: dict[str, tuple[str, str]] = {
    'root': ('', 'Your work: projects/ and voices/ are in here.'),
    'cache': ('cache', 'Everything that can be made again. A plain name is a folder beside this file.'),
    'models': ('models', 'The speech models, placed the same way.'),
    'voice_idle': ('10', 'Minutes the speech models stay loaded after the last line; 0 loads them for every job.'),
}


#: settings that hold a number, not a path
NUMBERS = {'voice_idle'}


class ConfigError(ValueError):
    pass


def home() -> Path:
    given = os.environ.get(f'{ENV_PREFIX}_HOME')
    if given:
        return Path(given).expanduser()
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA') or '~/AppData/Local').expanduser() / NAME
    if sys.platform == 'darwin':
        return Path('~/Library/Application Support').expanduser() / NAME
    return Path(os.environ.get('XDG_DATA_HOME') or '~/.local/share').expanduser() / SLUG


def path() -> Path:
    return home() / 'config.yaml'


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
    '''The setting as a full path, or None when it isn't set.'''
    value, source = lookup(key)
    if not value:
        return None
    p = Path(os.path.expandvars(value)).expanduser()
    if not p.is_absolute():
        if not KEYS[key][0]:
            raise ConfigError(f'{key} is {value!r} ({source}); it needs a full path')
        p = home() / p
    return p


def root() -> Path:
    p = get('root')
    if p is None:
        raise ConfigError(f'root is not set: {SLUG} config set root FOLDER')
    return p


def projects() -> Path:
    return root() / 'projects'


def shared_voices() -> Optional[Path]:
    p = get('root')
    return p / 'voices' if p else None


def cache() -> Path:
    return get('cache')


def voice_env(designer: str = 'qwen') -> Path:
    return home() / ('voice' if designer == 'qwen' else f'voice-{designer}')


def store(key: str, value: str) -> Path:
    '''Writes one setting, leaving the rest of the file as it is.'''
    known(key)
    read()
    p = path()
    text = p.read_text(encoding='utf-8') if p.is_file() else template()
    if value and not KEYS[key][0] and not value.startswith(('~', '$')):
        value = str(Path(value).absolute())
    line = f'{key}:' + (' ' + yaml.safe_dump(value, width=10**6, allow_unicode=True).splitlines()[0] if value else '')
    text, n = re.subn(rf'^{key}[ \t]*:.*$', lambda _: line, text, count=1, flags=re.M)
    if not n:
        text = text.rstrip('\n') + f'\n{line}\n'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return p
