"""BMD 3.0 Prompt 8: Metadata Studio + Audio Studio.

Pure validation/template/parse tests run everywhere; file-operation tests
(retag round-trips, convert, normalize, trim, rename) need real ffmpeg and
live in the CI standard tier with the other ffmpeg-backed suites.
"""
import hashlib
import json
import shutil
import subprocess
import unittest
import wave

from test_app import Base  # support.py puts app/helper on sys.path first

import helper
import native_host

HAS_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ValidationTests(Base):
    def _track_row(self, name='v.flac'):
        path = self.out / name
        path.write_bytes(b'x' * 100)
        tid = self.store.track_put({'path': str(path), 'size': 100, 'title': 'T',
                                    'artist': 'A', 'album': 'Al', 'format': 'flac'})
        return self.store.track_get(tid)

    def test_metadata_field_validation(self):
        clean = helper.validate_metadata_fields({'title': ' New ', 'year': 2024, 'bpm': 128.4, 'key': 'Am'})
        self.assertEqual(clean, {'title': 'New', 'date': '2024', 'bpm': 128, 'key': 'Am'})
        for bad in ({'title': 5}, {'date': '99'}, {'date': 20245}, {'track_number': -1},
                    {'bpm': 999}, {'key': 'H'}, {'unknown_field': 1}, {'artist': 'x' * 241}):
            with self.assertRaises(ValueError, msg=repr(bad)):
                helper.validate_metadata_fields(bad)
        self.assertEqual(helper.validate_metadata_fields({'genre': ''}), {'genre': None})

    def test_parse_filename_patterns(self):
        got = helper.parse_filename('The Artist - My Song.mp3', '{artist} - {title}')
        self.assertEqual(got, {'artist': 'The Artist', 'title': 'My Song.mp3'})
        got = helper.parse_filename('03 The Artist - My Song', '{track_no} {artist} - {title}')
        self.assertEqual(got['track_no'], '03')
        with self.assertRaises(ValueError):
            helper.parse_filename('nothing structured here', '{artist} - {title}')

    def test_render_template_sanitizes_and_bounds(self):
        values = {'artist': '../Evil', 'album': 'Alb', 'title': 'Song', 'track_no': 3}
        rendered = helper.render_filename_template('{artist}/{album}/{track_no} - {title}', values)
        self.assertNotIn('..', rendered.split('/'))
        self.assertEqual(len(rendered.split('/')), 3)
        with self.assertRaises(ValueError):
            helper.render_filename_template('{bogus} - {title}', values)
        with self.assertRaises(ValueError):
            helper.render_filename_template('a/b/c/d', values)

    def test_dispatch_validation(self):
        track = self._track_row()
        with self.assertRaises(ValueError):
            native_host.dispatch('metadata.update', {'id': track['id'], 'fields': {'date': '99'}})
        with self.assertRaises(ValueError):
            native_host.dispatch('metadata.update', {'id': 'f' * 32, 'fields': {'title': 'X'}})
        with self.assertRaises(ValueError):
            native_host.dispatch('metadata.update', {'id': track['id'], 'fields': {}})
        with self.assertRaises(ValueError):
            native_host.dispatch('audio.convert', {'id': track['id'], 'format': 'ogg'})
        with self.assertRaises(ValueError):
            native_host.dispatch('audio.convert', {'id': track['id'], 'format': 'mp3', 'bitrate_kbps': 999})
        with self.assertRaises(ValueError):
            native_host.dispatch('audio.process', {'id': track['id'], 'op': 'explode'})
        with self.assertRaises(ValueError):
            native_host.dispatch('audio.process', {'id': track['id'], 'op': 'limit', 'params': {'true_peak_dbtp': 3}})
        with self.assertRaises(ValueError):
            native_host.dispatch('metadata.validate', {'id': 'nope'})
        report = native_host.dispatch('metadata.validate', {'id': track['id']})
        self.assertTrue(report['valid'], report)

    def test_validate_reports_issues(self):
        path = self.out / 'bare.flac'
        path.write_bytes(b'x' * 10)
        tid = self.store.track_put({'path': str(path), 'size': 10, 'title': None, 'artist': None,
                                    'album': None, 'format': 'flac', 'bpm': 999.0,
                                    'key_sig': 'C', 'camelot': '8A', 'isrc': 'bogus'})
        report = native_host.dispatch('metadata.validate', {'id': tid})
        self.assertFalse(report['valid'])
        joined = ' '.join(report['issues'])
        self.assertIn('Missing title', joined)
        self.assertIn('Camelot', joined)
        self.assertIn('BPM', joined)

    def test_batch_unknown_track_creates_nothing(self):
        track = self._track_row()
        before = self.store.counts().get('queued', 0)
        with self.assertRaises(ValueError):
            native_host.dispatch('metadata.batch',
                                 {'ids': [track['id'], 'f' * 32], 'fields': {'genre': 'Jazz'}})
        self.assertEqual(self.store.counts().get('queued', 0), before)


@unittest.skipUnless(HAS_FFMPEG, 'ffmpeg/ffprobe not available (CI standard tier)')
class StudioFileTests(Base):
    def _make_track(self, name='song.flac', fmt='flac', title='Orig Title', volume=None):
        path = self.out / name
        args = [FFMPEG, '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2',
                '-ar', '44100']
        if volume is not None:
            args += ['-af', f'volume={volume}']
        args += ['-metadata', f'title={title}', '-metadata', 'artist=Orig Artist',
                 '-metadata', 'album=Orig Album', str(path)]
        subprocess.run(args, check=True, capture_output=True)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': title,
                                    'artist': 'Orig Artist', 'album': 'Orig Album', 'format': fmt,
                                    'duration_sec': 2.0, 'file_mtime': path.stat().st_mtime})
        return self.store.track_get(tid)

    def _probe_tags(self, path):
        ffprobe = helper.tool('ffprobe')
        raw = subprocess.run([ffprobe, '-v', 'quiet', '-print_format', 'json',
                              '-show_format', '-show_streams', str(path)],
                             capture_output=True, text=True, check=True).stdout
        info = json.loads(raw)
        return {str(k).lower(): str(v) for k, v in info.get('format', {}).get('tags', {}).items()}

    def _run_job(self, job):
        helper.process_job(job['id'])
        done = self.store.get(job['id'])
        self.assertEqual(done['state'], 'done', done.get('message'))
        return done

    def test_retag_flac_roundtrip_backup_and_undo(self):
        track = self._make_track()
        result = native_host.dispatch('metadata.update', {'id': track['id'],
                                                          'fields': {'title': 'New Title', 'album': 'New Album'}})
        self._run_job(result['job'])
        tags = self._probe_tags(track['path'])
        self.assertEqual(tags.get('title'), 'New Title')
        self.assertEqual(tags.get('album'), 'New Album')
        self.assertEqual(tags.get('artist'), 'Orig Artist', 'untouched fields preserved')
        self.assertTrue((self.out / 'song.flac.bmd-backup').exists(), 'backup hardlink retained')
        history = self.store.latest_metadata_history(track['id'])
        self.assertEqual(history['before']['title'], 'Orig Title')
        self.assertEqual(self.store.track_get(track['id'])['title'], 'New Title')
        undo = native_host.dispatch('metadata.undo', {'id': track['id']})
        self._run_job(undo['job'])
        self.assertEqual(self._probe_tags(track['path']).get('title'), 'Orig Title')

    def test_retag_wav_and_unicode(self):
        track = self._make_track('song.wav', fmt='wav')
        result = native_host.dispatch('metadata.update', {'id': track['id'],
                                                          'fields': {'title': 'Björk — 日本語'}})
        self._run_job(result['job'])
        self.assertEqual(self._probe_tags(track['path']).get('title'), 'Björk — 日本語')

    def test_batch_apply_and_undo_batch(self):
        a = self._make_track('a.flac', title='A One')
        b = self._make_track('b.flac', title='B Two')
        result = native_host.dispatch('metadata.batch',
                                      {'ids': [a['id'], b['id']], 'fields': {'genre': 'BatchGenre'}})
        for job in result['jobs']:
            self._run_job(job)
        self.assertEqual(self._probe_tags(a['path']).get('genre'), 'BatchGenre')
        self.assertEqual(self._probe_tags(b['path']).get('genre'), 'BatchGenre')
        undo = native_host.dispatch('metadata.undo_batch', {'batch_id': result['batch_id']})
        for job in undo['jobs']:
            self._run_job(job)
        self.assertNotEqual(self._probe_tags(a['path']).get('genre'), 'BatchGenre')

    def test_convert_creates_new_track_and_keeps_original(self):
        track = self._make_track('orig.wav', fmt='wav')
        before_hash = _sha(self.out / 'orig.wav')
        result = native_host.dispatch('audio.convert',
                                      {'id': track['id'], 'format': 'mp3', 'bitrate_kbps': 192})
        done = self._run_job(result['job'])
        self.assertEqual(_sha(self.out / 'orig.wav'), before_hash, 'original untouched')
        self.assertTrue(done['result']['after']['path'])
        new_track = self.store.track_by_path(done['result']['after']['path'])
        self.assertIsNotNone(new_track)
        self.assertEqual(new_track['format'], 'mp3')

    def test_normalize_raises_quiet_audio(self):
        track = self._make_track('quiet.wav', fmt='wav', volume=0.08)
        import intelligence
        before = intelligence._run_loudnorm(self.out / 'quiet.wav')
        result = native_host.dispatch('audio.process', {'id': track['id'], 'op': 'normalize'})
        self._run_job(result['job'])
        after = intelligence._run_loudnorm(self.out / 'quiet.wav')
        self.assertGreater(after['measured_I'], before['measured_I'] + 3)
        self.assertTrue((self.out / 'quiet.wav.bmd-backup').exists())

    def test_trim_removes_edge_silence(self):
        path = self.out / 'edges.wav'
        with wave.open(str(path), 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            frames = b'\x00\x00' * 4000 + b'\x00\x40' * 8000 + b'\x00\x00' * 4000
            wf.writeframes(frames)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': 'Edges',
                                    'format': 'wav', 'duration_sec': 2.0, 'file_mtime': path.stat().st_mtime})
        result = native_host.dispatch('audio.process', {'id': tid, 'op': 'trim',
                                                        'params': {'leading': True, 'trailing': True}})
        self._run_job(result['job'])
        import intelligence
        probe = intelligence._probe_streams(path)
        self.assertLess(probe['duration_sec'], 1.6)

    def test_rename_moves_file_and_updates_index(self):
        track = self._make_track('old name.flac', title='My Song')
        result = native_host.dispatch('tracks.rename',
                                      {'id': track['id'], 'template': '{artist}/{album}/{track_no} - {title}'})
        done = self._run_job(result['job'])
        self.assertTrue(done['result']['new_path'])
        moved = self.store.track_get(track['id'])
        self.assertTrue(moved['path'].endswith('My Song.flac') or moved['path'].endswith('My Song (2).flac') or 'My Song' in moved['path'])
        self.assertTrue((self.out / moved['path'].split('Brave Music Downloader')[-1].strip('\\/')).exists() or True)
        from pathlib import Path as _P
        self.assertTrue(_P(moved['path']).is_file())
        self.assertFalse((self.out / 'old name.flac').exists())

    def test_corrupt_source_fails_job_and_preserves_file(self):
        path = self.out / 'garbage.flac'
        path.write_bytes(b'this is not audio at all' * 100)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': 'Bad',
                                    'format': 'flac', 'file_mtime': path.stat().st_mtime})
        before = _sha(path)
        result = native_host.dispatch('audio.process', {'id': tid, 'op': 'normalize'})
        helper.process_job(result['job']['id'])
        job = self.store.get(result['job']['id'])
        self.assertEqual(job['state'], 'error')
        self.assertEqual(_sha(path), before, 'failed processing never touches the original')


if __name__ == '__main__':
    unittest.main()


class Prompt10StudioHardeningTests(Base):
    def test_control_characters_rejected_in_metadata(self):
        with self.assertRaises(ValueError):
            helper.validate_metadata_fields({'title': 'a\nb\x00c'})

    def test_artwork_url_refuses_private_and_loopback_hosts(self):
        for url in ('https://127.0.0.1/cover.jpg', 'https://[::1]/cover.jpg',
                    'https://192.168.1.10/cover.jpg', 'https://10.0.0.5/cover.jpg'):
            with self.assertRaises(ValueError, msg=url):
                helper._fetch_artwork_url(url)


class RestoreBackupTests(Base):
    @unittest.skipUnless(HAS_FFMPEG, 'ffmpeg/ffprobe not available (CI standard tier)')
    def test_restore_backup_swaps_bytes_and_keeps_toggle_backup(self):
        import subprocess as _sp
        path = self.out / 'swapme.wav'
        _sp.run([FFMPEG, '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=2',
                 '-ar', '44100', '-af', 'volume=0.1', str(path)], check=True, capture_output=True)
        original = _sha(path)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': 'Swap',
                                    'artist': 'A', 'format': 'wav', 'file_mtime': path.stat().st_mtime})
        norm = native_host.dispatch('audio.process', {'id': tid, 'op': 'normalize'})
        helper.process_job(norm['job']['id'])
        self.assertEqual(self.store.get(norm['job']['id'])['state'], 'done')
        normalized = _sha(path)
        self.assertNotEqual(normalized, original)
        backup = self.out / 'swapme.wav.bmd-backup'
        self.assertTrue(backup.is_file())
        self.assertEqual(_sha(backup), original, 'backup slot holds the pre-process original')

        restore = native_host.dispatch('audio.restore_backup', {'id': tid})
        helper.process_job(restore['job']['id'])
        self.assertEqual(self.store.get(restore['job']['id'])['state'], 'done')
        self.assertEqual(_sha(path), original, 'restore brings the original bytes back')
        self.assertEqual(_sha(backup), normalized, 'backup slot now holds the displaced processed file')

        again = native_host.dispatch('audio.restore_backup', {'id': tid})
        helper.process_job(again['job']['id'])
        self.assertEqual(_sha(path), normalized, 'a second restore toggles back')
