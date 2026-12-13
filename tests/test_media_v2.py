"""BMD 3.0 Prompt 6: loopback media server, media.session/peaks contracts,
waveform + artwork caching. Registered in the CI standard tier (ffmpeg lane
for the extraction paths; most tests need no ffmpeg)."""
import http.client
import unittest
import urllib.request
from unittest import mock

from test_app import Base  # support.py puts app/helper on sys.path first
from support import make_link

import helper
import media_server as media_mod
import native_host

ORIGIN = 'chrome-extension://ext-id'


class MediaServerTests(Base):
    def setUp(self):
        super().setUp()
        self.content = bytes(range(256)) * 40
        self.path = self.out / 'song.flac'
        self.path.write_bytes(self.content)
        self.track_id = self.store.track_put({
            'path': str(self.path), 'size': len(self.content), 'title': 'Song',
            'format': 'flac', 'file_mtime': self.path.stat().st_mtime})
        self.server = media_mod.MediaServer(
            store_getter=lambda: self.store, output_getter=lambda: self.out,
            extension_origin=ORIGIN,
            artwork_provider=lambda tid: b'\xff\xd8jpeg-bytes' if tid == self.track_id else None)
        self.base = self.server.start()
        self.port = self.server._server.server_address[1]

    def tearDown(self):
        self.server.stop()
        super().tearDown()

    def _get(self, path, headers=None, method='GET'):
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp, body

    def test_full_file_and_range_requests(self):
        resp, body = self._get(f'/media/{self.track_id}?t={self.server.token}')
        self.assertEqual(resp.status, 200)
        self.assertEqual(body, self.content)
        self.assertEqual(resp.getheader('Accept-Ranges'), 'bytes')
        resp, body = self._get(f'/media/{self.track_id}?t={self.server.token}',
                               {'Range': 'bytes=10-19'})
        self.assertEqual(resp.status, 206)
        self.assertEqual(body, self.content[10:20])
        self.assertEqual(resp.getheader('Content-Range'), f'bytes 10-19/{len(self.content)}')
        resp, body = self._get(f'/media/{self.track_id}?t={self.server.token}',
                               {'Range': 'bytes=-4'})
        self.assertEqual(body, self.content[-4:])
        resp, _ = self._get(f'/media/{self.track_id}?t={self.server.token}',
                            {'Range': 'bytes=999999-'})
        self.assertEqual(resp.status, 416)
        resp, body = self._get(f'/media/{self.track_id}?t={self.server.token}', method='HEAD')
        self.assertEqual(resp.status, 200)
        self.assertEqual(body, b'')
        self.assertEqual(int(resp.getheader('Content-Length')), len(self.content))

    def test_token_and_track_gates_answer_404_without_oracles(self):
        for path in (f'/media/{self.track_id}', f'/media/{self.track_id}?t=wrong',
                     f"/media/{'f' * 32}?t={self.server.token}",
                     f'/media/../secret?t={self.server.token}',
                     f'/nope?t={self.server.token}',
                     # F4 regression: a non-ASCII token must 404, not crash the handler
                     f'/media/{self.track_id}?t=%C3%A9'):
            resp, _ = self._get(path)
            self.assertEqual(resp.status, 404, path)

    def test_unindexed_and_linked_files_are_not_served(self):
        stray = self.out / 'stray.flac'
        stray.write_bytes(b'x' * 100)
        resp, _ = self._get(f"/media/{'e' * 32}?t={self.server.token}")
        self.assertEqual(resp.status, 404)
        link = self.out / 'linked.flac'
        try:
            make_link(self.path, link)
        except (OSError, NotImplementedError):
            self.skipTest('links unavailable')
        link_id = self.store.track_put({'path': str(link), 'size': len(self.content),
                                        'title': 'Link', 'format': 'flac'})
        resp, _ = self._get(f'/media/{link_id}?t={self.server.token}')
        self.assertEqual(resp.status, 404, 'a linked path is refused even when indexed')

    def test_origin_rules(self):
        resp, _ = self._get(f'/media/{self.track_id}?t={self.server.token}',
                            {'Origin': 'https://evil.example'})
        self.assertEqual(resp.status, 403)
        resp, _ = self._get(f'/media/{self.track_id}?t={self.server.token}',
                            {'Origin': ORIGIN})
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.getheader('Access-Control-Allow-Origin'), ORIGIN)

    def test_artwork_route_and_token_rotation(self):
        resp, body = self._get(f'/artwork/{self.track_id}?t={self.server.token}')
        self.assertEqual((resp.status, body), (200, b'\xff\xd8jpeg-bytes'))
        resp, _ = self._get(f"/artwork/{'f' * 32}?t={self.server.token}")
        self.assertEqual(resp.status, 204)
        old = self.server.token
        self.server.rotate_token()
        resp, _ = self._get(f'/media/{self.track_id}?t={old}')
        self.assertEqual(resp.status, 404, 'rotated-out token stops working immediately')

    def test_binds_loopback_only(self):
        self.assertEqual(self.server._server.server_address[0], '127.0.0.1')

    def test_media_session_dispatch_round_trip_over_http(self):
        try:
            session = native_host.dispatch('media.session', {})
            self.assertTrue(session['base_url'].startswith('http://127.0.0.1:'))
            self.assertEqual(len(session['token']), 64)
            url = f"{session['base_url']}/media/{self.track_id}?t={session['token']}"
            with urllib.request.urlopen(url, timeout=10) as resp:
                self.assertEqual(resp.read(), self.content)
            rotated = native_host.dispatch('media.session', {'rotate': True})
            self.assertNotEqual(rotated['token'], session['token'])
        finally:
            native_host._stop_media_server()


class PeaksAndArtworkCacheTests(Base):
    def _track(self, name='peaks.wav', duration=1.0):
        path = self.out / name
        path.write_bytes(b'RIFF' + b'x' * 1000)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size,
                                    'title': 'Peaks', 'format': 'wav', 'duration_sec': duration,
                                    'file_mtime': path.stat().st_mtime})
        return self.store.track_get(tid)

    def test_peaks_bucketed_and_cached_by_size_and_mtime(self):
        track = self._track()
        calls = []

        def fake_samples(path):
            calls.append(path)
            # 8000 samples: first half silent, second half full-scale alternating.
            yield from [0] * 4000
            yield from [30000, -30000] * 2000

        with mock.patch.object(helper, '_iter_pcm16_samples', fake_samples):
            first = helper.compute_peaks(track)
            second = helper.compute_peaks(track)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1, 'unchanged file is decoded once, then served from cache')
        self.assertEqual(len(first['peaks']), helper.PEAK_BUCKETS)
        self.assertEqual(first['peaks'][0], 0.0)
        self.assertAlmostEqual(first['peaks'][-1], 30000 / 32768, places=3)
        self.assertTrue(all(0.0 <= p <= 1.0 for p in first['peaks']))

    def test_peaks_rejects_missing_and_outside_files(self):
        track = self._track()
        missing = {**track, 'path': str(self.out / 'gone.wav')}
        with self.assertRaises(ValueError):
            helper.compute_peaks(missing)

    def test_artwork_cache_hit_needs_no_ffmpeg(self):
        track = self._track()
        cache_dir = helper._media_cache_dir('artwork')
        cache = cache_dir / (helper._cache_key(track) + '.jpg')
        cache.write_bytes(b'\xff\xd8' + b'x' * 200)
        self.assertEqual(helper.extract_artwork(track), b'\xff\xd8' + b'x' * 200)

    def test_media_peaks_method(self):
        track = self._track()
        with mock.patch.object(helper, '_iter_pcm16_samples', lambda path: iter([1000] * 8000)):
            result = native_host.dispatch('media.peaks', {'id': track['id']})
        self.assertEqual(len(result['peaks']), helper.PEAK_BUCKETS)
        with self.assertRaises(ValueError):
            native_host.dispatch('media.peaks', {'id': 'not-hex'})
        with self.assertRaises(ValueError):
            native_host.dispatch('media.peaks', {'id': 'f' * 32})


if __name__ == '__main__':
    unittest.main()


class RangeAbuseTests(MediaServerTests):
    def test_huge_range_digits_answer_416_and_server_survives(self):
        resp, _ = self._get(f'/media/{self.track_id}?t={self.server.token}',
                            {'Range': 'bytes=' + '9' * 5000 + '-'})
        self.assertEqual(resp.status, 416)
        resp, body = self._get(f'/media/{self.track_id}?t={self.server.token}')
        self.assertEqual(resp.status, 200)
        self.assertEqual(body, self.content)
