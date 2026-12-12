"""Phase 14 units: Audio Core facade equivalence + golden regeneration pin.

Golden fixtures (tests/fixtures/golden) are established behaviour snapshots:
regenerating into a temp dir must reproduce them byte-for-byte. If detectors
or generators drift, this fails loudly instead of letting parity tests chase
a moving target. Fixture *updates* are explicit: run
scripts/make_phase14_golden.py and review the diff (see golden README).
"""
import hashlib
import json
import math
import pathlib
import tempfile
import unittest

from support import tmpdir  # noqa: F401  (puts app/helper + tests on sys.path)

import audio_core as ac

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLDEN = ROOT / 'tests' / 'fixtures' / 'golden'
SR = ac.DECODE_RATE


def _kick_track(bpm=128.0, secs=12.0):
    buf = [0.0] * int(SR * secs)
    t = 0.0
    while t < secs - 0.2:
        at = int(t * SR)
        for k in range(min(int(0.18 * SR), len(buf) - at)):
            tt = k / SR
            buf[at + k] += 0.9 * math.exp(-tt * 18) * math.sin(2 * math.pi * 100 * tt)
        t += 60.0 / bpm
    for k in range(len(buf)):
        tt = k / SR
        buf[k] += 0.08 * (math.sin(2 * math.pi * 261.63 * tt)
                          + math.sin(2 * math.pi * 329.63 * tt)
                          + math.sin(2 * math.pi * 392.0 * tt))
    return buf


class FacadeTests(unittest.TestCase):
    def test_analyse_segments_matches_direct_detectors(self):
        segments = [(0.0, _kick_track())]
        result = ac.analyse_segments(segments)
        self.assertEqual(result['tempo'], ac.bpm_from_segments(segments))
        self.assertEqual(result['key'], ac.detect_key_segments(segments))
        self.assertEqual(result['camelot'], ac.camelot_key(result['key']))
        self.assertEqual(result['tempo']['bpm'], 128)

    def test_analyse_segments_empty_and_corrupt(self):
        empty = ac.analyse_segments([])
        self.assertIsNone(empty['tempo']['bpm'])
        self.assertIsNone(empty['key'])
        self.assertIsNone(empty['camelot'])
        bad = [(0.0, [float('inf')] * 1000)]
        corrupt = ac.analyse_segments(bad)
        self.assertIsNone(corrupt['tempo']['bpm'])
        self.assertIsNone(corrupt['key'])

    def test_facade_does_not_mutate_input(self):
        samples = _kick_track(secs=5)
        before = list(samples)
        ac.analyse_segments([(0.0, samples)])
        self.assertEqual(samples, before)


class GoldenRegenerationTests(unittest.TestCase):
    def test_regeneration_reproduces_committed_fixtures(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'make_phase14_golden', ROOT / 'scripts' / 'make_phase14_golden.py')
        golden = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(golden)
        committed = json.loads((GOLDEN / 'golden.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as td:
            doc = golden.build(td)
            self.assertEqual(doc, committed)
            for case in committed['cases']:
                made = hashlib.sha256((pathlib.Path(td) / case['file']).read_bytes()).hexdigest()
                self.assertEqual(made, case['sha256'], case['file'])

    def test_golden_coverage_shape(self):
        doc = json.loads((GOLDEN / 'golden.json').read_text(encoding='utf-8'))
        bpm = [c for c in doc['cases'] if c['kind'] == 'bpm']
        key = [c for c in doc['cases'] if c['kind'] == 'key']
        self.assertGreaterEqual(len(bpm), 20)
        self.assertGreaterEqual(len(key), 30)
        for case in doc['cases']:
            self.assertTrue((GOLDEN / case['file']).exists(), case['file'])
            digest = hashlib.sha256((GOLDEN / case['file']).read_bytes()).hexdigest()
            self.assertEqual(digest, case['sha256'], case['file'])


if __name__ == '__main__':
    unittest.main()
