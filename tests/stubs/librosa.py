import wave

import numpy as np


def load(path, *, sr, mono):
    with wave.open(path) as w:
        x, rate = np.frombuffer(w.readframes(w.getnframes()), '<i2') / 32768, w.getframerate()
    return x[:: rate // sr], sr
