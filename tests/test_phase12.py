"""Phase 12 units: non-finite robustness, array-shape tolerance, Camelot mapping.

Synthetic signals only (deterministic, built here). These pin refusal semantics
for corrupt input and the standard Camelot wheel; they fit no thresholds and
touch no historical benchmark.
"""
import math
import unittest

from support import tmpdir  # noqa: F401  (puts app/helper on sys.path)

import audio_core as ac

SR = ac.DECODE_RATE


def kick_track(bpm=128.0, secs=12.0):
    buf = [0.0] * int(SR * secs)
    period = 60.0 / bpm
    t = 0.0
    while t < secs - 0.2:
        at = int(t * SR)
        for k in range(min(int(0.18 * SR), len(buf) - at)):
            tt = k / SR
            buf[at + k] += 0.9 * math.exp(-tt * 18) * math.sin(2 * math.pi * 100 * tt)
        t += period
    for k in range(len(buf)):
        tt = k / SR
        buf[k] += 0.08 * (math.sin(2 * math.pi * 261.63 * tt)
                          + math.sin(2 * math.pi * 329.63 * tt)
                          + math.sin(2 * math.pi * 392.0 * tt))
    return buf


CLEAN = kick_track()


class NonFiniteRobustnessTests(unittest.TestCase):
    def test_inf_sample_refuses_instead_of_crashing(self):
        bad = list(CLEAN)
        bad[5000] = float('inf')
        detail = ac.detect_bpm_detailed(tuple(bad))  # was ZeroDivisionError pre-fix
        self.assertIsNone(detail['bpm'])

    def test_nan_range_refuses(self):
        bad = list(CLEAN)
        for i in range(1000, 2000):
            bad[i] = float('nan')
        self.assertIsNone(ac.detect_bpm_detailed(tuple(bad))['bpm'])

    def test_all_nan_refuses(self):
        bad = tuple(float('nan') for _ in range(SR * 5))
        self.assertIsNone(ac.detect_bpm_detailed(bad)['bpm'])
        self.assertIsNone(ac.detect_key_segments([(0.0, bad)]))

    def test_bpm_from_segments_inf_window_does_not_crash(self):
        bad = list(CLEAN)
        bad[5000] = float('-inf')
        detail = ac.bpm_from_segments([(0.0, tuple(bad))])
        self.assertIsNone(detail['bpm'])

    def test_key_inf_segment_refuses_and_mixed_uses_finite(self):
        bad = list(CLEAN)
        bad[5000] = float('inf')
        self.assertIsNone(ac.detect_key_segments([(0.0, tuple(bad))]))
        clean_key = ac.detect_key_segments([(0.0, tuple(CLEAN))])
        mixed = ac.detect_key_segments([(0.0, tuple(bad)), (20.0, tuple(CLEAN))])
        self.assertEqual(mixed, clean_key)

    def test_clean_signal_unchanged(self):
        self.assertEqual(ac.detect_bpm_detailed(tuple(CLEAN))['bpm'], 128)

    def test_numpy_array_input_accepted(self):
        np = ac._numpy_or_none()
        if np is None:
            self.skipTest('numpy unavailable')
        arr = np.array(CLEAN)
        self.assertEqual(ac.detect_bpm_detailed(arr)['bpm'], 128)
        self.assertEqual(ac.detect_bpm(arr), 128)
        self.assertIsNone(ac.detect_bpm_detailed(np.array([]))['bpm'])


# Canonical Camelot wheel (public standard): major B-codes / minor A-codes.
CAMELOT_MAJOR = {'C': '8B', 'G': '9B', 'D': '10B', 'A': '11B', 'E': '12B', 'B': '1B',
                 'F#': '2B', 'C#': '3B', 'G#': '4B', 'D#': '5B', 'A#': '6B', 'F': '7B'}
CAMELOT_MINOR = {'A': '8A', 'E': '9A', 'B': '10A', 'F#': '11A', 'C#': '12A', 'G#': '1A',
                 'D#': '2A', 'A#': '3A', 'F': '4A', 'C': '5A', 'G': '6A', 'D': '7A'}


class CamelotTests(unittest.TestCase):
    def test_full_wheel_major(self):
        for tonic, code in CAMELOT_MAJOR.items():
            self.assertEqual(ac.camelot_key(tonic), code, tonic)

    def test_full_wheel_minor(self):
        for tonic, code in CAMELOT_MINOR.items():
            self.assertEqual(ac.camelot_key(tonic + 'm'), code, tonic + 'm')

    def test_relative_major_minor_share_number(self):
        pairs = [('C', 'Am'), ('G', 'Em'), ('D', 'Bm'), ('A', 'F#m'), ('E', 'C#m'), ('F', 'Dm')]
        for major, minor in pairs:
            self.assertEqual(ac.camelot_key(major)[:-1], ac.camelot_key(minor)[:-1])

    def test_invalid_inputs_return_none(self):
        for bad in (None, '', 'H', 'Cmaj7', 'c', 'Am7', 'C m', 8, ['C']):
            self.assertIsNone(ac.camelot_key(bad), repr(bad))

    def test_metadata_args_carry_camelot_additively(self):
        args = ac._metadata_args({'key': 'Am'}, 'flac')
        self.assertIn('INITIALKEY=Am', args)
        self.assertIn('camelot=8A', args)
        args_mp3 = ac._metadata_args({'key': 'C#'}, 'mp3')
        self.assertIn('TKEY=C#', args_mp3)
        self.assertIn('camelot=3B', args_mp3)
        self.assertNotIn('camelot=None', args_mp3)
        self.assertFalse(any('camelot' in a for a in ac._metadata_args({}, 'flac')))

    def test_wav_id3_tag_carries_camelot_txxx(self):
        tag = ac.wav_id3_tag({'key': 'Am'}, None)
        self.assertIn(b'TXXX', tag)
        self.assertIn(b'camelot\x008A', tag)
        self.assertIn(b'TKEY', tag)


if __name__ == '__main__':
    unittest.main()
