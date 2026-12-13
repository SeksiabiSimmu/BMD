"""Phase 18 units: benchmark artifact schema + facade/golden interplay pins.

The 200-track benchmark itself needs ffmpeg + the persistent corpus and is a
manual measurement (scripts/phase18_real_parity.*); here we pin its committed
artifact shape and classification vocabulary so regressions fail loudly.
JS-side parity floors live in tests/js/audio_core_portable.test.js.
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PHASE18 = ROOT / 'evaluations' / 'phase18'
CLASSES = {
    'Input/decode mismatch', 'Windowing mismatch', 'Numerical precision mismatch',
    'Algorithm implementation mismatch', 'Arbitration mismatch',
    'Confidence/gating mismatch', 'Refusal-semantics mismatch',
    'Serialization/output mismatch', 'Unresolved',
}


class BenchmarkArtifactTests(unittest.TestCase):
    def test_parity_report_shape_and_counts(self):
        path = PHASE18 / 'real-audio-parity.json'
        if not path.exists():
            self.skipTest('benchmark not run in this environment')
        rep = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(rep['n_tracks'], 200)
        self.assertEqual(rep['n_scored'], 200)
        self.assertEqual(rep['input_hash_mismatches'], 0)
        self.assertEqual(rep['bpm']['agree_production'], 200)
        self.assertEqual(rep['key']['agree_production'], 200)
        for row in rep['rows']:
            self.assertTrue(row['bpm_agree'], row['track_id'])
            self.assertTrue(row['key_agree'], row['track_id'])

    def test_mismatch_catalog_vocabulary(self):
        path = PHASE18 / 'mismatch-catalog.json'
        if not path.exists():
            self.skipTest('benchmark not run in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        for entry in doc['mismatches']:
            self.assertIn(entry['classification'], CLASSES)
        self.assertEqual(doc['by_classification'], {})

    def test_benchmark_data_artifacts_are_retained(self):
        # The phase-18 Markdown reports were archived in the Phase 01 docs
        # consolidation (preserved at commit 4603dd6); the JSON evidence
        # they describe stays pinned in evaluations/phase18/.
        for name in ('real-audio-parity.json', 'mismatch-catalog.json'):
            self.assertTrue((PHASE18 / name).exists(), name)


if __name__ == '__main__':
    unittest.main()
