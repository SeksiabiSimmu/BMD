"""Phase 21 units: span-migration pins, cross-browser matrix pin, extension drift check.

Artifact pins use measured counts from the committed Phase 21 reports; if a
future legitimate change alters them, update the pin AND the report together
with the reason recorded there — never silently.
"""
import hashlib
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
P21 = ROOT / 'evaluations' / 'phase21'


class SpanMigrationPinTests(unittest.TestCase):
    def test_span_migration_counts(self):
        path = P21 / 'decode-span-migration.json'
        if not path.exists():
            self.skipTest('span audit not run in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        s = doc['summary']
        self.assertEqual(s['n_tracks'], 200)
        self.assertEqual(s['n_span_affected'], 200)
        self.assertEqual(s['bpm_changed'], 49)
        self.assertEqual(s['key_changed'], 93)
        self.assertEqual(s['e1_flips'], 19)
        self.assertEqual(s['refusal_bpm_lost'], 0)


class CrossBrowserMatrixTests(unittest.TestCase):
    def test_matrix_shape_and_webkit_blocker(self):
        path = P21 / 'cross-browser-matrix.json'
        if not path.exists():
            self.skipTest('cross-browser run not present in this environment')
        doc = json.loads(path.read_text(encoding='utf-8'))
        engines = doc['engines']
        self.assertEqual(engines['chromium']['status'], 'ok')
        self.assertEqual(engines['firefox']['status'], 'ok')
        # Playwright WebKit build has no OfflineAudioContext — documented, not a Safari claim.
        self.assertEqual(engines['webkit']['status'], 'unavailable')
        self.assertEqual(engines['chromium']['downstream_bpm30_agree_python_window'], 24)
        self.assertEqual(engines['firefox']['downstream_bpm30_agree_python_window'], 28)


class ExtensionDriftTests(unittest.TestCase):
    def test_extension_audio_copies_match_tested_sources(self):
        # app/extension/audio/*.js are hardlinks to the tested tests/js sources;
        # byte equality is the drift guard if a link is ever replaced by a copy.
        pairs = [
            'audio_core_portable.js', 'audio_preprocess.js',
            'ffmpeg_resample_kernel.js', 'audio_core_worker.js',
        ]
        for name in pairs:
            src = ROOT / 'tests' / 'js' / name
            dst = ROOT / 'app' / 'extension' / 'audio' / name
            self.assertTrue(dst.exists(), name)
            self.assertEqual(hashlib.sha256(dst.read_bytes()).hexdigest(),
                             hashlib.sha256(src.read_bytes()).hexdigest(), name)

    def test_preview_ships_disabled_by_default(self):
        html = (ROOT / 'app' / 'extension' / 'popup.html').read_text(encoding='utf-8')
        self.assertIn('id="browserPreview" type="checkbox">', html)
        self.assertNotIn('id="browserPreview" type="checkbox" checked', html)
        self.assertIn('id="browserPreviewControls" hidden', html)


if __name__ == '__main__':
    unittest.main()
