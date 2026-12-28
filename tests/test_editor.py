import json
import sys
import unittest
import xml.etree.ElementTree as ET
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import edit
import compare
from estimate_serve import estimate_kmh

class Match(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads((ROOT/'examples/match.json').read_text(encoding='utf-8'))
    def build(self,*args):
        return edit.build(self.plan,ROOT/'examples',*args,offline=True)
    def test_exact_times(self):
        xml=self.build()
        self.assertEqual(xml.find('.//sequence').get('duration'),'3003/500s')
        self.assertEqual(xml.find('.//chapter-marker').get('start'),'9009/2000s')
        with patch.object(ET,'parse',return_value=ET.ElementTree(xml)):
            fps,cuts=compare.timeline('test.fcpxml')
        self.assertEqual(fps,Fraction(60000,1001))
        self.assertEqual([c[1:3] for c in cuts],[(30,210),(270,450)])
    def test_removed_clip_is_identifiable(self):
        original=[("demo/court.mov",270,450,"P03.1")]
        event=compare.compare(original,[])["events"][0]
        self.assertEqual(event["before_clips"],[
            dict(clip="P03.1",media="court.mov",source_frames=[270,450])])
        self.assertEqual(event["after_clips"],[])

    def test_player(self):
        xml=self.build('player','Blue')
        self.assertEqual(len(xml.findall('.//asset-clip')),1)
        with self.assertRaises(ValueError):
            self.build('player','Green')
    def test_whole_point(self):
        self.plan['sources']['B']=dict(file='other.mov',frames=100,start_frame=0)
        self.plan['rallies'][0]['parts'].append({'src':'B','in':0,'out':10})
        xml=self.build('player','Blue')
        self.assertEqual(len(xml.findall('.//asset-clip')),2)
    def test_anchoring(self):
        self.plan['sources']['A']['start_frame']=60000
        c=self.build().find('.//asset-clip')
        self.assertEqual(c.attrib['start'], c.find('.//keyframe').attrib['time'])
        self.assertEqual(c.get('offset'),'0s')
        self.assertEqual(c.get('start'),'2003001/2000s')
    def test_invalid_ranges(self):
        for bad in (500,270,100,330.0):
            self.plan['rallies'][2]['parts'][0]['out']=bad
            with self.assertRaises(ValueError):
                self.build()
    def test_duplicate(self):
        self.plan['rallies'][2]['parts'][0]['in']=190
        with self.assertRaises(ValueError):
            self.build()
    def test_overlap(self):
        x=compare.compare([('a',0,20),('a',20,40),('a',50,60)],
                          [('a',0,40),('a',49,62),('b',0,1)])
        self.assertEqual(x['counts'],{'many_to_one':1,'trimmed':1,'added':1})
        self.assertEqual(x['events'][1]['in_delta'],-1)
        self.assertEqual(x['events'][1]['out_delta'],2)
        self.assertEqual(compare.compare([('a',0,30)],[('a',0,10),('a',20,30)])['counts'],{'one_to_many':1})
    def test_speed(self):
        self.assertEqual(estimate_kmh(15,.5,0),108)
        with self.assertRaises(ValueError):
            estimate_kmh(0,.5,0)
    def test_trail_break(self):
        try:
            import overlay
        except ModuleNotFoundError as exc:
            if exc.name=='PIL':
                self.skipTest('Optional Pillow')
            raise
        lines=overlay.segments({'frames':10,'shots':[
            {'kind':'normal','points':[[0,.1,.1],[1,.2,.1],[5,.8,.8]]},
            {'kind':'normal','points':[[6,.7,.7],[7,.6,.5]]}]})
        self.assertEqual(sorted(lines),[1,7])

if __name__=='__main__':
    unittest.main()
