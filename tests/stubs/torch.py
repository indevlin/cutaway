'''Just enough of torch for voice_worker.py.'''

import numpy as np

float32, bfloat16 = 'float32', 'bfloat16'
seeds = []


class Tensor(np.ndarray):
    def float(self):
        return self

    def flatten(self):
        return self.ravel().view(Tensor)


def tensor(x):
    return np.asarray(x, dtype=float).view(Tensor)


def manual_seed(n):
    seeds.append(n)


def dot(a, b):
    return np.dot(a, b)


class cuda:
    is_available = staticmethod(lambda: False)


class nn:
    class functional:
        normalize = staticmethod(lambda x, dim=0: (x / np.linalg.norm(x)).view(Tensor))
