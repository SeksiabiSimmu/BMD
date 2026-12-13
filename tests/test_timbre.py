"""Stage-6 experimental timbre classifier tests (research component).

Pins the measured behaviour of timbre.classify_events on synthetic events:
clean isolated hits classify correctly for electronic kick / synth bass / snare,
silence produces no events, and in a mixed pattern every kick-labelled event
lands on a true kick. Known confusions (acoustic kick abstention, hat->snare,
bass-pluck decay) are documented in evaluations/BPM_KEY_AUDIT.md, not asserted as passes here.
"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import timbre  # noqa: E402
import timbre_experiment as exp  # noqa: E402


class TimbreClassifierTests(unittest.TestCase):
    def _near_first(self, kind):
        events = timbre.classify_events(exp.isolated(kind))
        near = [e for e in events if 0.9 < e['time'] < 1.3]
        return near[0] if near else None

    def test_isolated_events_classify(self):
        self.assertEqual(self._near_first('elec_kick')['label'], 'kick')
        self.assertEqual(self._near_first('synth_bass')['label'], 'bass')
        self.assertEqual(self._near_first('snare')['label'], 'snare')

    def test_silence_has_no_events(self):
        self.assertEqual(timbre.classify_events([0.0] * 8000 * 5), [])

    def test_mixed_kick_precision(self):
        buf, gt = exp.mixed_pattern()
        events = timbre.classify_events(buf)
        kicks = [e['time'] for e in events if e['label'] == 'kick']
        self.assertTrue(kicks)
        for t in kicks:
            self.assertTrue(any(abs(t - g) <= 0.07 for g in gt['kick']),
                            f'kick-labelled event at {t:.2f}s is not on a true kick')

    def test_score_envs_shape(self):
        sig = exp.isolated('elec_kick')
        per_class, band_envs, frame_rate = timbre.score_envs(sig)
        self.assertEqual(frame_rate, 62.5)
        self.assertEqual(set(per_class), {'kick', 'bass', 'snare', 'hat'})
        for env in per_class.values():
            self.assertEqual(len(env), len(band_envs['full']))
        self.assertGreater(max(per_class['kick']), 0.3)

    def test_noise_events_are_sparse_and_abstainable(self):
        rng = random.Random(1)
        noise = [rng.uniform(-0.5, 0.5) for _ in range(8000 * 10)]
        events = timbre.classify_events(noise)
        # White noise must not produce a confident kick stream.
        confident_kicks = [e for e in events
                           if e['label'] == 'kick' and e['scores']['kick'] > 0.6]
        self.assertLess(len(confident_kicks), 5)


if __name__ == '__main__':
    unittest.main()
