'''Stands in for Chatterbox. A voice is the reference clip's pitch; acting raises it.'''

import json
import os
from types import SimpleNamespace

import numpy as np
import torch
from qwen_tts import RATE, pitch_of, tone


class Model:
    name = ''
    sr = RATE

    def __init__(self, device):
        self.ve = SimpleNamespace(embeds_from_wavs=lambda wavs, sample_rate: np.array([self.embed(pitch_of((wavs[0], sample_rate)))]))
        with open(os.environ['STUB_LOG'], 'a') as f:
            f.write(json.dumps(f'{self.name} {device}') + '\n')

    @classmethod
    def from_pretrained(cls, device):
        return cls(device)

    @staticmethod
    def embed(p):
        a = (p - 100) / 200
        return [np.cos(a), np.sin(a)]

    def generate(self, text, audio_prompt_path=None, exaggeration=0.5, cfg_weight=0.5, **kw):
        assert 0.25 <= exaggeration <= 2 and cfg_weight in (0.3, 0.5)
        p = pitch_of(audio_prompt_path) + (exaggeration - 0.5) * 10
        return torch.from_numpy(tone(p, max(0.6, len(text) / 15))[None, :])
