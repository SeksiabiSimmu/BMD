"""Phase 16 units: two-pass calibration qualification + WP5 investigation aggregations.

Synthetic fixtures only (in-memory records / row dicts). Nothing here is a
human annotation; the real calibration gate runs on coordinator-ingested
human exports, which do not exist yet (0/200).
"""
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


import stage10_calibration as calib  # noqa: E402  (tests/ on sys.path via support-less discovery -t tests)
import stage9_human_evaluation as hev  # noqa: E402

SAMPLING = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
CALIB = SAMPLING['calibration']


def calib_attempt(annotator='ann-A', bpm_offset=0.0):
    recs = []
    for entry in CALIB:
        ans = entry['known_answers']
        gt = hev.parse_key(ans['gt_keys'][0])
        recs.append({
            'schema_version': 'stage8-annotation-v1', 'track_id': entry['track_id'],
            'audio_sha256': '', 'annotator_id': annotator, 'session_id': annotator + '-cal',
            'annotated_at': '2026-12-11T00:00:00Z', 'original_partition': 'dev',
            'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                                'saw_detector_predictions': False},
            'listening_completed': True, 'status': 'completed',
            'bpm': {'primary_bpm': ans['bpm'] + bpm_offset, 'confidence': 4, 'ambiguity_flag': False},
            'key': {'tonic': gt[0], 'mode': gt[1], 'confidence': 4},
            'flags': [],
        })
    return recs


class TwoPassQualificationTests(unittest.TestCase):
    def test_single_pass_does_not_qualify(self):
        rep = calib.score_attempts([calib_attempt()], CALIB, require_passes=2)
        self.assertEqual(rep['ann-A']['passes'], 1)
        self.assertFalse(rep['ann-A']['qualified'])

    def test_two_passes_qualify(self):
        rep = calib.score_attempts([calib_attempt(), calib_attempt()], CALIB, require_passes=2)
        self.assertEqual(rep['ann-A']['passes'], 2)
        self.assertTrue(rep['ann-A']['qualified'])
        self.assertEqual(len(rep['ann-A']['attempts']), 2)

    def test_pass_plus_fail_does_not_qualify(self):
        rep = calib.score_attempts([calib_attempt(), calib_attempt(bpm_offset=-60.0)],
                                   CALIB, require_passes=2)
        self.assertEqual(rep['ann-A']['passes'], 1)
        self.assertFalse(rep['ann-A']['qualified'])

    def test_attempts_never_merged(self):
        # Two half-attempts (6 correct tracks each, disjoint) must not merge
        # into a pass: each file is scored on its own.
        half = calib_attempt()[:6]
        rep = calib.score_attempts([half, half], CALIB, require_passes=2)
        self.assertEqual(rep['ann-A']['passes'], 0)
        self.assertFalse(rep['ann-A']['qualified'])

    def test_require_passes_one_backward_compatible(self):
        rep = calib.score_attempts([calib_attempt()], CALIB, require_passes=1)
        self.assertTrue(rep['ann-A']['qualified'])


class InvestigationAggregationTests(unittest.TestCase):
    def setUp(self):
        self.mod = _load_script('phase16_investigations')

    def test_key_refusal_matrix(self):
        rows = [
            {'python_production_key': 'C', 'python_fallback_key': 'C'},
            {'python_production_key': 'Am', 'python_fallback_key': 'C'},
            {'python_production_key': None, 'python_fallback_key': 'G'},
            {'python_production_key': 'D', 'python_fallback_key': None},
            {'python_production_key': None, 'python_fallback_key': None},
        ]
        s = self.mod.summarize_key(rows)
        self.assertEqual(s['both_refuse'], 1)
        self.assertEqual(s['production_only_answers'], 1)
        self.assertEqual(s['fallback_only_answers'], 1)
        self.assertEqual(s['both_answer'], 2)
        self.assertEqual(s['both_answer_agree'], 1)

    def test_bpm_categories(self):
        rows = [
            {'python_production_bpm': 128, 'python_window_bpm': 128},
            {'python_production_bpm': 140, 'python_window_bpm': 70},
            {'python_production_bpm': None, 'python_window_bpm': None},
            {'python_production_bpm': 120, 'python_window_bpm': None},
            {'python_production_bpm': 99, 'python_window_bpm': 101},
        ]
        cats = self.mod.summarize_bpm(rows)['categories']
        self.assertEqual(cats.get('production_eq_window'), 1)
        self.assertEqual(cats.get('octave_between_window_and_production'), 1)
        self.assertEqual(cats.get('both_refuse'), 1)
        self.assertEqual(cats.get('one_refuses'), 1)
        self.assertEqual(cats.get('other'), 1)


if __name__ == '__main__':
    unittest.main()
