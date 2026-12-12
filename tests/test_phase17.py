"""Phase 17 units: HPCP experiment scoring replication + policy definitions.

Synthetic chromas/rows only. These pin the experiment's refusal attribution
against audio_core._score_key semantics and the pre-registered Policy C
constants; they make no accuracy claim (no human labels exist).
"""
import importlib.util
import json
import pathlib
import unittest

from support import tmpdir  # noqa: F401  (puts app/helper on sys.path)

import audio_core as ac

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _chroma(tonic_pc, mode='major'):
    profile = ac._EDMA_MAJOR if mode == 'major' else ac._EDMA_MINOR
    chroma = list(profile)
    return chroma[tonic_pc:] + chroma[:tonic_pc] if False else [
        profile[(i - tonic_pc) % 12] for i in range(12)]


class RefusalAttributionTests(unittest.TestCase):
    def setUp(self):
        self.mod = _load_script('phase17_hpcp_experiment')

    def test_clear_major_answers_and_matches_production(self):
        chroma = _chroma(0)
        key, reason, margins = self.mod.score_with_reason(
            [chroma], [1.0], ac._EDMA_MAJOR, ac._EDMA_MINOR)
        self.assertEqual(reason, 'answered')
        self.assertEqual(key, ac._score_key([chroma], [1.0], ac._EDMA_MAJOR, ac._EDMA_MINOR))
        self.assertEqual(key, 'C')

    def test_flat_chroma_refuses_on_tonic_margin(self):
        flat = [1.0] * 12
        key, reason, _ = self.mod.score_with_reason([flat], [1.0], ac._EDMA_MAJOR, ac._EDMA_MINOR)
        self.assertIsNone(key)
        self.assertEqual(reason, 'tonic_margin')

    def test_policy_c_constants_predefined(self):
        self.assertTrue(self.mod.policy_c_accepts(
            {'tonic_margin': 0.10, 'mode_margin': 0.03, 'fit': 0.55}))
        self.assertFalse(self.mod.policy_c_accepts(
            {'tonic_margin': 0.099, 'mode_margin': 0.03, 'fit': 0.55}))
        self.assertFalse(self.mod.policy_c_accepts(
            {'tonic_margin': 0.20, 'mode_margin': 0.029, 'fit': 0.90}))
        self.assertFalse(self.mod.policy_c_accepts(
            {'tonic_margin': 0.20, 'mode_margin': 0.10, 'fit': 0.54}))
        self.assertFalse(self.mod.policy_c_accepts({}))

    def test_summarize_policies_on_synthetic_rows(self):
        rows = [
            {'track_id': '1', 'prod_key': 'C', 'fb_key': 'C', 'policy_b_key': 'C',
             'policy_c_key': 'C', 'prod_reason': 'answered', 'e1_applied': False, 'genre': 'House'},
            {'track_id': '2', 'prod_key': None, 'fb_key': 'Am', 'policy_b_key': 'Am',
             'policy_c_key': 'Am', 'prod_reason': 'tonic_margin', 'e1_applied': True, 'genre': 'Drum & Bass'},
            {'track_id': '3', 'prod_key': None, 'fb_key': 'G', 'policy_b_key': 'G',
             'policy_c_key': None, 'prod_reason': 'mode_margin', 'e1_applied': False, 'genre': 'House'},
            {'track_id': '4', 'error': 'decode_failed'},
        ]
        s = self.mod.summarize(rows)
        self.assertEqual(s['n_scored'], 3)
        self.assertEqual(s['coverage'], {'A_production': 1, 'B_unconditional_fallback': 3,
                                         'C_gated_fallback': 2})
        self.assertEqual(s['e1_swaps'], ['2'])
        self.assertEqual(s['e1_swaps_dnb'], ['2'])


class ExperimentArtifactTests(unittest.TestCase):
    def test_committed_experiment_shape_when_present(self):
        path = ROOT / 'evaluations/phase17-hpcp-experiment.json'
        if not path.exists():
            self.skipTest('experiment not run in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['summary']['n_tracks'], 200)
        self.assertEqual(doc['summary']['n_scored'] + doc['summary']['n_decode_failed'], 200)
        cov = doc['summary']['coverage']
        self.assertLessEqual(cov['A_production'], cov['C_gated_fallback'])
        self.assertLessEqual(cov['C_gated_fallback'], cov['B_unconditional_fallback'])


if __name__ == '__main__':
    unittest.main()
