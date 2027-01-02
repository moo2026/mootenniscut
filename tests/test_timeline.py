"""The plan must explain exactly the decisions used by both delivery paths."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import edit
from plan import preview
import timeline


class Planning(unittest.TestCase):
    def setUp(self):
        self.doc = timeline.read_plan(ROOT/'examples/match.json')
        self.first, self.dropped, self.last = self.doc['rallies']

    def test_all_modes_and_override(self):
        self.dropped.update(highlight=True, featured=['Blue'], winners=['Blue'])
        self.first['highlight'] = False
        for mode, player, ids in [('full', None, ['P01','P03']), ('highlights', None, ['P03']),
                                  ('featured', 'Blue', ['P01','P03']), ('player', 'Blue', ['P01'])]:
            plan = preview(self.doc, ROOT, mode, player)
            self.assertEqual(plan['selected_ids'], ids)
            self.assertEqual(plan['decisions']['P02'], 'excluded')
            xml = edit.build(self.doc, ROOT, mode, player, True)
            self.assertEqual([c.get('name') for c in xml.findall('.//asset-clip')],
                             [i+'.1' for i in ids])

    def test_empty_explained_but_not_exportable(self):
        self.first['winners'] = ['Red']
        result = preview(self.doc, ROOT, 'player', 'Blue', probe=True)
        self.assertEqual(result['decisions'], dict(P01='not_winner', P02='excluded', P03='unknown_result'))
        self.assertEqual(result['frames'], 0)
        self.assertFalse(result['media_checked'])
        with self.assertRaisesRegex(ValueError, 'No eligible'):
            timeline.cuts(self.doc, ROOT, 'player', 'Blue')

    def test_continuation_and_dissolve(self):
        self.doc['sources']['B'] = dict(file='other.mov', frames=50)
        self.first['parts'].append(dict(src='B', **{'in':5, 'out':35}))
        self.last['dissolve_from'] = dict(P01=19, P02=7, typo=12)
        report = preview(self.doc, ROOT)
        self.assertEqual(report['unknown_predecessors'], [['P03','typo']])
        self.assertEqual(report['hide_trails'], [[191,210]])
        self.assertEqual(report['chapters'], [(0,'P01'),(200,'Tiebreak')])
        self.assertEqual(report['frames'],371)
        self.assertEqual(report['selected_rallies'],2)
        self.assertEqual([s['src'] for s in report['cuts']], ['A','B','A'])
        self.assertEqual(report['mix_and_tail_bytes'],report['audio_samples']*8 + 19*640*360*3//2)
        self.assertNotIn(str(ROOT), json.dumps(report))

    def test_order_and_alias_overlap(self):
        self.doc['rallies'].reverse()
        self.assertEqual(preview(self.doc, ROOT)['selected_ids'], ['P03','P01'])
        self.doc['sources']['B'] = dict(self.doc['sources']['A'],file='./court.mov')
        self.last['parts'][0].update(src='B', **{'in':209})
        with self.assertRaisesRegex(ValueError,'P03.1.*P01.1'):
            preview(self.doc, ROOT)

    def test_reject_ambiguous_names(self):
        for value in (['Blue','Blue'], [' Blue'], ['Blue\n'], [False]):
            self.first['featured'] = value
            with self.assertRaisesRegex(ValueError, 'P01'):
                preview(self.doc, ROOT)
        self.first['featured'] = ['Blue']
        for mode, player in [('player', ' '), ('full', 'Blue'), ('other', None)]:
            with self.assertRaises(ValueError):
                preview(self.doc, ROOT, mode, player)

    def test_duplicate_json(self):
        with patch.object(Path,'read_text',return_value='{"keep":false,"keep":true}'):
            with self.assertRaisesRegex(ValueError, 'Duplicate JSON key: keep'):
                timeline.read_plan(Path('demo'))

    def test_short_audio_and_probe_once(self):
        src = dict(width=640,height=360,fps=self.doc['fps'],frames=480,
                   pix_fmt='yuv420p',fields=None,color_range=None,audio_start='0',
                   video_start='0',audio_length='4')
        with patch.object(timeline,'probe',return_value=src) as probe:
            with self.assertRaisesRegex(ValueError,'P03: audio ends'):
                preview(self.doc, ROOT, probe=True)
            self.assertEqual(probe.call_count, 1)
            self.assertTrue(preview(self.doc, ROOT, 'player','Blue', True)['media_checked'])

    def test_future_predecessor(self):
        self.first['dissolve_from'] = {'P03':18}
        report = preview(self.doc, ROOT)
        self.assertEqual(report['future_predecessors'], [['P01', 'P03']])
        self.assertEqual(report['hide_trails'], [])

    def test_audio_rounding_on_two_clocks(self):
        self.first['parts'] = [{'src':'A','in':21,'out':183}]
        info = dict(width=640,height=360,fps=self.doc['fps'],frames=480,
                    pix_fmt='yuv420p',fields=None,color_range=None,audio_start='0',
                    video_start='0',audio_length='146545/48000')
        with patch.object(timeline,'probe',return_value=info):
            with self.assertRaisesRegex(ValueError, 'audio ends'):
                preview(self.doc, ROOT, 'player','Blue', True)
            info['audio_length'] = '146546/48000'
            self.assertTrue(preview(self.doc, ROOT, 'player','Blue', True)['media_checked'])

    def test_publish_failure_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/'output.mp4'
            temp = Path(folder)/'render.mp4'
            with self.assertRaises(FileNotFoundError):
                timeline.publish_new(temp, target)
            self.assertFalse(target.exists())
            target.write_bytes(b'original')
            temp.write_bytes(b'new')
            with self.assertRaises(FileExistsError):
                timeline.publish_new(temp, target)
            self.assertEqual(target.read_bytes(), b'original')
            self.assertEqual(temp.read_bytes(), b'new')

    def test_invalid_ranges_and_camera(self):
        part = self.first['parts'][0]
        for change in ({'out':True}, {'src':'missing'}, {'camera':False}, {'camera':[[0,0,1]]}):
            self.first['parts'][0] = dict(part, **change)
            with self.assertRaises(ValueError):
                preview(self.doc, ROOT)
