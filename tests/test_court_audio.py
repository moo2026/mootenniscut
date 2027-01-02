"""Synthetic regression. No recordings, user paths or external processes."""
import sys, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from court_audio import FS, reduce_room, compare


class CourtAudio(unittest.TestCase):
    def setUp(self):
        self.n = 8*FS + 173
        t = np.arange(self.n)/FS
        self.rng = np.random.default_rng(195)
        self.clean = self.rng.normal(0,.0007,(self.n,2)).astype('f')
        self.events = [int(t*FS) for t in (1.23, 2.75, 5.76, 6.61)]
        for i,k in enumerate(self.events):
            self.clean[k:k+1900] += (self.rng.normal(0,.12,1900) *
              np.exp(-np.arange(1900)/360))[:,None] * ([.3,1] if i%2 else [1,.3])
        self.room = self.clean + (.022*np.sin(2*np.pi*137*t) +
                                  .01*np.sin(2*np.pi*141*t))[:,None].astype('f')

    def test_bypass(self):
        intermittent = self.clean.copy()
        intermittent[:FS] = self.room[:FS]
        for x in [self.clean, self.room[:FS], np.zeros_like(self.clean), intermittent]:
            y, r = reduce_room(x)
            self.assertFalse(r['applied'])
            np.testing.assert_array_equal(x,y)
        np.testing.assert_array_equal(reduce_room(self.room,0)[0],self.room)

    def test_detection_stereo_and_splices(self):
        x = self.room.copy()
        y, r = reduce_room(x,block_hops=129)
        self.assertTrue(r['applied'])
        self.assertIn(137,[p['hz'] for p in r['peaks']])
        np.testing.assert_array_equal(x,self.room)
        np.testing.assert_allclose(y, reduce_room(x)[0], atol=2e-6, rtol=0)
        a = compare(x, y, self.events)
        self.assertLess(a['low_db'],-8)
        self.assertLess(a['peak_delta_p95_abs_db'],1.1)
        self.assertEqual(a['flips'],0)
        # Removing a centered tone should recover the actual source separation.
        truth = compare(self.clean, y, self.events)
        self.assertLess(truth['pan_delta_max_abs_db'],1.5)
        self.assertLess(a['attack_pan_delta_max_abs_db'],.25)
        self.assertEqual(a['attack_flips'],0)
        self.assertGreater(compare(self.clean,self.room,self.events)['pan_delta_max_abs_db'],
                           truth['pan_delta_max_abs_db'])
        self.assertGreater(compare(self.clean,self.clean[:,::-1],self.events)['attack_flips'],0)
        for k in self.events:
            sl = slice(k-35,k+400)
            self.assertEqual(np.argmax(abs(x[sl])),np.argmax(abs(y[sl])))

    def test_low_meter_filters_time_not_channels(self):
        t = np.arange(2*FS) / FS
        hi = .05*np.sin(2*np.pi*2600*t)
        lo = .01*np.sin(2*np.pi*131*t)
        for channels in (1,2):
            x = np.tile((hi+lo)[:,None],(1,channels))
            y = np.tile((hi+.1*lo)[:,None],(1,channels))
            result = compare(x,y)
            self.assertAlmostEqual(result['low_db'],-20,delta=.25)
            self.assertGreater(result['quiet_db'],-.3)

    def test_mono_and_silence(self):
        x = self.room[:,:1]
        y, r = reduce_room(x)
        self.assertEqual(y.shape,x.shape)
        self.assertTrue(np.isfinite(y).all())
        self.assertIsNone(compare(x*0,y*0)['quiet_db'])
        with self.assertRaises(ValueError):
            reduce_room(self.room.astype('i2'))
        with self.assertRaises(ValueError):
            compare(x,y[:-1])


if __name__ == '__main__':
    unittest.main()
