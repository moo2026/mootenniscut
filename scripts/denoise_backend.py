"""Optional C++ backend. Only load a library explicitly selected by the operator."""
import ctypes as ct
from functools import lru_cache
import os
from pathlib import Path

import numpy as np

P, I = ct.c_void_p, ct.c_int


@lru_cache(maxsize=4)
def _load(path, kind):
    if not path or not Path(path).is_absolute() or not Path(path).is_file():
        raise OSError('Set MOOTENNISCUT_DSP to a trusted absolute library path')
    lib = ct.CDLL(path)
    lib.mt_dsp_version.argtypes = []
    lib.mt_dsp_version.restype = I
    if lib.mt_dsp_version() != 1:
        raise OSError('Unsupported denoise ABI')
    if kind == 'video':
        lib.accumulate5.argtypes = [I] + [P]*7
        lib.finish.argtypes = [I] + [P]*9
        lib.accumulate5.restype = lib.finish.restype = None
    else:
        for fn in (lib.analyse_bins, lib.reconstruct):
            fn.argtypes = [I, I, P, P, P, P]
            fn.restype = I
        lib.make_gain.argtypes = [I, P, P, P, P, ct.c_float, P]
        lib.make_gain.restype = I
    return lib


def resolve(backend, kind):
    if backend not in ('auto', 'reference', 'native') or kind not in ('video', 'audio'):
        raise ValueError('Choose auto, native or reference and video or audio')
    path = os.environ.get('MOOTENNISCUT_DSP')
    if backend == 'reference' or (backend == 'auto' and not path):
        return None
    try:
        return _load(path, kind)
    except (OSError, AttributeError, ValueError) as exc:
        if backend == 'native':
            raise RuntimeError(f'Native {kind} unavailable: {exc}') from exc
        return None


def ptr(a):
    if a is None:
        return None
    if not a.flags.c_contiguous or not a.flags.aligned or a.dtype not in (np.uint8, np.float32):
        raise ValueError('Expected aligned packed uint8 or float32')
    return a.ctypes.data


def slots(arrays):
    if len(arrays) != 4:
        raise ValueError('Expected four neighbour slots')
    return (P*4)(*(ptr(a) for a in arrays))
