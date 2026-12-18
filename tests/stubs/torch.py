'''Just enough of torch for voice_worker.py.'''

import os

import numpy as np

float32, float16, bfloat16 = 'float32', 'float16', 'bfloat16'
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
    is_available = staticmethod(lambda: 'STUB_SMALL_GPU' in os.environ)
    manual_seed_all = staticmethod(manual_seed)
    empty_cache = staticmethod(lambda: None)
    max_memory_allocated = staticmethod(lambda: 0)

    class OutOfMemoryError(RuntimeError):
        pass


class nn:
    class functional:
        normalize = staticmethod(lambda x, dim=0: (x / np.linalg.norm(x)).view(Tensor))
