"""Synthetic-only regression tests for temporal filtering and moving balls."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import numpy as np
from tennis_denoise import clean5, dft_size


class TestDenoise(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(9)
        base = np.full((200, 400, 3), 52, dtype='f')
        base[20:60, 110:220] += 53
        base[150:154, :] = 215
        base[16:111, 255:258] = 214
        self.seq = []
        for t in range(5):
            img = (base + rng.normal(0, 3.3, base.shape)).round().clip(0, 255).astype('u1')
            x = 112 + t*22
            img[94:101, x-3:x+4] = [1, 249, 206]
            self.seq.append(img)

    def test_moving_ball_and_court(self):
        before = np.array(self.seq)
        results = clean5(self.seq, (156, 97), (1, 2, 3))
        self.assertTrue(np.array_equal(before, self.seq))
        self.assertIn(0, results)
        variances = [im[15:140, 6:90].astype(float).std() for im in results.values()]
        self.assertTrue(all(a>b for a,b in zip(variances,variances[1:])),variances)
        for im in results.values():
            self.assertTrue(np.array_equal(im[93:102,152:161],before[2,93:102,152:161]))
            self.assertLess(int(im[97,134,1]),75)
            self.assertGreater(float(im[151:153].mean()),210)

    def test_identity_registration(self):
        report = {}
        clean5([self.seq[2]]*5, debug=report)
        for x,y,score in report['shifts']:
            self.assertLess(abs(x)+abs(y),.1)
        for n in (1460, 1080, 1328, 513, 3840, 719):
            self.assertEqual(dft_size(n)%2,0)

    def test_ends_and_cut(self):
        frame = self.seq[2]
        report = {}
        out = clean5([None,None,frame,None,None], (399.9,199.9),debug=report)
        self.assertEqual(report['shifts'],[])
        self.assertTrue(np.array_equal(out[2][-1,-1],frame[-1,-1]))
        self.assertEqual(out[2].dtype,np.uint8)
        with self.assertRaises(ValueError):
            clean5([None]*5)
        with self.assertRaises(ValueError):
            clean5(self.seq, (-3,54))
        with self.assertRaises(ValueError):
            clean5([None,None,frame,frame[:90],None])

if __name__ == '__main__':
    unittest.main()
