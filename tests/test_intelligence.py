"""BMD 3.0 Prompt 7: intelligence pure DSP, persistence/cache, acoustic
duplicates, and host-method contracts. Subprocess seams are stubbed so the
suite runs in the fast tier; real-ffmpeg paths are covered by the benchmark
script in the standard/full environments."""
import json
import math
import unittest
from unittest import mock

from test_app import Base  # support.py puts app/helper on sys.path first

import intelligence
import native_host


def _chord_samples(root_pc=0, blocks=8, block_seconds=4):
    samples = []
    rate = 8000
    roots = [root_pc, (root_pc + 9) % 12, (root_pc + 5) % 12, (root_pc + 7) % 12]
    modes = ['major', 'minor', 'major', 'major']
    for b in range(blocks):
        triad = [0, 4, 7] if modes[b % 4] == 'major' else [0, 3, 7]
        for i in range(block_seconds * rate):
            t = i / rate
            value = 0.0
            for pc in triad:
                freq = 440.0 * 2 ** (((roots[b % 4] + pc) % 12 - 9) / 12)
                value += 0.3 * math.sin(2 * math.pi * freq * t) + 0.1 * math.sin(4 * math.pi * freq * t)
            samples.append(value * 0.4)
    return samples


class PureDspTests(unittest.TestCase):
    def test_clipping_classification(self):
        clean = intelligence.clip_stats([int(12000 * math.sin(i / 7)) for i in range(8000)])
        self.assertEqual(clean['classification'], 'none')
        hard = intelligence.clip_stats([32767 if i % 50 < 20 else 1000 for i in range(8000)])
        self.assertEqual(hard['classification'], 'present')
        self.assertGreater(hard['max_clip_run'], 10)
        touch = intelligence.clip_stats([32767] + [0] * 7999)
        self.assertEqual(touch['classification'], 'suspected')
        self.assertEqual(touch['clipped_samples'], 1)

    def test_silence_parse(self):
        text = ('silence_start: 0.001\nsilence_end: 1.510 | silence_duration: 1.509\n'
                'silence_start: 28.0\nsilence_end: 30.0 | silence_duration: 2.0\n')
        info = intelligence.parse_silence(text, 30.0)
        self.assertAlmostEqual(info['silence_ratio'], (1.509 + 2.0) / 30.0, places=4)
        self.assertAlmostEqual(info['leading_silence_sec'], 1.510, places=3)  # end of the first interval
        self.assertEqual(info['silence_intervals'], 2)
        self.assertEqual(intelligence.parse_silence('', 30.0)['silence_intervals'], 0)

    def test_spectral_ordering(self):
        def sine(freq, rate=22050):
            return [0.5 * math.sin(2 * math.pi * freq * i / rate) for i in range(rate)]
        low = intelligence.spectral_summary(intelligence.band_energies([sine(440)]))
        high = intelligence.spectral_summary(intelligence.band_energies([sine(4000)]))
        self.assertLess(low['centroid_hz'], high['centroid_hz'])
        self.assertEqual(len(low['band_energies']), 9)
        self.assertAlmostEqual(sum(low['band_energies']), 1.0, places=5)

    def test_fingerprint_identical_vs_transposed(self):
        seg_a = [(0.0, _chord_samples(0))]
        seg_b = [(0.0, _chord_samples(0))]
        seg_c = [(0.0, _chord_samples(2))]
        fa = intelligence.fingerprint_from_segments(seg_a)['blocks']
        fb = intelligence.fingerprint_from_segments(seg_b)['blocks']
        fc = intelligence.fingerprint_from_segments(seg_c)['blocks']
        self.assertGreaterEqual(len(fa), 4)
        self.assertEqual(intelligence.fingerprint_similarity(fa, fb), 1.0)
        self.assertLess(intelligence.fingerprint_similarity(fa, fc), 0.5)


class AnalyseTrackTests(Base):
    def _track(self, name='intel.flac'):
        path = self.out / name
        path.write_bytes(b'x' * 4096)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size,
                                    'title': 'Intel', 'format': 'flac',
                                    'duration_sec': 32.0, 'file_mtime': path.stat().st_mtime})
        return self.store.track_get(tid)

    def _patched(self, probe_calls):
        def fake_probe(path):
            probe_calls.append(str(path))
            return {'codec': 'flac', 'bit_rate_kbps': 900, 'sample_rate': 44100, 'channels': 2, 'duration_sec': 32.0}

        def fake_iter(path, rate, max_seconds=None, channels=1, deadline_seconds=None):
            if rate == intelligence.SPECTRAL_RATE:
                return iter([int(8000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(min(22050, int((max_seconds or 1) * rate)))])
            return iter([int(9000 * math.sin(i / 11)) for i in range(44100)])

        return [
            mock.patch.object(intelligence, '_probe_streams', fake_probe),
            mock.patch.object(intelligence, '_iter_pcm16', fake_iter),
            mock.patch.object(intelligence, '_run_silencedetect',
                              return_value='silence_start: 0\nsilence_end: 1.0 | silence_duration: 1.0\n'),
            mock.patch.object(intelligence, '_run_loudnorm',
                              return_value={'measured_I': -16.4, 'measured_TP': -1.3}),
            mock.patch('audio_core.decode_segments',
                       return_value=[(0.0, _chord_samples(0))]),
        ]

    def test_analyse_persists_mirrors_and_caches(self):
        import contextlib
        track = self._track()
        probe_calls = []
        patches = self._patched(probe_calls)
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            report = intelligence.analyse_track(track)
            again = intelligence.analyse_track(track)
        self.assertTrue(again.get('cached'), 'unchanged file is served from the stored report')
        self.assertEqual(len(probe_calls), 1, 'the file was probed/decoded exactly once')
        self.assertEqual(report['loudness_lufs'], -16.4)
        self.assertEqual(report['true_peak_dbtp'], -1.3)
        self.assertEqual(report['algo_version'], intelligence.ALGO_VERSION)
        self.assertIn('indicators', report)
        self.assertTrue(report['fingerprint']['blocks'])
        mirror = self.store.track_get(track['id'])
        self.assertEqual(mirror['loudness_lufs'], -16.4)
        self.assertEqual(mirror['analysis_version'], intelligence.ALGO_VERSION)
        self.assertIsNotNone(mirror['analysed_at'])
        self.assertEqual(mirror['clipping'], 'none')
        latest = self.store.latest_analysis_report(track['id'])
        self.assertEqual(latest['source_size'], track['size'])
        # Forced re-analysis re-runs the seams.
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            forced = intelligence.analyse_track(track, force=True)
        self.assertEqual(len(probe_calls), 2)
        self.assertNotIn('cached', forced)

    def test_analyse_rejects_outside_paths(self):
        outside = self.tmp / 'outside.flac'
        outside.write_bytes(b'x' * 100)
        tid = self.store.track_put({'path': str(outside), 'size': 100, 'title': 'X', 'format': 'flac'})
        with self.assertRaises(ValueError):
            intelligence.analyse_track(self.store.track_get(tid))

    def test_host_report_and_analyse_contract(self):
        track = self._track()
        with self.assertRaises(ValueError):
            native_host.dispatch('intelligence.report', {'id': track['id']})
        with self.assertRaises(ValueError):
            native_host.dispatch('intelligence.report', {'id': 'nope'})
        import contextlib
        with contextlib.ExitStack() as stack:
            for patch in self._patched([]):
                stack.enter_context(patch)
            report = native_host.dispatch('intelligence.analyse', {'id': track['id']})
        self.assertEqual(report['algo_version'], intelligence.ALGO_VERSION)
        stored = native_host.dispatch('intelligence.report', {'id': track['id']})
        self.assertEqual(stored['loudness_lufs'], -16.4)


class AcousticDuplicateTests(Base):
    def _fingerprinted(self, name, blocks, content=b'x' * 500):
        path = self.out / name
        path.write_bytes(content)
        tid = self.store.track_put({'path': str(path), 'size': len(content), 'title': name,
                                    'format': 'flac', 'duration_sec': 32.0})
        self.store.save_analysis_report(tid, intelligence.ALGO_VERSION,
                                        {'fingerprint': {'version': 1, 'blocks': blocks}},
                                        mirror={'fingerprint': json.dumps({'version': 1, 'blocks': blocks})})
        return tid

    def test_acoustic_match_groups_identical_fingerprints_only(self):
        import library_service
        blocks = [[i * 4, (i * 3) % 12, (i * 3 + 4) % 12, 5] for i in range(8)]
        other = [[o, (o + 5) % 12, (o + 9) % 12, 5] for o in range(8)]
        a = self._fingerprinted('a.flac', blocks, b'a' * 500)
        b = self._fingerprinted('b.flac', blocks, b'b' * 600)
        c = self._fingerprinted('c.flac', other, b'c' * 700)
        groups = library_service.find_duplicates(self.store)['groups']
        acoustic = [g for g in groups if g['class'] == 'acoustic_match']
        self.assertEqual(len(acoustic), 1)
        self.assertEqual(set(acoustic[0]['track_ids']), {a, b})
        self.assertNotIn(c, acoustic[0]['track_ids'])


if __name__ == '__main__':
    unittest.main()


class ReviewRegressionTests(unittest.TestCase):
    def test_fingerprint_single_overlap_never_scores_perfect(self):
        # C2: 4-block vs 7-block fingerprints sharing only an edge block must not match.
        a = [[i, 0, 4, 5] for i in range(4)]
        b = [[0, 9, 2, 5], [1, 9, 2, 5], [2, 9, 2, 5], [3, 0, 4, 5],
             [4, 9, 2, 5], [5, 9, 2, 5], [6, 9, 2, 5]]
        self.assertLess(intelligence.fingerprint_similarity(a, b), 0.95)

    def test_trailing_silence_only_when_silence_runs_to_eof(self):
        text = 'silence_start: 28.0' + chr(10) + 'silence_end: 30.0 | silence_duration: 2.0' + chr(10)
        self.assertEqual(intelligence.parse_silence(text, 180.0)['trailing_silence_sec'], 0.0)
        self.assertEqual(intelligence.parse_silence(text, 30.0)['trailing_silence_sec'], 2.0)
        leading = intelligence.parse_silence('silence_start: 0.5' + chr(10) + 'silence_end: 2.5 | silence_duration: 2.0' + chr(10), 30.0)
        self.assertEqual(leading['leading_silence_sec'], 2.5)


class StalledDecodeTests(unittest.TestCase):
    """Post-3.0 review F2: a stalled ffmpeg must hit the stream deadline and
    raise TimeoutError instead of wedging the threaded lane forever. Both PCM
    seams (intelligence._iter_pcm16 and helper._iter_pcm16_samples) are timed."""

    class _StalledStdout:
        def read(self, _n=-1):
            import time as _time
            _time.sleep(30)
            return b''

        def close(self):
            pass

    class _FakeProc:
        def __init__(self):
            self.stdout = StalledDecodeTests._StalledStdout()
            self.killed = False

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

        def wait(self, timeout=None):
            if not self.killed:
                # Behave like a real hung process: honour the timeout (capped
                # so the test stays fast), then raise TimeoutExpired.
                import subprocess as _sp
                import time as _time
                _time.sleep(min(timeout or 0, 2))
                raise _sp.TimeoutExpired('ffmpeg-fake', timeout)
            return -9

    def test_intelligence_pcm_stream_deadline_fires(self):
        import time as _time
        fake = self._FakeProc()
        started = _time.monotonic()
        with mock.patch.object(intelligence.core, 'tool', return_value='ffmpeg-fake'), \
                mock.patch.object(intelligence.subprocess, 'Popen', return_value=fake):
            with self.assertRaises(TimeoutError):
                list(intelligence._iter_pcm16('whatever.flac', 8000, deadline_seconds=0.3))
        self.assertLess(_time.monotonic() - started, 10, 'deadline did not fire promptly')
        self.assertTrue(fake.killed, 'stalled process must be killed on expiry')

    def test_helper_pcm_stream_deadline_fires(self):
        import time as _time
        fake = self._FakeProc()
        started = _time.monotonic()
        with mock.patch.object(intelligence.core, 'tool', return_value='ffmpeg-fake'), \
                mock.patch.object(intelligence.core.subprocess, 'Popen', return_value=fake):
            with self.assertRaises(TimeoutError):
                list(intelligence.core._iter_pcm16_samples('whatever.flac', deadline_seconds=0.3))
        self.assertLess(_time.monotonic() - started, 10, 'deadline did not fire promptly')
        self.assertTrue(fake.killed, 'stalled process must be killed on expiry')


class FailureHandlingTests(Base):
    def test_failed_sections_are_recorded_and_never_cached(self):
        import contextlib
        tid = self.store.track_put({'path': str(self.out / 'x.flac'), 'size': 10, 'title': 'X', 'format': 'flac'})
        (self.out / 'x.flac').write_bytes(b'x' * 10)
        track = self.store.track_get(tid)
        calls = []

        def boom(path):
            calls.append(1)
            raise RuntimeError('ffmpeg exploded')

        patches = [
            mock.patch.object(intelligence, '_probe_streams', boom),
            mock.patch.object(intelligence, '_run_loudnorm', boom),
            mock.patch.object(intelligence, '_run_silencedetect', boom),
            mock.patch.object(intelligence, '_iter_pcm16', lambda *a, **k: iter(())),
            mock.patch('audio_core.decode_segments', return_value=[]),
        ]
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            report = intelligence.analyse_track(track)
            again = intelligence.analyse_track(track)
        self.assertIn('loudness_error', report)
        self.assertNotIn('cached', again, 'a report with section errors must never be served from cache')
        self.assertGreaterEqual(len(calls), 2, 'the retry actually re-ran the sections')

    def test_mirror_whitelist_and_unknown_track_save(self):
        tid = self.store.track_put({'path': str(self.out / 'y.flac'), 'size': 10, 'title': 'Y', 'format': 'flac'})
        with self.assertRaises(ValueError):
            self.store.save_analysis_report(tid, 'v1', {'source_size': 10}, mirror={'path; DROP TABLE tracks': 1})
        with self.assertRaises(KeyError):
            self.store.save_analysis_report('f' * 32, 'v1', {'source_size': 10}, mirror={'loudness_lufs': -16.0})


class RealSeamTests(Base):
    @unittest.skipUnless(__import__('shutil').which('ffmpeg') and __import__('shutil').which('ffprobe'),
                         'ffmpeg/ffprobe not available (runs in CI standard tier)')
    def test_real_ffmpeg_seams_populate_loudness_bpmkey_and_fingerprint(self):
        import wave
        path = self.out / 'real.wav'
        samples = _chord_samples(0, blocks=8)
        with wave.open(str(path), 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            import array as _array
            wf.writeframes(_array.array('h', [int(max(-1, min(1, s)) * 32767) for s in samples]).tobytes())
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': 'Real',
                                    'format': 'wav', 'file_mtime': path.stat().st_mtime})
        report = intelligence.analyse_track(self.store.track_get(tid))
        self.assertIsNotNone(report.get('loudness_lufs'), report)
        self.assertIn('bpm_key', report, report)
        self.assertTrue(report.get('fingerprint', {}).get('blocks'))
        self.assertNotIn('bpm_key_error', report)


class BandTablePinTests(unittest.TestCase):
    def test_dashboard_band_table_matches_intelligence_bands(self):
        # Prompt 7 S5: the dashboard duplicates _BANDS for display; pin them equal.
        import re as _re
        from pathlib import Path as _P
        js = (_P(__file__).resolve().parents[1] / 'app' / 'extension' / 'dashboard.js').read_text(encoding='utf-8')
        line = next((ln for ln in js.splitlines() if 'const bands' in ln), '')
        self.assertTrue(line, 'dashboard band table not found')
        js_bands = [(int(a), int(b)) for a, b in _re.findall(r'\[(\d+),(\d+)\]', line)]
        self.assertEqual(js_bands, list(intelligence._BANDS))
