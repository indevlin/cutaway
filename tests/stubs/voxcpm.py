'''Stands in for VoxCPM2. A voice is a pitch, set by the description and the seed.'''

import json
import os
from types import SimpleNamespace

import torch
from qwen_tts import RATE, tone


class VoxCPM:
    tts_model = SimpleNamespace(sample_rate=RATE)

    @classmethod
    def from_pretrained(cls, name, *, load_denoiser, optimize, device):
        assert (name, load_denoiser, optimize) == ('openbmb/VoxCPM2', False, False)
        with open(os.environ['STUB_LOG'], 'a') as f:
            f.write(json.dumps(f'{name} {device}') + '\n')
        if device == 'cuda':
            raise torch.cuda.OutOfMemoryError
        return cls()

    def generate(self, *, text, cfg_value, inference_timesteps):
        about, words = text[1:].split(')', 1)
        assert text[0] == '(' and '(' not in about
        return tone(150 + len(about) % 50 + torch.seeds[-1] % 1000 * 4, max(3.5, len(words) / 15))
