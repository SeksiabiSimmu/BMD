"""Phase 19 units: decode-parity artifact schema + extended-golden integrity.

The browser decode run needs Chromium + the persistent corpus and is a manual
measurement (scripts/phase19_decode_analysis.py); here we pin the committed
artifacts' shape and that extended golden cases are recorded honestly.
"""
import importlib.util
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
P19 = ROOT / 'evaluations' / 'phase19'


def _load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class DecodeParityArtifactTests(unittest.TestCase):
    def test_decode_parity_schema_when_present(self):
        path = P19 / 'decode-parity.json'
        if not path.exists():
            self.skipTest('browser decode run not present in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['n_tracks'], 30)
        for row in doc['rows']:
            self.assertIn('classification', row)
            if 'error' not in row:
                self.assertEqual(row['n_diff'], 0)  # first-segment lengths identical

    def test_classification_rules(self):
        mod = _load_script('phase19_decode_analysis')
        ref = {'python_first_segment': {'n': 400000, 'rms': 0.5, 'sha256_f32': 'a' * 64}}
        same = {'browser_first_segment': {'n': 400000, 'rms': 0.5, 'sha256_f32': 'a' * 64}}
        self.assertEqual(mod.classify(same, ref)[0], 'identical PCM')
        quieter = {'browser_first_segment': {'n': 400000, 'rms': 0.25, 'sha256_f32': 'b' * 64}}
        self.assertEqual(mod.classify(quieter, ref)[0], 'Channel/downmix differences')
        self.assertEqual(mod.classify({'error': 'x'}, ref)[0], 'Unsupported or malformed input')


class ExtendedGoldenTests(unittest.TestCase):
    def test_extended_cases_recorded_honestly(self):
        rep_path = P19 / 'extended-golden-report.json'
        if not rep_path.exists():
            self.skipTest('extended golden report not generated')
        rep = json.loads(rep_path.read_text(encoding='utf-8'))
        by_id = {r['id']: r for r in rep['rows']}
        self.assertEqual(by_id['bpm-ext-drift-118-122']['python_got'], 120)
        self.assertEqual(by_id['bpm-ext-swing-hiphop-90']['python_got'], 270)  # recorded divergence
        self.assertIsNone(by_id['bpm-ext-very-short-0.5s']['python_got'])
        self.assertEqual(by_id['key-ext-dorian-D']['python_fallback'], 'Dm')
        self.assertIsNone(by_id['key-ext-dorian-D']['python_production'])

    def test_golden_v2_contains_old_and_new(self):
        golden = json.loads((ROOT / 'tests/fixtures/golden/golden.json').read_text(encoding='utf-8'))
        ids = {c['id'] for c in golden['cases']}
        self.assertIn('bpm-four_floor-120', ids)
        self.assertIn('bpm-ext-drift-118-122', ids)
        self.assertIn('key-ext-modulation-C-G', ids)
        self.assertEqual(len(ids), 64)


if __name__ == '__main__':
    unittest.main()
