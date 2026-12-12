"""Phase 22 units: dry-run artifact pins + contamination guard + paired dataset shape.

The dry run itself is scripts/phase22_dryrun.py (manual measurement on
synthetic data in %TEMP%); here we pin its committed validation artifact and
prove synthetic data cannot leak into real campaign progress.
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
P22 = ROOT / 'evaluations' / 'phase22'


class DryRunArtifactTests(unittest.TestCase):
    def test_validation_artifact_shape(self):
        path = P22 / 'annotation-workflow-validation.json'
        if not path.exists():
            self.skipTest('dry run not executed in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertIn('SYNTHETIC', doc['label'])
        steps = doc['steps']
        self.assertTrue(steps['calibration']['dryrun-A']['qualified'])
        self.assertEqual(steps['calibration']['dryrun-B']['attempt_statuses'], ['FAIL', 'PASS', 'PASS'])
        self.assertEqual(steps['agreement_status'], 'ok')
        self.assertEqual(steps['ingest'][0]['reingest'], 'duplicate_backup')
        guard = steps['contamination_guard']
        self.assertTrue(guard['progress_file_byte_identical'])
        self.assertTrue(guard['repo_inbox_still_absent'])

    def test_real_campaign_still_zero(self):
        # If a real coordinator ever ingests data this pin must be revisited
        # deliberately (with the campaign report), not silently.
        progress = json.loads((ROOT / 'evaluations/stage9-annotation-progress.json').read_text(encoding='utf-8'))
        self.assertEqual(progress['unique_tracks_annotated'], 0)
        self.assertEqual(progress['total_annotation_records'], 0)

    def test_span_paired_dataset_shape(self):
        path = P22 / 'span-paired-results.json'
        if not path.exists():
            self.skipTest('paired dataset not generated')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['n_tracks'], 200)
        for row in doc['rows']:
            if 'error' in row:
                continue
            self.assertEqual(len(row['audio_sha256']), 64)
            self.assertIn('historical', row)
            self.assertIn('corrected', row)
            self.assertEqual(row['human']['source'], 'pending_human_annotations')
            self.assertIsNone(row['human']['perceived_bpm'])

    def test_browser_results_webbkit_honesty(self):
        path = P22 / 'browser-results.json'
        if not path.exists():
            self.skipTest('browser results not assembled')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['engines']['webkit']['status'], 'unavailable')
        self.assertIn('NOT Safari', doc['note'])
        self.assertEqual(doc['engines']['firefox']['downstream_bpm30_agree_python_window'], 28)


if __name__ == '__main__':
    unittest.main()
