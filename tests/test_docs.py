'''The documentation's commands are real, and the walkthrough's files work.'''

import re
import shlex
from pathlib import Path

import cv2
import numpy as np
import pytest
import yaml

from cutaway import config
from cutaway.cli import main, parser
from cutaway.model import load

ROOT = Path(__file__).resolve().parent.parent
PAGES = [ROOT / 'README.md', *sorted((ROOT / 'docs').glob('*.md'))]
WORKFLOW = (ROOT / 'docs' / 'workflow.md').read_text(encoding='utf-8')


def blocks(text, kind):
    return re.findall(rf'^```{kind}\n(.*?)^```', text, re.M | re.S)


def commands(text):
    for block in blocks(text, 'sh'):
        for line in block.splitlines():
            if line.startswith('cutaway '):
                yield shlex.split(line, comments=True)[1:]


@pytest.mark.parametrize('page', PAGES, ids=lambda p: p.name)
def test_every_command_parses(page):
    for words in commands(page.read_text(encoding='utf-8')):
        try:
            parser().parse_args(words)
        except SystemExit:
            pytest.fail(f'{page.name}: cutaway {shlex.join(words)}')


@pytest.mark.parametrize('page', PAGES, ids=lambda p: p.name)
def test_every_link_leads_somewhere(page):
    for link in re.findall(r'\]\(([^)#:]+)(?:#[^)]*)?\)', page.read_text(encoding='utf-8')):
        assert (page.parent / link).exists(), link


def test_the_walkthrough(speech_model, tmp_path, monkeypatch, capsys):
    config.store('root', str(tmp_path / 'films'))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('HOME', str(tmp_path))
    project_yaml, voice, scene_yaml = blocks(WORKFLOW, 'yaml')
    assert main(['new', 'dockside/ds0001', 'The night shift']) == 0
    project = tmp_path / 'films' / 'projects' / 'dockside'
    monkeypatch.chdir(project)
    (project / 'project.yaml').write_text(project_yaml + 'size: [320, 180]\nfps: 10\n')
    for who in ('hana', 'otto'):
        (project / 'global' / 'voices' / who).mkdir()
        (project / 'global' / 'voices' / who / 'voice.yaml').write_text(voice)
        for mood in yaml.safe_load(voice)['moods']:
            assert main(['voice', 'audition', who, mood, '--count', '3']) == 0 and main(['voice', 'keep', who, mood, '3']) == 0
    scene = project / 'scenes' / 'ds0001'
    for n, name in enumerate(('both', 'hana_front', 'hana_side', 'otto_front', 'desk')):
        cv2.imwrite(str(scene / 'shots' / f'{name}.png'), np.full((360, 640, 3), 40 + 30 * n, np.uint8))
    (scene / 'scene.yaml').write_text(scene_yaml)
    for words in (['check', 'ds0001'], ['plan', 'ds0001'], ['board', 'ds0001', '--no-open'], ['speak', 'ds0001'], ['render', 'ds0001', '--jobs', '1']):
        code = main(words)
        out = ''.join(capsys.readouterr())
        assert code == 0 or words[0] == 'check', out
    assert 'no speech' not in out
    render = scene / 'render'
    assert all((render / name).is_file() for name in ('ds0001.mp4', 'ds0001.transcript.md', 'captions/ds0001.srt'))
    for words in commands(WORKFLOW):
        if words[:2] == ['card', 'show'] and words[-1] == '~/ds0001-thumb.jpg' or words[0] == 'still':
            words = [w.replace('~', str(tmp_path)) for w in words]
            assert main(words) == 0
    assert (tmp_path / 'ds0001-thumb.jpg').is_file() and (tmp_path / 'ds0001-still.jpg').is_file()
    assert main(['template', 'save', 'ds0001']) == 0 and main(['new', 'ds0002', 'Low tide']) == 0
    assert load(project / 'scenes' / 'ds0002').number == 2


def test_the_wiki_gets_every_page(tmp_path):
    import subprocess
    import sys

    subprocess.run([sys.executable, ROOT / 'scripts' / 'sync_wiki.py', ROOT, tmp_path], check=True)
    home, side = ((tmp_path / f'{n}.md').read_text(encoding='utf-8') for n in ('Home', '_Sidebar'))
    assert 'https://raw.githubusercontent.com/indevlin/' in home and '](Getting-started)' in home and '[Release notes](Release-Notes)' in side
    assert len(list(tmp_path.glob('*.md'))) == len(list((ROOT / 'docs').glob('*.md'))) + 3


def test_every_command_and_option_is_documented():
    import argparse

    text = '\n'.join(p.read_text(encoding='utf-8') for p in PAGES)

    def walk(ap, path=()):
        yield path, [s for a in ap._actions for s in a.option_strings if s.startswith('--') and s not in ('--help', '--version')]
        for a in ap._actions:
            if isinstance(a, argparse._SubParsersAction):
                for name, sub in a.choices.items():
                    yield from walk(sub, (*path, name))

    missing = []
    for path, options in walk(parser()):
        if path and ' '.join(path) not in text:
            missing.append(' '.join(path))
        missing += [f'{" ".join(path)} {o}'.strip() for o in options if o not in text]
    assert missing == []
