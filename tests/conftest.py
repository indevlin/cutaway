import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'src'))


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    '''A config file of the test's own.'''
    for key in ('PROJECTS', 'SHOTS', 'BUILD', 'DIST', 'VOICE_ENV', 'MODELS'):
        monkeypatch.delenv(f'CUTAWAY_{key}', raising=False)
    monkeypatch.setenv('CUTAWAY_CONFIG', str(tmp_path / 'config.yaml'))
    return tmp_path / 'config.yaml'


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
    '''studio(scenes, views='', series='') -> Episode, with pictures wide, ada and bob.'''
    from cutaway.model import load

    shots = tmp_path / 'shots'
    shots.mkdir()
    for n, name in enumerate(('wide', 'ada', 'bob')):
        im = np.zeros((360, 640, 3), np.uint8)
        im[:] = (60 + 40 * n, 70, 120 - 30 * n)
        for x in range(0, 640, 32):
            cv2.line(im, (x, 0), (x, 360), (90, 100, 110), 1)
        cv2.circle(im, (320, 170), 60, (230, 235, 240), -1)
        cv2.rectangle(im, (250, 230), (390, 359), (40, 160, 60), -1)
        cv2.imwrite(str(shots / f'{name}_shot.png'), im)

    def build(scenes, views='', series=''):
        root = tmp_path / 'show'
        (root / 'ep1').mkdir(parents=True, exist_ok=True)
        (root / 'series.yaml').write_text(
            f'shots: ../shots\nsize: [320, 180]\nfps: 10\nfonts: {{captions: {font}}}\n'
            "cast:\n  ada: {name: Ada, color: '#f2a6ff'}\n  bob: {name: Bob, face: hidden}\n"
            'credit: {text: ["Made by {title}"]}\n' + series, encoding='utf-8')
        (root / 'ep1' / 'episode.yaml').write_text(
            'title: Test\nnumber: 3\nviews:\n  wide: {shot: wide, who: [ada, bob]}\n  ada: {shot: ada, who: ada, zoom: 1.5}\n'
            '  ada2: {shot: ada_shot, who: ada, zoom: 2}\n  bob: {shot: bob, who: bob, zoom: 1.5}\n  table: {shot: wide, focus: [50, 90], zoom: 3}\n'
            f'{views}scenes:\n{scenes}', encoding='utf-8')
        return load(root / 'ep1')

    return build


@pytest.fixture
def speech_model(tmp_path, monkeypatch):
    '''A voice environment whose model is the one in stubs/.'''
    from cutaway import config

    py = tmp_path / 'voice-env' / 'bin' / 'python'
    py.parent.mkdir(parents=True)
    py.write_text(f'#!/bin/sh\nPYTHONPATH={HERE / "stubs"} exec {sys.executable} "$@"\n')
    py.chmod(0o755)
    config.store('voice_env', str(tmp_path / 'voice-env'))
    log = tmp_path / 'models.log'
    monkeypatch.setenv('STUB_LOG', str(log))
    return log
