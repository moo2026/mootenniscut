"""Synthetic parity and routing checks for the optional C++ library."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from court_audio import FS, reduce_room
from denoise_backend import resolve
from tennis_denoise import clean5


class Routing(unittest.TestCase):
    def test_fallback_and_strict_mode(self):
        for kind in ('video', 'audio'):
            for path in ('', 'relative.so', str(Path(__file__).resolve())):
                with patch.dict(os.environ, MOOTENNISCUT_DSP=path):
                    self.assertIsNone(resolve('reference', kind))
                    self.assertIsNone(resolve('auto', kind))
                    with self.assertRaises(RuntimeError):
                        resolve('native', kind)
            with self.assertRaises(ValueError):
                resolve('typo', kind)

    def test_bypass(self):
        for n in (FS, 6*FS):
            x = np.zeros((n, 2), np.float32)
            y, report = reduce_room(x)
            self.assertFalse(report['applied'])
            np.testing.assert_array_equal(x, y)
            self.assertFalse(np.shares_memory(x, y))


@unittest.skipUnless(os.environ.get('MOOTENNISCUT_DSP'), 'Build denoise library first')
class Native(unittest.TestCase):
    def test_video(self):
        rng = np.random.default_rng(15)
        base = rng.integers(8, 245, (147, 189, 3))
        frames = [(base+rng.integers(-4, 5, base.shape)).astype('u1')[:, ::-1]
                  for _ in range(5)]
        frames[1][71:83, 93:109] = 255
        frames[-1] = np.zeros_like(frames[0])
        original = np.stack(frames)
        for buf, ball in [(frames, (103, 77)), ([None, None]+frames[2:], (0, 0)),
                          ([None, None, frames[2], None, None], None)]:
            ref, auto = {}, {}
            a = clean5(buf, ball, (1, 2, 3), ref, backend='reference')
            b = clean5(buf, ball, (1, 2, 3), auto)
            self.assertEqual(auto.pop('backend'), 'native')
            self.assertEqual(ref.pop('backend'), 'reference')
            self.assertEqual(auto, ref)
            self.assertIs(b[0], frames[2])
            for k in (1, 2, 3):
                np.testing.assert_allclose(a[k], b[k], rtol=0, atol=1)
                if ball:
                    np.testing.assert_array_equal(b[k][ball[::-1]], frames[2][ball[::-1]])
        np.testing.assert_array_equal(frames, original)

    @unittest.skipUnless(sys.platform == 'darwin', 'Accelerate requires macOS')
    def test_audio(self):
        t = np.arange(6*FS+173)/FS
        x = np.column_stack([.016*np.sin(2*np.pi*f*t) for f in (105, 132)])
        x[::17011] += [.46, -.13]
        for a, hops in ((x[:, ::-1], 64), (x[:, :1].astype('f'), 129)):
            original = a.copy()
            y, ref = reduce_room(a, .83, hops, backend='reference')
            z, auto = reduce_room(a, .83, hops)
            self.assertTrue(auto['applied'])
            self.assertEqual(auto.pop('backend'), 'native')
            self.assertEqual(ref.pop('backend'), 'reference')
            self.assertEqual(auto, ref)
            self.assertEqual(z.dtype, a.dtype)
            np.testing.assert_array_equal(a, original)
            np.testing.assert_allclose(z, y, atol=2e-6, rtol=0)
