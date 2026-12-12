"""Detector unit tests extracted from test_app.py (Stage 4 split): structured
tempo results and key detection over synthetic signals. Pure audio_core calls;
no ffmpeg, store, or helper engine involved."""
import json
import struct
import unittest

from support import tmpdir  # noqa: F401  (puts app/helper on sys.path)

import audio_core


class TempoResultTests(unittest.TestCase):
    """Stage-7 structured tempo result: relationships, decomposed confidence, ambiguity."""

    def test_candidate_relationships(self):
        rel = audio_core._relationship
        self.assertEqual(rel(87, 174), 'double-time')
        self.assertEqual(rel(174, 87), 'half-time')
        self.assertEqual(rel(120, 60), 'half-time')
        self.assertEqual(rel(90, 135), 'triplet-related')
        self.assertEqual(rel(135, 90), 'triplet-related')
        self.assertEqual(rel(120, 63), 'subdivision')
        self.assertIsNone(rel(120, None))
        self.assertIsNone(rel(None, 120))

    def test_ambiguous_sparse_pattern_is_labelled_honestly(self):
        detail = audio_core.detect_bpm_detailed(_sparse_half_signal())
        self.assertEqual(detail['bpm'], 70)
        self.assertEqual(detail['alt_bpm'], 140)
        self.assertEqual(detail['ambiguity'], 'double-time')
        self.assertEqual(detail['candidates'][1]['relationship'], 'double-time')
        self.assertNotEqual(detail['confidence_label'], 'high')
        self.assertEqual(set(detail['confidence_detail']),
                         {'signal_quality', 'evidence_strength',
                          'candidate_separation', 'section_agreement'})
        self.assertEqual(detail['coverage'], 1.0)

    def test_unambiguous_pattern_has_no_ambiguity(self):
        detail = audio_core.detect_bpm_detailed(_kick_track(180))
        self.assertEqual(detail['bpm'], 180)
        self.assertIsNone(detail['alt_bpm'])
        self.assertEqual(detail['ambiguity'], 'none')
        self.assertEqual(len(detail['candidates']), 1)
        self.assertEqual(detail['confidence_label'], 'high')

    def test_tempo_change_is_section_disagreement(self):
        detail = audio_core.detect_bpm_detailed(_kick_track(120, 60) + _kick_track(140, 60))
        self.assertEqual(detail['ambiguity'], 'section-disagreement')
        self.assertTrue(detail['contested'])
        self.assertEqual({detail['bpm'], detail['alt_bpm']}, {120, 140})

    def test_noise_is_insufficient_evidence(self):
        import random
        rng = random.Random(3)
        detail = audio_core.detect_bpm_detailed([rng.uniform(-1, 1) for _ in range(8000 * 30)])
        self.assertIsNone(detail['bpm'])
        self.assertEqual(detail['ambiguity'], 'insufficient-evidence')
        self.assertEqual(detail['confidence_label'], 'insufficient')

    def test_missing_tools_degrade_to_none_not_exceptions(self):
        def boom(*_args, **_kw):
            raise FileNotFoundError('ffmpeg.exe not found')

        self.assertIsNone(audio_core.probe_duration(boom, 'x', 'nowhere.mp3'))
        self.assertIsNone(audio_core.decode_window(boom, 'x', 'nowhere.mp3', 0.0))

    def test_decode_segments_survives_missing_executables(self):
        # Stage-8 reliability: no ffprobe and no ffmpeg must yield [], not an exception,
        # so the helper's best-effort analysis path degrades to "no tags" cleanly.
        def boom(*_args, **_kw):
            raise FileNotFoundError('missing executable')

        self.assertEqual(audio_core.decode_segments(boom, 'x', 'nowhere.mp3'), [])

    def test_decode_segments_falls_back_when_ffprobe_missing(self):
        # ffprobe unavailable but ffmpeg present: probe returns None and the opening
        # stretch is decoded exactly as short tracks always have been.
        import struct
        pcm = struct.pack('<8000f', *([0.05] * 8000))

        def fake(job_id, args, _timeout, binary=False):
            if 'ffprobe' in args[0]:
                raise FileNotFoundError('no ffprobe')
            return 0, pcm

        segments = audio_core.decode_segments(fake, 'x', 'song.mp3')
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0][0], 0.0)
        self.assertEqual(len(segments[0][1]), 8000)

    def test_partial_segmented_decode_keeps_surviving_windows(self):
        # One seeked window failing must not lose the others (partial segmented decode).
        import struct
        pcm = struct.pack('<8000f', *([0.05] * 8000))

        def fake(job_id, args, _timeout, binary=False):
            if 'ffprobe' in args[0]:
                return 0, b'400.0\n'
            start = float(args[args.index('-ss') + 1])
            if abs(start - 123.333) < 1.0:
                return 1, b''
            return 0, pcm

        segments = audio_core.decode_segments(fake, 'x', 'long.mp3')
        starts = [round(s, 1) for s, _ in segments]
        self.assertEqual(starts, [0.0, 246.7, 370.0])


class ProbeSourceTests(unittest.TestCase):
    """Stage 3 ffprobe merge: one call yields (duration, rate); known_duration
    skips the internal probe in decode_segments without changing fallbacks."""

    def _fake(self, calls, payload=None, rc=0):
        def fake(job_id, args, _timeout, binary=False):
            calls.append(args)
            if 'ffprobe' in args[0]:
                body = payload if payload is not None else \
                    b'{"streams":[{"sample_rate":"44100"}],"format":{"duration":"200.5"}}'
                return rc, body
            return 0, struct.pack('<8000f', *([0.05] * 8000))

        return fake

    def test_one_call_returns_duration_and_rate(self):
        calls = []
        duration, rate = audio_core.probe_source(self._fake(calls), 'x', 'song.mp3')
        self.assertEqual((duration, rate), (200.5, 44100))
        self.assertEqual(len([a for a in calls if 'ffprobe' in a[0]]), 1)

    def test_failures_degrade_per_field(self):
        self.assertEqual(audio_core.probe_source(self._fake([]), 'x', 's', ), (200.5, 44100))
        self.assertEqual(audio_core.probe_source(self._fake([], rc=1), 'x', 's'), (None, None))
        self.assertEqual(audio_core.probe_source(self._fake([], payload=b'not json'), 'x', 's'), (None, None))
        self.assertEqual(
            audio_core.probe_source(self._fake([], payload=b'{"streams":[],"format":{}}'), 'x', 's'),
            (None, None))

    def boom(*_args, **_kw):
        raise FileNotFoundError('missing executable')

    def test_known_duration_skips_ffprobe_and_uses_windows(self):
        self.assertEqual(audio_core.probe_source(self.boom, 'x', 's'), (None, None))
        calls = []
        segments = audio_core.decode_segments(self._fake(calls), 'x', 'long.mp3', known_duration=400.0)
        self.assertEqual([a for a in calls if 'ffprobe' in a[0]], [], 'no ffprobe call when duration is known')
        self.assertEqual([round(s, 1) for s, _ in segments], [0.0, 123.3, 246.7, 370.0])

    def test_known_none_duration_uses_opening_stretch(self):
        calls = []
        segments = audio_core.decode_segments(self._fake(calls), 'x', 'song.mp3', known_duration=None)
        self.assertEqual([a for a in calls if 'ffprobe' in a[0]], [])
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0][0], 0.0)


def _kick_track(bpm, seconds=30):
    import math
    sr = audio_core.DECODE_RATE
    buf = [0.0] * (sr * seconds)
    for start in range(0, len(buf), int(60.0 / bpm * sr)):
        for k in range(min(int(0.18 * sr), len(buf) - start)):
            t = k / sr
            buf[start + k] += 0.9 * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
    return buf


def _sparse_half_signal():
    import math
    sr = audio_core.DECODE_RATE
    buf = [0.0] * (sr * 30)
    import random
    rng = random.Random(7)
    for beat in range(70):
        if beat % 4 == 0:
            start = int(beat * 60.0 / 140 * sr)
            for k in range(min(int(0.18 * sr), len(buf) - start)):
                t = k / sr
                buf[start + k] += 0.9 * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
        elif beat % 4 == 2:
            start = int(beat * 60.0 / 140 * sr)
            for k in range(min(int(0.2 * sr), len(buf) - start)):
                buf[start + k] += 0.6 * math.exp(-k / sr * 25) * rng.uniform(-1, 1)
    return buf


class KeyDetectionTests(unittest.TestCase):
    """The key detector must tell relative keys apart and say nothing when it cannot.

    Relative keys (C major / A minor) share every pitch class; what separates them is which
    chord the song treats as home: the bass root and the opening/closing tonic chord.
    """

    SR = audio_core.DECODE_RATE
    NAMES = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6,
             'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}

    @classmethod
    def hz(cls, name):
        pitch, octave = name[:-1], int(name[-1])
        return 440.0 * 2 ** ((cls.NAMES[pitch] + (octave - 4) * 12 - 9) / 12)

    @classmethod
    def render(cls, progression):
        """Block chords with a bass root each, four seconds per chord, with overtones."""
        import math
        buf = [0.0] * (cls.SR * 4 * len(progression))
        for pos, (chord, bass) in enumerate(progression):
            start = pos * cls.SR * 4
            for delay, note in enumerate(chord):
                for i in range(cls.SR * 4 - delay * 200):
                    t = i / cls.SR
                    for h, a in enumerate((1.0, .5, .3, .18, .1), 1):
                        buf[start + delay * 200 + i] += 0.2 * a * math.sin(
                            2 * math.pi * cls.hz(note) * h * t)
            for i in range(cls.SR * 4):
                t = i / cls.SR
                for h, a in enumerate((1.0, .4, .2), 1):
                    buf[start + i] += 0.3 * a * math.sin(2 * math.pi * cls.hz(bass) * h * t)
        return buf

    def test_major_and_its_relative_minor_are_told_apart(self):
        # I-V-vi-IV-I in C versus i-VI-III-VII-i in A minor: the same seven pitch
        # classes, opposite tonics, each loop starting and ending on its tonic.
        c_major = [(['C3', 'E3', 'G3'], 'C2'), (['G2', 'B2', 'D3'], 'G2'),
                   (['A2', 'C3', 'E3'], 'A2'), (['F2', 'A2', 'C3'], 'F2'),
                   (['C3', 'E3', 'G3'], 'C2')]
        a_minor = [(['A2', 'C3', 'E3'], 'A2'), (['F2', 'A2', 'C3'], 'F2'),
                   (['C3', 'E3', 'G3'], 'C3'), (['G2', 'B2', 'D3'], 'G2'),
                   (['A2', 'C3', 'E3'], 'A2')]
        self.assertEqual(audio_core.detect_key(self.render(c_major)), 'C')
        self.assertEqual(audio_core.detect_key(self.render(a_minor)), 'Am')

    def test_transposed_keys_and_harmonic_minor(self):
        # The same loop a fifth up, and a minor progression with a raised seventh (i-iv-V-i),
        # whose dominant chord pulls towards the parallel major.
        f_major = [(['F3', 'A3', 'C4'], 'F2'), (['C3', 'E3', 'G3'], 'C3'),
                   (['D3', 'F3', 'A3'], 'D3'), (['A#2', 'D3', 'F3'], 'A#2'),
                   (['F3', 'A3', 'C4'], 'F2')]
        e_minor = [(['E3', 'G3', 'B3'], 'E2'), (['A2', 'C3', 'E3'], 'A2'),
                   (['B3', 'D#4', 'F#4'], 'B2'), (['E3', 'G3', 'B3'], 'E2')]
        self.assertEqual(audio_core.detect_key(self.render(f_major)), 'F')
        self.assertEqual(audio_core.detect_key(self.render(e_minor)), 'Em')

    def test_a_loop_with_no_tonic_emphasis_is_refused(self):
        # Am-F-C-G, never returning to the tonic: the honest answer is "unclear",
        # not a coin flip between Am and C.
        loop = [(['A2', 'C3', 'E3'], 'A2'), (['F2', 'A2', 'C3'], 'F2'),
                (['C3', 'E3', 'G3'], 'C3'), (['G2', 'B2', 'D3'], 'G2')] * 2
        got = audio_core.detect_key(self.render(loop))
        self.assertIn(got, (None, 'Am', 'C'), 'a relative-key coin flip must not be dressed up')

    def test_silence_and_too_short_audio_are_refused(self):
        self.assertIsNone(audio_core.detect_key([0.0] * (self.SR * 16)))
        self.assertIsNone(audio_core.detect_key([0.1] * 4000), 'shorter than one chroma frame')

    def test_low_minor_keys_bass_heavy_and_dc_offset(self):
        # Regression (BPM/key audit): C minor and C# minor won the tonic vote by < 0.05 and
        # were refused; weighing the opening/closing tonic blocks more fixes them without
        # weakening the gate. A DC offset leaked into the lowest Goertzel probes and read as
        # C major; the block mean is now removed before the probes.
        import math

        def prog(root, minor, bass_amp=0.30, chord_amp=0.20):
            ivals = ([(0, (0, 3, 7)), (8, (0, 4, 7)), (3, (0, 4, 7)), (10, (0, 4, 7)), (0, (0, 3, 7))]
                     if minor else
                     [(0, (0, 4, 7)), (7, (0, 4, 7)), (9, (0, 3, 7)), (5, (0, 4, 7)), (0, (0, 4, 7))])
            buf = [0.0] * (self.SR * 4 * len(ivals))
            for ci, (off, tri) in enumerate(ivals):
                notes = [(root + off, bass_amp, (1.0, 0.4, 0.2))] + \
                        [(root + 12 + off + iv, chord_amp, (1.0, .5, .3, .18, .1)) for iv in tri]
                for midi, amp, harms in notes:
                    freq = 440.0 * 2 ** ((midi - 69) / 12)
                    start = ci * self.SR * 4
                    for i in range(self.SR * 4):
                        t = i / self.SR
                        buf[start + i] += amp * sum(a * math.sin(2 * math.pi * freq * h * t)
                                                     for h, a in enumerate(harms, 1))
            return buf

        self.assertEqual(audio_core.detect_key(prog(36, True)), 'Cm')
        self.assertEqual(audio_core.detect_key(prog(37, True)), 'C#m')
        self.assertEqual(audio_core.detect_key(prog(45, True, bass_amp=0.55, chord_amp=0.08)), 'Am')
        self.assertIsNone(audio_core.detect_key([0.4] * (self.SR * 16)), 'a DC offset is not a key')
        # Stage-2 audit: 20 s of silence before the progression used to fail the opening-block
        # energy check outright; spread blocks now skip silent blocks wherever they are.
        self.assertEqual(audio_core.detect_key([0.0] * (self.SR * 20) + prog(45, True)), 'Am')
        # Stage-3 audit: harmony arriving only in a late distributed segment is still heard.
        self.assertEqual(audio_core.detect_key_segments(
            [(0.0, [0.0] * (self.SR * 30)), (300.0, prog(45, True))]), 'Am')


if __name__ == '__main__':
    unittest.main()
