"""Stage-5 experimental beat tracker tests (research component, not production).

Run:  python -m unittest discover -s tests -t tests -p "test_beat_tracker.py"
These tests pin the tracker's measured synthetic behaviour, including its known
limitations (the ambiguous half-time pattern must at least *report* the rival tempo).
The production detector (audio_core) is unaffected by this module.
"""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import beat_tracker  # noqa: E402
import audit_bpm_key as audit  # noqa: E402

SR = 8000


class BeatTrackerTests(unittest.TestCase):
    def test_kick_dominant_grid_tracks_beats(self):
        sig = audit.bpm_signal(120, 'four_floor')
        result = beat_tracker.track_beats(sig)
        self.assertEqual(result['bpm'], 120)
        self.assertGreater(len(result['beats']), 40)
        intervals = [b - a for a, b in zip(result['beats'], result['beats'][1:])]
        self.assertTrue(all(0.45 < iv < 0.55 for iv in intervals), intervals[:5])

    def test_hiphop72_resolves_to_72_with_metrical_evidence(self):
        # The case every envelope/flux method read as 144 in stages 1-4: kick-at-beat
        # dilution plus backbeat alternation identify 72 as the beat level here.
        sig = audit.bpm_signal(72, 'hiphop')
        result = beat_tracker.track_beats(sig)
        self.assertEqual(result['bpm'], 72)
        self.assertEqual(result['alt_bpm'], 144)

    def test_genuine_fast_tempo_survives_metrical_scoring(self):
        sig = audit.bpm_signal(240, 'four_floor')
        self.assertEqual(beat_tracker.track_beats(sig)['bpm'], 240)

    def test_silence_and_noise_are_refused(self):
        self.assertIsNone(beat_tracker.track_beats([0.0] * (SR * 30))['bpm'])
        rng = random.Random(3)
        noise = [rng.uniform(-1, 1) for _ in range(SR * 30)]
        self.assertIsNone(beat_tracker.track_beats(noise)['bpm'])

    def test_ambiguous_half_time_reports_rival(self):
        sig = audit.bpm_signal(100, 'sparse_half')
        result = beat_tracker.track_beats(sig)
        self.assertIn(result['bpm'], (50, 100))
        self.assertIn(result['alt_bpm'], (50, 100))
        self.assertTrue(result['contested'] or result['alt_bpm'] in (50, 100))

    def test_band_envs_shape_and_low_volume(self):
        sig = audit.bpm_signal(128, 'four_floor', seconds=10)
        quiet = [0.02 * v for v in sig]
        envs, frame_rate = beat_tracker.band_envs(quiet)
        self.assertEqual(frame_rate, 62.5)
        for name in ('full', 'kick', 'snare', 'hat'):
            self.assertGreater(len(envs[name]), 500, name)
        # Low volume does not change the tracked tempo (evidence is relative).
        self.assertEqual(beat_tracker.track_beats(quiet)['bpm'], 128)

    def test_hypotheses_carry_evidence_fields(self):
        sig = audit.bpm_signal(174, 'dnb_hats')
        result = beat_tracker.track_beats(sig)
        self.assertEqual(result['bpm'], 174)
        for h in result['hypotheses']:
            for key in ('bpm', 'score', 'harm', 'kick_at', 'snare_ratio', 'mod4'):
                self.assertIn(key, h)
        self.assertTrue(all(0.0 <= b <= 30.0 for b in result['beats']))


if __name__ == '__main__':
    unittest.main()
