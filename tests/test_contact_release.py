import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from contact_release import weights,dissolve,RATE

class TestContact(unittest.TestCase):
    def test_incoming(self):
        def incoming(n,m=None):
            return weights(20+n,20,1,20,20,movement=m)[1]
        self.assertAlmostEqual(incoming(0),1)
        self.assertLess(incoming(1,14),incoming(1,0))
        self.assertEqual(incoming(1,20),0)
        self.assertEqual(incoming(2),0)
        self.assertEqual(incoming(3,0),0)
    def test_exit(self):
        self.assertEqual(weights(24,20,20,50,21)[1],0)
        self.assertLess(weights(24,20,20,50,24,distance=6)[1],
                        weights(24,20,20,50,24,distance=30)[1])
        self.assertEqual(weights(24,20,20,50,24,distance=6),
                         weights(24,20,20,50,24,distance=12,scale=2))
        self.assertEqual(weights(44,20,20,50,44)[1],1)
        self.assertEqual(weights(46,20,20,50,35),weights(46,None,20,50,35))
        self.assertEqual(weights(24,20,20,50,24,hidden=True),(0.,0.))
        self.assertEqual(weights(22,20,20,50,22,fps=RATE/2)[1],weights(24,20,20,50,24)[1])
        with self.assertRaises(ValueError):weights(30,20,10,50,18)
    def test_transition(self):
        for a,b in ((30,30),(0,24),(24,30)):
            v=[dissolve(j,60,a,b) for j in range(59-a,61+b)]
            self.assertEqual(v[0],0.)
            self.assertEqual(v[-1],1.)
            self.assertEqual(v,sorted(v))
            for u,w in zip(v,reversed(v)):
                self.assertAlmostEqual(u+w,1.)
if __name__=='__main__':unittest.main()
