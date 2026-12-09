"""Stage-2 key-experiment units: split discipline, metrics, and variant scorers
on synthetic material. The benchmark itself lives in tests/key_benchmark.py;
nothing here touches production detection (audio_core is only read/imported).
"""
import math
import unittest

from support import tmpdir  # noqa: F401  (importing support puts app/helper on sys.path)

import audio_core
import key_benchmark as bench
import key_experiment as kx

SR = 8000


def tone_block(freqs, seconds=4, detune_cents=0.0):
    factor = 2 ** (detune_cents / 1200.0)
    n = SR * seconds
    return tuple(
        sum(math.sin(2 * math.pi * f * factor * i / SR) for f in freqs) / len(freqs)
        for i in range(n))


def progression_segments(detune_cents=0.0):
    chords = [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63),
              (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)]
    samples = []
    for freqs in chords * 2:
        samples.extend(tone_block(freqs, detune_cents=detune_cents))
    return [(0.0, tuple(samples))]


class SplitGuardTests(unittest.TestCase):
    def test_frozen_split_partitions_are_disjoint_and_complete(self):
        split, by_id = bench.load_split()
        self.assertEqual(split['seed'], 20261209)
        self.assertEqual(len(split['tuning_ids']), 316)
        self.assertEqual(len(split['confirmation_ids']), 284)
        self.assertFalse(set(split['tuning_ids']) & set(split['confirmation_ids']))
        self.assertEqual(set(split['tuning_ids']) | set(split['confirmation_ids']), set(by_id))

    def test_confirmation_partition_requires_the_explicit_flag(self):
        with self.assertRaises(SystemExit):
            bench.main(['--audio-zip', 'unused.zip', '--partition', 'confirmation',
                        '--out', 'unused.json'])


class MetricTests(unittest.TestCase):
    def row(self, pred, gt_keys, category=None):
        outcome = bench.evaluate_row(pred, {pred: 0.9} if pred else {}, gt_keys)
        return {'id': 'x', 'genre': 'TestGenre', 'gt_keys': gt_keys,
                'outcome': outcome, 'latency': 0.1}

    def test_exact_any_vs_first_candidate(self):
        rows = [self.row('C', ['A minor', 'C major']),          # exact via 2nd candidate
                self.row('Am', ['A minor', 'C major']),          # exact first
                self.row('G', ['A minor', 'C major']),           # fifth error
                self.row(None, ['A minor', 'C major'])]          # refused
        s = bench.summarize(rows)
        self.assertEqual(s['exact_any_rate'], 0.5)
        self.assertEqual(s['exact_first_rate'], 0.25)
        self.assertEqual(s['coverage'], 0.75)
        self.assertAlmostEqual(s['precision'], 2 / 3, places=3)
        self.assertEqual(s['top3_rate'], 0.5)

    def test_refusal_and_modal_categories(self):
        rows = [self.row(None, ['D Dorian']), self.row('C', ['D Dorian'])]
        cats = [r['outcome']['category'] for r in rows]
        self.assertEqual(cats, ['refused', 'modal_gt'])


class VariantScorerTests(unittest.TestCase):
    def test_temperley_and_baseline_agree_on_clear_major(self):
        segments = progression_segments()
        self.assertEqual(kx.classify_pooled(segments, 'kk')['key'], 'C')
        self.assertEqual(kx.classify_pooled(segments, 'temperley')['key'], 'C')

    def test_segment_votes_count_each_stretch(self):
        segments = progression_segments()
        votes = kx.segment_votes(segments)
        # One decoded stretch -> votes fall back to contiguous block groups (thirds).
        self.assertEqual(len(votes), 3)
        result = kx.classify_segment_agreement(segments)
        self.assertEqual(result['key'], 'C')
        self.assertFalse(result['rescued_by_agreement'], 'pooled already answered; no rescue needed')

    def test_tuning_estimator_recovers_synthetic_detune(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest('numpy not available for the tuning estimator')
        segments = progression_segments(detune_cents=35.0)
        cents = kx.estimate_tuning_cents(segments)
        self.assertAlmostEqual(cents, 35.0, delta=20.0)
        tuned = kx.classify_tuned(segments)
        self.assertEqual(tuned['key'], 'C')
        self.assertAlmostEqual(tuned['tuning_cents'], 35.0, delta=20.0)


class ProductionHpcpTests(unittest.TestCase):
    """The shipped dispatcher: HPCP+EDMA primary, Goertzel/KK fallback, same interface."""

    def setUp(self):
        self.saved = (audio_core._NUMPY, audio_core._NUMPY_FAILURE_LOGGED)

    def tearDown(self):
        audio_core._NUMPY, audio_core._NUMPY_FAILURE_LOGGED = self.saved

    def test_detect_key_segments_without_numpy_falls_back_to_kk(self):
        audio_core._NUMPY = False            # cached-unavailable state
        self.assertEqual(audio_core.detect_key_segments(progression_segments()), 'C')

    def test_detect_key_segments_with_broken_numpy_falls_back_to_kk(self):
        audio_core._NUMPY_FAILURE_LOGGED = False
        audio_core._NUMPY = object()         # present but unusable: HPCP raises, KK answers
        self.assertEqual(audio_core.detect_key_segments(progression_segments()), 'C')

    def test_detect_key_segments_detuned_still_names_tonic(self):
        # No tuning estimation ships; the HPCP path resolves pitch classes by nearest
        # semitone, so a +35-cent progression still names C. (The KK fallback refuses
        # detuned material — its exact-frequency probes lose correlation; that is the
        # weakness HPCP removes.) Needs a real NumPy import, hence the skip.
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest('numpy not available; HPCP path cannot run')
        audio_core._NUMPY = None
        self.assertEqual(audio_core.detect_key_segments(progression_segments(detune_cents=35.0)), 'C')

    def test_silence_and_noise_refuse_on_both_paths(self):
        silent = [(0.0, tuple([0.0] * (SR * 8)))]
        self.assertIsNone(audio_core.detect_key_segments(silent))
        audio_core._NUMPY = False
        self.assertIsNone(audio_core.detect_key_segments(silent))


class LockRefreshTests(unittest.TestCase):
    def test_numpy_branch_reads_pypi_digest(self):
        import importlib.util
        import pathlib
        spec = importlib.util.spec_from_file_location(
            'refresh_tool_lock', pathlib.Path(__file__).parent.parent / 'scripts' / 'refresh_tool_lock.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        payload = {'info': {'version': '2.5.5'}, 'urls': [
            {'filename': 'numpy-2.5.5-cp312-cp312-win_amd64.whl',
             'url': 'https://files.pythonhosted.org/x.whl', 'digests': {'sha256': 'ab' * 32}},
            {'filename': 'numpy-2.5.5-cp313-cp313-win_amd64.whl',
             'url': 'https://files.pythonhosted.org/y.whl', 'digests': {'sha256': 'cd' * 32}}]}

        def opener(url, timeout=60):
            import io
            return io.BytesIO(__import__('json').dumps(payload).encode())

        version, url, digest, source = module.newest({'name': 'numpy'}, opener, None)
        self.assertEqual(version, '2.5.5')
        self.assertEqual(url, 'https://files.pythonhosted.org/x.whl')
        self.assertEqual(digest, 'ab' * 32)


class PatchPthTests(unittest.TestCase):
    """patch_pth owns three managed lines; it must be idempotent, preserve unrelated
    lines, and repair a stripped file (the dependency-repair path relies on all three)."""

    def _pth(self, tmp, initial):
        folder = tmp / 'python'
        folder.mkdir(parents=True)
        (folder / 'python312._pth').write_text(initial, encoding='utf-8')
        return folder

    def test_managed_entries_added_once_and_unrelated_lines_kept(self):
        import installer_core as ic
        tmp = tmpdir()
        try:
            folder = self._pth(tmp, 'python312.zip\n.\n# keep this comment\n')
            ic.patch_pth(folder)
            ic.patch_pth(folder)          # second run (repair) must not duplicate
            lines = (folder / 'python312._pth').read_text(encoding='utf-8').splitlines()
            for managed in ('..\\helper', '..\\installer', 'Lib\\site-packages'):
                self.assertEqual(lines.count(managed), 1, managed)
            self.assertIn('# keep this comment', lines)
            self.assertEqual(lines[:2], ['python312.zip', '.'])
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)

    def test_missing_pth_is_an_install_error(self):
        import installer_core as ic
        tmp = tmpdir()
        try:
            folder = tmp / 'python'
            folder.mkdir(parents=True)
            with self.assertRaises(ic.InstallError):
                ic.patch_pth(folder)
        finally:
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)


class HpcpRobustnessTests(unittest.TestCase):
    def setUp(self):
        self.saved = (audio_core._NUMPY, audio_core._NUMPY_FAILURE_LOGGED)
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest('numpy not available; HPCP path cannot run')
        audio_core._NUMPY = None

    def tearDown(self):
        audio_core._NUMPY, audio_core._NUMPY_FAILURE_LOGGED = self.saved

    def test_entropy_separates_chord_from_noise(self):
        chord = kx.classify_hpcp(progression_segments())
        import random
        rng = random.Random(7)
        noise = [(0.0, tuple(rng.uniform(-0.5, 0.5) for _ in range(SR * 8)))]
        noisy = kx.classify_hpcp(noise)
        self.assertLess(chord['hpcp_entropy'], noisy['hpcp_entropy'])
        self.assertGreaterEqual(chord['hpcp_entropy'], 0.0)
        self.assertLessEqual(chord['hpcp_entropy'], math.log2(12) + 1e-9)

    def test_bass_heavy_minor_still_names_tonic(self):
        # A-minor progression with the bass register boosted 4x (DnB-style pressure).
        root = 110.0
        freqs = [root, root * 1.1892, root * 1.4983]          # A C E
        block = []
        for i in range(SR * 8):
            t = i / SR
            block.append((4 * math.sin(2 * math.pi * freqs[0] * t)
                          + math.sin(2 * math.pi * freqs[1] * t)
                          + math.sin(2 * math.pi * freqs[2] * t)) / 6)
        result = audio_core.detect_key_segments([(0.0, tuple(block))])
        self.assertIn(result, ('Am', None), 'bass-heavy synthetic must not confidently misname')

    def test_percussion_bursts_do_not_break_detection(self):
        import random
        rng = random.Random(11)
        segments = progression_segments()
        samples = list(segments[0][1])
        for burst_start in range(0, len(samples), SR):        # 1s noise burst each second
            for i in range(burst_start, min(burst_start + SR // 10, len(samples))):
                samples[i] += rng.uniform(-0.4, 0.4)
        result = audio_core.detect_key_segments([(0.0, tuple(samples))])
        self.assertIn(result, ('C', None))


if __name__ == '__main__':
    unittest.main()
