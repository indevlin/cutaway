import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'src'), *(str(HERE.parent / 'vendor' / kit / 'src') for kit in ('indevlin-appkit', 'indevlin-conduits'))]


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    '''A config file of the test's own.'''
    for key in ('ROOT', 'CACHE', 'MODELS'):
        monkeypatch.delenv(f'CUTAWAY_{key}', raising=False)
    monkeypatch.setenv('CUTAWAY_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CUTAWAY_VOICE_IDLE', '0')
    return tmp_path / 'home' / 'config.yaml'


@pytest.fixture(scope='session')
def font():
    for name in ('DejaVuSans.ttf', 'LiberationSans-Regular.ttf', 'NotoSans-Regular.ttf', 'Arial.ttf'):
        for root in ('/usr/share/fonts', os.path.expanduser('~/.fonts'), os.path.expanduser('~/.local/share/fonts'), '/usr/local/share/fonts'):
            hit = next(Path(root).rglob(name), None) if Path(root).is_dir() else None
            if hit:
                return hit
    pytest.skip('no plain font installed')


@pytest.fixture
def studio(tmp_path, font, monkeypatch):
    '''studio(parts, views='', project='') -> Scene, with pictures wide, ada and bob.'''
    from cutaway.model import load

    root = tmp_path / 'work' / 'projects' / 'show'
    ep1 = root / 'scenes' / 'ep1'
    shots = ep1 / 'shots'
    shots.mkdir(parents=True)
    for n, name in enumerate(('wide', 'ada', 'bob')):
        im = np.zeros((360, 640, 3), np.uint8)
        im[:] = (60 + 40 * n, 70, 120 - 30 * n)
        for x in range(0, 640, 32):
            cv2.line(im, (x, 0), (x, 360), (90, 100, 110), 1)
        cv2.circle(im, (320, 170), 60, (230, 235, 240), -1)
        cv2.rectangle(im, (250, 230), (390, 359), (40, 160, 60), -1)
        cv2.imwrite(str(shots / f'{name}_shot.png'), im)

    def build(parts, views='', project=''):
        (root / 'project.yaml').write_text(
            f'name: The show\nsize: [320, 180]\nfps: 10\nfonts: {{captions: {font}}}\n'
            "cast:\n  ada: {name: Ada, color: '#f2a6ff'}\n  bob: {name: Bob, face: hidden}\n"
            + (project if 'cards:' in project else 'cards: {title: {style: plain, for: 1}, credit: {style: credits, text: ["Made by {title}"]}}\n' + project), encoding='utf-8')
        (ep1 / 'scene.yaml').write_text(
            'title: Test\nnumber: 3\nviews:\n  wide: {shot: wide, who: [ada, bob]}\n  ada: {shot: ada, who: ada, zoom: 1.5}\n'
            '  ada2: {shot: ada_shot, who: ada, zoom: 2}\n  bob: {shot: bob, who: bob, zoom: 1.5}\n  table: {shot: wide, focus: [50, 90], zoom: 3}\n'
            f'{views}parts:\n{parts}', encoding='utf-8')
        return load(ep1)

    return build


@pytest.fixture(scope='session')
def stub_python(tmp_path_factory):
    '''Windows: one environment for the stubs, as a shell script can't stand in for python.exe.'''
    import subprocess

    env = tmp_path_factory.mktemp('stub-env')
    subprocess.run([sys.executable, '-m', 'venv', '--system-site-packages', '--without-pip', str(env)], check=True)
    site = next(env.glob('Lib/site-packages'))
    (site / 'stubs.pth').write_text(str(HERE / 'stubs') + '\n', encoding='utf-8')
    return env / 'Scripts' / 'python.exe'


@pytest.fixture
def speech_model(tmp_path, monkeypatch, request):
    '''Voice environments whose models are the ones in stubs/.'''
    if os.name == 'nt':
        from cutaway import voices

        py = request.getfixturevalue('stub_python')
        monkeypatch.setattr(voices, 'voice_python', lambda designer='qwen': py)
    for name in ('voice', 'voice-voxcpm', 'voice-chatterbox') if os.name != 'nt' else ():
        py = tmp_path / 'home' / name / 'bin' / 'python'
        py.parent.mkdir(parents=True)
        py.write_text(f'#!/bin/sh\nPYTHONPATH={HERE / "stubs"} exec {sys.executable} "$@"\n')
        py.chmod(0o755)
    log = tmp_path / 'models.log'
    monkeypatch.setenv('STUB_LOG', str(log))
    return log


@pytest.fixture
def library(tmp_path):
    '''Recordings to cast from: six donated voices, and four speakers with accents.'''
    from cutaway import sound

    top = tmp_path / 'home' / 'models' / 'library'
    for n, name in enumerate(('0a67', '1410', '1dd0', '2181', '245e', '29da')):
        (top / 'voice-donations').mkdir(parents=True, exist_ok=True)
        sound.save(top / 'voice-donations' / f'{name}.wav', 0.3 * sound.sine(100 + 25 * n, 4))
    for name, hz in (('p308', 210), ('p315', 115), ('p248', 190), ('p225', 220)):
        (top / 'vctk').mkdir(parents=True, exist_ok=True)
        for end, pitch in (('', hz / 1.5), ('_enhanced', hz)):
            sound.save(top / 'vctk' / f'{name}_023{end}.wav', 0.3 * sound.sine(pitch, 4))
    return top
