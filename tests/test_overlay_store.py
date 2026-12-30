import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
try:
    import overlay_store as store
    from overlay import frames
except ModuleNotFoundError as exc:
    if exc.name != 'PIL':
        raise
    store = None


@unittest.skipIf(store is None, 'Optional Pillow')
class Placement(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((ROOT/'examples/overlay.json').read_text(encoding='utf-8'))

    def test_reconstruct(self):
        from PIL import Image
        plan = self.plan
        for cases in (plan, dict(plan,speed=None,shots=[
                {'kind':'normal','points':[[0,0,0],[1,0,.1],[2,.1,.1],[8,.7,.8],[9,1,1]]},
                {'kind':'highlight','points':[[10,1,.8],[11,.9,.9],[89,1,.9]]}])):
            layers = {}
            for lane,offset,item,lines in store.pieces(cases):
                box = store.bounds(item,lines)
                for i,frame in enumerate(frames(item,lines)):
                    layers.setdefault(offset+i,[]).append((lane,frame.crop(box),box))
            for i,expect in enumerate(frames(cases)):
                pic = Image.new('RGBA',expect.size)
                for lane,image,box in sorted(layers.get(i,[]),key=lambda x:x[0]):
                    pic.alpha_composite(image,dest=box[:2])
                # RGB under zero alpha is undefined. Compare alpha and visible colors.
                self.assertTrue(pic.convert('RGBa').tobytes()==expect.convert('RGBa').tobytes(),i)

    def test_move_does_not_change_pixels(self):
        before = list(store.pieces(self.plan))
        self.plan['frames'] += 30
        for shot in self.plan['shots']:
            for pt in shot['points']:
                pt[0] += 30
        for attr in ('in','out'):
            self.plan['speed'][attr] += 30
        after = list(store.pieces(self.plan))
        for a,b in zip(before,after,strict=True):
            self.assertEqual(a[2:],b[2:])
            self.assertEqual(a[1]+30,b[1])

    def test_v09_profile(self):
        o = store.overlay
        plan = dict(self.plan,width=3240,height=2280,speed=None)
        self.assertEqual(o.timing(plan),(14,30,4,8))
        self.assertEqual(o.timing(dict(plan,fps='30')),(7,15,2,4))
        self.assertEqual(o.timing(dict(plan,fps='120')),(28,60,8,16))
        for kind,count,width in [('normal',14,9.6),('highlight',30,16)]:
            shot = dict(kind=kind,points=[[t,.1+t/100,.4] for t in range(40)])
            plan['shots'] = [shot]
            seq = list(o.trail_frames(plan))
            self.assertEqual(len(seq[39]),count)
            self.assertAlmostEqual(seq[39][-1][4]*o.WIDTH_SCALE,width)
            self.assertAlmostEqual(seq[2][-1][5],114)
            self.assertAlmostEqual(seq[4][-1][5],228)
            self.assertAlmostEqual(seq[43][-1][5],114*(1-4/count))
            self.assertTrue(seq[46])
            self.assertFalse(seq[47])

    def test_gap_fades_without_a_bridge(self):
        o = store.overlay
        points = [[t,.1+t*.01,.5] for t in range(10)]
        points.extend([[t,.8+t*.005,.5] for t in range(11,18)])
        plan = dict(self.plan,speed=None,shots=[dict(kind='normal',points=points)])
        seq = list(o.trail_frames(plan))
        self.assertTrue(seq[10] and seq[11])
        self.assertLess(seq[10][-1][-1],seq[9][-1][-1])
        self.assertTrue(all(abs(c[2]-c[0])<10 for frame in seq for c in frame))
        report = o.trail_report(plan)
        self.assertEqual(report['gaps'],[[0,10,11]])
        self.assertEqual(report['single_frame_gaps'],1)
        self.assertFalse(report['review_drop_frames'])
        self.assertEqual(len(list(store.pieces(plan))),1)
        pic = list(frames(plan))[13].getchannel('A')
        self.assertFalse(pic.crop((170,0,480,360)).getbbox())

    def test_mask_at_overlap_and_crop_end(self):
        o = store.overlay
        pts = [[t,.2+.01*t,.4] for t in range(38)]
        plan = dict(self.plan,speed=None,shots=[dict(kind='highlight',points=pts)],
                    hide_trails=[[12,15],[41,50]])
        seq = list(o.trail_frames(plan))
        self.assertFalse(any(seq[12:16]))
        self.assertTrue(seq[16])
        self.assertFalse(any(seq[41:]))
        restored = [[] for _ in seq]
        for lane,t,part,lines in store.pieces(plan):
            restored[t:t+part['frames']] = o.trail_frames(part,lines)
        self.assertEqual(seq,restored)
        with self.assertRaises(ValueError):
            o.validate(dict(plan,hide_trails=[[12,15],[14,16]]))

    def test_joint_does_not_brighten(self):
        from PIL import Image
        c = (30.1,40.1,52.7,42.4,5,120)
        def render(commands):
            pic = Image.new('RGBA',(96,96))
            store.overlay.paint(pic,commands)
            self.assertTrue(pic.getbbox())
            return pic.tobytes()
        self.assertEqual(render([c]),render([c,c,c]))

    def test_no_visible_points(self):
        self.assertEqual(list(store.pieces(dict(self.plan, speed=None,shots=[]))),[])
