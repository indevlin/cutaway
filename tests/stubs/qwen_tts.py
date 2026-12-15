'''Stands in for the speech model with the same calls. A voice is a pitch; seeds below 1000
stray from it when the text asks for that.'''

import json
import os
import wave
from types import SimpleNamespace

import numpy as np
import torch

RATE = 24000


def tone(pitch, seconds):
    return 0.3 * np.sin(2 * np.pi * pitch * np.arange(int(seconds * RATE)) / RATE)


def pitch_of(audio):
    if isinstance(audio, str):
        with wave.open(audio) as w:
            x, rate = np.frombuffer(w.readframes(w.getnframes()), '<i2'), w.getframerate()
    else:
        x, rate = audio
    f = np.abs(np.fft.rfft(x))
    return np.argmax(f) * rate / len(x)


class Qwen3TTSModel:
    def __init__(self, name):
        self.name = name

    @classmethod
    def from_pretrained(cls, name, *, device_map, dtype, attn_implementation):
        assert name.startswith('Qwen/Qwen3-TTS-12Hz-') and (device_map, dtype, attn_implementation) == ('cpu', 'float32', 'sdpa')
        if os.environ.get('STUB_LOG'):
            with open(os.environ['STUB_LOG'], 'a') as f:
                f.write(json.dumps(name) + '\n')
        return cls(name)

    def generate_voice_design(self, text, instruct, language=None, non_streaming_mode=True, **kwargs):
        assert 'VoiceDesign' in self.name
        return [tone(150 + len(instruct) % 100, max(3.5, len(text) / 15))], RATE

    def create_voice_clone_prompt(self, ref_audio, ref_text=None, x_vector_only_mode=False):
        assert 'Base' in self.name and (ref_text or x_vector_only_mode)
        p = pitch_of(ref_audio)
        a = (p - 100) / 200
        return [SimpleNamespace(ref_spk_embedding=torch.tensor([np.cos(a), np.sin(a)]), pitch=p)]

    def generate_voice_clone(self, text, language=None, ref_audio=None, ref_text=None, x_vector_only_mode=False, voice_clone_prompt=None, non_streaming_mode=False, **kwargs):
        p = voice_clone_prompt[0].pitch
        if 'stray' in text and torch.seeds[-1] < 1000:
            p += 300
        return [tone(p, max(0.6, len(text) / 15))], RATE
