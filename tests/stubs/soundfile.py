import wave
from types import SimpleNamespace

import numpy as np


def write(path, x, rate):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.asarray(x) * 32767).astype('<i2').tobytes())


def info(path):
    with wave.open(path) as w:
        return SimpleNamespace(duration=w.getnframes() / w.getframerate())
