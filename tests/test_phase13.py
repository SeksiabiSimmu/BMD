"""Phase 13 units: compact decode storage (array('f')) and finite-scan equivalence.

Synthetic fixtures only. Pins: decode returns are float32 arrays with values
identical to the previously unpacked tuples, detectors give identical results
on array vs tuple/list input, and the map-based finite scan refuses exactly
the same inputs as the generator version it replaced.
"""
import math
import struct
import sys
import unittest
from array import array

from support import tmpdir  # noqa: F401  (puts app/helper on sys.path)

import audio_core as ac

SR = ac.DECODE_RATE


def _pcm(values):
    return struct.pack(f'<{len(values)}f', *values)


def _fake_pcm(values):
    def fake(job_id, args, _timeout, binary=False):
        return 0, _pcm(values)
    return fake


class CompactDecodeTests(unittest.TestCase):
    def test_decode_mono_returns_compact_array(self):
        values = [0.05 * i / 100 for i in range(8000)]
        out = ac.decode_mono(_fake_pcm(values), 'x', 'song.mp3')
        self.assertIsInstance(out, array)
        self.assertEqual(out.typecode, 'f')
        self.assertEqual(len(out), 8000)
        self.assertEqual(list(out[:3]), list(struct.unpack_from('<3f', _pcm(values))))
        # tuple storage = pointer array + one float object per sample;
        # array('f') is 4 bytes/sample flat. Count both honestly.
        tuple_bytes = sys.getsizeof(tuple(values)) + sum(sys.getsizeof(v) for v in values)
        self.assertLess(sys.getsizeof(out) * 4, tuple_bytes)

    def test_decode_window_returns_compact_array(self):
        values = [0.01] * 8000
        out = ac.decode_window(_fake_pcm(values), 'x', 'song.mp3', 0.0)
        self.assertIsInstance(out, array)
        self.assertEqual(len(out), 8000)

    def test_decode_segments_carry_arrays(self):
        def fake(job_id, args, _timeout, binary=False):
            if 'ffprobe' in args[0]:
                raise FileNotFoundError('no ffprobe')
            return 0, _pcm([0.05] * 8000)

        segments = ac.decode_segments(fake, 'x', 'song.mp3')
        self.assertEqual(len(segments), 1)
        self.assertIsInstance(segments[0][1], array)

    def test_decode_mono_none_paths_unchanged(self):
        def boom(*_a, **_kw):
            raise OSError('missing ffmpeg')
        # decode_mono has no OSError guard by design (job runner raises); decode_window does.
        self.assertIsNone(ac.decode_window(boom, 'x', 'nowhere.mp3', 0.0))
        self.assertIsNone(ac.decode_mono(lambda *a, **k: (1, b''), 'x', 's.mp3'))


def kick_track(bpm=128.0, secs=12.0):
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


class ArrayEquivalenceTests(unittest.TestCase):
    def test_bpm_and_key_identical_on_array(self):
        values = kick_track()
        arr = array('f', values)
        self.assertEqual(ac.detect_bpm_detailed(arr)['bpm'],
                         ac.detect_bpm_detailed(list(values))['bpm'])
        self.assertEqual(ac.detect_bpm_detailed(arr)['bpm'], 128)
        self.assertEqual(ac.detect_key_segments([(0.0, arr)]),
                         ac.detect_key_segments([(0.0, tuple(values))]))

    def test_finite_scan_semantics(self):
        self.assertTrue(ac._all_finite([0.0, 1.5, -2.5]))
        self.assertTrue(ac._all_finite(array('f', [0.0, 1.5])))
        self.assertFalse(ac._all_finite([0.0, float('inf')]))
        self.assertFalse(ac._all_finite([0.0, float('nan')]))
        self.assertFalse(ac._all_finite(array('f', [float('nan')])) )


if __name__ == '__main__':
    unittest.main()
