"""Run with RALLY_TEST_LIB pointing to the optional local trail library for parity."""
import json
import os
import random
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import render
import timeline
import frame_stats
import edit


class Direct(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((ROOT/'examples/match.json').read_text(encoding='utf-8'))
        self.points = self.plan['rallies']

    def test_roles(self):
        self.points[1].update(featured=['Blue'],winners=['Blue'])
        for mode,player,n in [('player','Blue',1),('featured','Blue',2),
                              ('highlights',None,2),('full',None,2)]:
            shots = render.cuts(self.plan,ROOT,mode,player)[4]
            self.assertEqual([s['id'] for s in shots],['P01','P03'][:n])
            self.assertEqual(len(edit.build(self.plan,ROOT,mode,player,True)
                                 .findall('.//asset-clip')),n)

    def test_only_reviewed_edges(self):
        self.points[2]['dissolve_from'] = {'P02':12}
        self.assertEqual(render.cuts(self.plan,ROOT)[4][-1]['end'],360)
        self.points[2]['dissolve_from']['P01'] = 19
        shots, chapters = render.cuts(self.plan,ROOT)[4:]
        self.assertEqual(shots[1]['start'],161)
        self.assertEqual(chapters,[(0,'P01'),(170,'Tiebreak')])
        self.points[2]['dissolve_from']['P01'] = 180
        with self.assertRaises(ValueError):
            render.cuts(self.plan,ROOT)

    def test_continuation_and_timecode(self):
        self.plan['sources']['B'] = dict(file='second.mp4',frames=45)
        self.plan['sources']['A']['start_frame'] = 900000
        self.points[0]['parts'].append({'src':'B','in':0,'out':31})
        self.points[2]['dissolve_from'] = {'P01':10}
        rows=render.cuts(self.plan,ROOT)[4]
        self.assertEqual([(x['first'],x['start'],x['end']) for x in rows],
                         [(30,0,180),(0,180,211),(270,201,381)])

    def test_render_rejects_wrong_timing(self):
        info=dict(width=640,height=360,fps='60000/1001',frames=480,pix_fmt='yuv420p',
                  fields='progressive',color_range='tv',audio_start='0.1',video_start='0')
        _,fps,w,h,shots,_=render.cuts(self.plan,ROOT)
        with patch.object(timeline,'probe',return_value=info), self.assertRaises(ValueError):
            render.verify_inputs(shots,fps,w,h)

    def test_interruption_leaves_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'cut.mp4'
            with patch.object(render, 'verify_inputs'), patch.object(render, 'mix'), \
                 patch.object(render.sp, 'Popen'), patch.object(render, 'picture', side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    render.render(ROOT/'examples/match.json', target)
            self.assertEqual(list(target.parent.iterdir()), [])

    def test_camera_and_clock(self):
        frame=np.arange(96*54*3//2,dtype='uint8')
        same=render.transform(frame,0,1,1.,96,54)
        self.assertTrue(np.array_equal(same,frame))
        cropped=render.transform(frame,-1,1,2.,96,54)
        self.assertTrue(np.array_equal(cropped,render.transform(frame,.25,.75,2.,96,54)))
        self.assertFalse(np.array_equal(frame,cropped))
        self.assertEqual(render.samples(60000,Fraction(60000,1001)),48048000)

    def test_scan_and_dark_native_parity(self):
        rng=random.Random(601)
        for i in range(30):
            a,b=rng.randbytes(5184),rng.randbytes(5184)
            block=bytes([i])*4608+bytes([64-i])*4608
            self.assertEqual(frame_stats.motion(a,b),sum(abs(x-y) for x,y in zip(a,b)))
            self.assertEqual(frame_stats.dark(block),i<24)
        for i in (31,32,33):
            self.assertEqual(frame_stats.dark(bytes([i])*9216),i<32)

    @unittest.skipUnless(os.environ.get('RALLY_TEST_LIB'),'Optional local rasterizer')
    def test_native_mask(self):
        import overlay
        from PIL import Image
        rng=random.Random(1)
        plan=json.loads((ROOT/'examples/overlay.json').read_text())
        cases=list(overlay.trail_frames(plan))
        cases.extend([[(0,0,0,0,3,228),(639,359,630,341,.1,1)],
                      [(0,0,639,359,12,200),(0,359,639,0,6,228)]])
        for _ in range(15):
            cases.append([(rng.random()*639,rng.random()*359,rng.random()*639,
                           rng.random()*359,rng.random()*10,rng.random()*228) for _ in range(3)])
        def draw(cmd):
            pic=Image.new('RGBA',(640,360))
            overlay.paint(pic,cmd)
            return pic.tobytes()
        try:
            overlay.use_raster(os.environ['RALLY_TEST_LIB'])
            fn=overlay._raster
            for cmd in cases:
                overlay._raster=fn
                result=draw(cmd)
                overlay._raster=None
                self.assertTrue(result==draw(cmd))
        finally:
            overlay.use_raster(None)


if __name__=='__main__':
    unittest.main()
