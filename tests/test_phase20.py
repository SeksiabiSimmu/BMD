"""Phase 20 units: binary-cap regression + benchmark artifact pins.

The 200-track browser benchmark needs Chromium + the persistent corpus and
is a manual measurement (scripts/phase20_*); here we pin the production
truncation fix behaviourally and the committed artifact's acceptance gates.
"""
import json
import pathlib
import sys
import unittest

from support import tmpdir  # noqa: F401  (puts app/helper on sys.path; tmpdir is used by other suites)

import audio_core as ac
import helper

ROOT = pathlib.Path(__file__).resolve().parents[1]


class BinaryCapTests(unittest.TestCase):
    def test_binary_cap_covers_full_decode_mono_stretch(self):
        # Regression (Phase 20 find): DECODE_SECONDS=120 at 8 kHz f32le is
        # 3,840,000 bytes; the old fixed 1,600,000-byte tail cap truncated
        # decode_mono output to its last 50 s. The cap must cover the full
        # documented stretch, derived from the decode constants.
        self.assertEqual(helper._BINARY_TAIL_BYTES,
                         ac.DECODE_SECONDS * ac.DECODE_RATE * 4)
        self.assertGreaterEqual(helper._BINARY_TAIL_BYTES, 3_840_000)

    def test_command_binary_delivers_full_stretch(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            script = pathlib.Path(td) / 'emit.py'
            total = ac.DECODE_SECONDS * ac.DECODE_RATE * 4
            script.write_text(
                'import sys; sys.stdout.buffer.write(b"\\x00\\x00\\x80\\x3f" * %d)' % (total // 4),
                encoding='utf-8')
            store_path = str(pathlib.Path(td) / 'parity.db')
            helper.open_store(store_path)
            ident = helper.STORE.enqueue([{'id': 'phase20cap'}], metadata=False,
                                          normalize=False)['added'][0]
            try:
                rc, out = helper.command(ident, [sys.executable, str(script)], timeout=60, binary=True)
            finally:
                helper.STORE.conn.close()
                helper.STORE = None
            self.assertEqual(rc, 0)
            self.assertEqual(len(out), total)
            self.assertEqual(len(out) % 4, 0)


class BenchmarkArtifactTests(unittest.TestCase):
    def test_decode_parity_acceptance_gates(self):
        path = ROOT / 'evaluations/phase20/decode-parity.json'
        if not path.exists():
            self.skipTest('200-track benchmark not run in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['n_scored'], 200)
        # WP3 acceptance targets: >=95% BPM agreement (190/200), key reported separately.
        self.assertGreaterEqual(doc['bpm_agree'], 190)
        self.assertGreaterEqual(doc['key_agree'], 195)

    def test_divergence_analysis_shape(self):
        path = ROOT / 'evaluations/phase20/divergence-analysis.json'
        if not path.exists():
            self.skipTest('divergence analysis not generated')
        doc = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(doc['expA_decoder']['n_mismatch'], 0)
        self.assertEqual(doc['expC_resampler_bpm30_agreement']['sinc'], 28)


if __name__ == '__main__':
    unittest.main()
