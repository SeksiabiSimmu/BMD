"""Phase 15 units: dataset characterization builder + parity aggregation math.

Synthetic manifest fixtures only. The real parity run needs ffmpeg + the
persistent corpus and is a manual measurement (scripts/phase15_real_parity.*),
not a unit-test precondition; if its report exists in-repo, schema-check it.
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


def _entry(tid, genre='House', bpm=128, store_key='C maj', dur=300.0, flavour=None):
    corpus_entry = {
        'track_id': tid, 'genre': genre, 'duration_s': dur,
        'bpm_labels': {'store_meta': bpm},
        'key_labels': {'store_meta': store_key, 'keys_txt': flavour or store_key},
    }
    sampling_entry = {'track_id': tid, 'genre': genre, 'original_partition': 'dev',
                      'batch': 'batch-1', 'duration_s': dur}
    return sampling_entry, corpus_entry


class CharacterizationTests(unittest.TestCase):
    def test_builder_counts_and_bands(self):
        mod = _load_script('phase15_dataset')
        pairs = [
            _entry('1', bpm=80, store_key='C maj'),
            _entry('2', bpm=128, store_key='A min'),
            _entry('3', genre='Drum & Bass', bpm=174, store_key='D dorian', flavour='D dorian'),
            _entry('4', bpm=None, store_key=None),
            _entry('5', bpm=0, store_key='E maj'),
        ]
        sampling = [p[0] for p in pairs]
        corpus = {p[1]['track_id']: p[1] for p in pairs}
        rep = mod.characterize(sampling, corpus)
        self.assertEqual(rep['n_tracks'], 5)
        self.assertEqual(rep['human_annotations'], 0)
        self.assertEqual(rep['genres'], {'House': 4, 'Drum & Bass': 1})
        self.assertEqual(rep['store_bpm']['labelled'], 3)
        self.assertEqual(rep['store_bpm']['unlabelled_or_zero'], 2)
        self.assertEqual(rep['store_bpm']['median'], 128)
        self.assertEqual(rep['store_bpm']['bands'], {'<90': 1, '120-139': 1, '140-174': 1})
        self.assertEqual(rep['modal_flavour_tracks'], 1)
        self.assertEqual(rep['store_key_families'].get('major'), 2)
        self.assertEqual(rep['store_key_families'].get('minor'), 1)

    def test_committed_characterization_matches_manifests(self):
        report_path = ROOT / 'evaluations/annotation_campaign/reports/dataset-characterization.json'
        if not report_path.exists():
            self.skipTest('characterization not generated yet')
        mod = _load_script('phase15_dataset')
        sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
        corpus = json.loads((ROOT / 'evaluations/stage7-corpus-manifest.json').read_text(encoding='utf-8'))
        by_id = {e['track_id']: e for e in corpus['entries']}
        self.assertEqual(mod.characterize(sampling['entries'], by_id),
                         json.loads(report_path.read_text(encoding='utf-8')))


class ParityReportSchemaTests(unittest.TestCase):
    def test_real_parity_report_schema_when_present(self):
        report_path = ROOT / 'evaluations/real-audio-parity-report.json'
        if not report_path.exists():
            self.skipTest('real-audio parity not run in this environment')
        rep = json.loads(report_path.read_text(encoding='utf-8'))
        self.assertIn('bpm', rep)
        self.assertIn('key', rep)
        self.assertLessEqual(rep['bpm']['agree_win30_identical_input'], rep['n_scored'])
        for row in rep['rows']:
            if 'error' in row:
                continue
            self.assertIn('js_win30_bpm', row)
            self.assertIn('bpm_agree_win30', row)


if __name__ == '__main__':
    unittest.main()
