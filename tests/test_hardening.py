"""BMD 3.0 Prompt 10 failure-mode tests: DB locks, corrupt media, missing
tools, cancellation mid-studio-process, and host-process death during
media streaming. Registered in the CI standard tier."""
import hashlib
import http.client
import json
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from test_app import Base

import helper
import intelligence
import native_host

HAS_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
HELPER_DIR = Path(__file__).resolve().parents[1] / 'app' / 'helper'


class DbLockTests(Base):
    def test_dispatch_survives_a_brief_exclusive_lock(self):
        # Another connection holds BEGIN EXCLUSIVE for 2 s: the store's
        # busy_timeout (10 s) must ride it out, not error or hang forever.
        result = {}

        def call():
            try:
                result['data'] = native_host.dispatch('jobs', {'limit': 5})
            except Exception as exc:
                result['error'] = exc

        other = sqlite3.connect(str(self.tmp / 'queue.sqlite3'), timeout=10)
        other.execute('BEGIN EXCLUSIVE')
        thread = threading.Thread(target=call, daemon=True)
        thread.start()
        time.sleep(2)
        other.execute('ROLLBACK')
        other.close()
        thread.join(timeout=15)
        self.assertFalse(thread.is_alive(), 'dispatch must not hang past the lock window')
        self.assertNotIn('error', result, result.get('error'))
        self.assertIn('jobs', result['data'])


class CorruptAndMissingToolTests(Base):
    def test_intelligence_on_garbage_file_records_errors_without_fabrication(self):
        path = self.out / 'garbage.flac'
        path.write_bytes(b'this is not audio' * 50)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size,
                                    'title': 'Garbage', 'format': 'flac',
                                    'file_mtime': path.stat().st_mtime})
        track = self.store.track_get(tid)
        report = intelligence.analyse_track(track)
        self.assertTrue(any(k.endswith('_error') for k in report), report.keys())
        self.assertIsNone(report.get('fingerprint') or report.get('bpm_key'))
        mirror = self.store.track_get(tid)
        self.assertIsNone(mirror['fingerprint'], 'no fingerprint is fabricated for unreadable audio')
        self.assertIsNone(mirror['loudness_lufs'])

    def test_media_peaks_missing_tool_is_a_clean_error(self):
        path = self.out / 'song.wav'
        path.write_bytes(b'RIFF' + b'x' * 200)
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size,
                                    'title': 'Song', 'format': 'wav'})
        with mock.patch.object(helper, 'tool', side_effect=helper.MissingTool('ffmpeg missing')):
            with self.assertRaises(ValueError):
                native_host.dispatch('media.peaks', {'id': tid})


@unittest.skipUnless(HAS_FFMPEG, 'ffmpeg/ffprobe not available (CI standard tier)')
class StudioCancelTests(Base):
    def test_cancel_mid_process_leaves_original_intact(self):
        path = self.out / 'keep.flac'
        subprocess.run([shutil.which('ffmpeg'), '-v', 'error', '-y', '-f', 'lavfi',
                        '-i', 'sine=frequency=440:duration=2', '-ar', '44100', str(path)],
                       check=True, capture_output=True)
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        tid = self.store.track_put({'path': str(path), 'size': path.stat().st_size, 'title': 'Keep',
                                    'artist': 'A', 'format': 'flac', 'file_mtime': path.stat().st_mtime})
        job = self.store.enqueue_side_job('process', self.store.track_get(tid),
                                          {'op': 'normalize', 'params': {}})
        real_command = helper.command

        def cancelling_command(job_id, args, timeout=900, binary=False):
            helper.STORE.cancel(job_id)
            helper.request_cancel(job_id)
            return real_command(job_id, args, timeout, binary=binary)

        with mock.patch.object(helper, 'command', cancelling_command):
            helper.process_job(job['id'])
        final = self.store.get(job['id'])
        self.assertEqual(final['state'], 'canceled', final)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
        self.assertFalse((self.out / 'keep.flac.bmd-backup').exists(),
                         'no backup is left behind by an aborted process')


class HostKillMediaTests(unittest.TestCase):
    def test_media_stream_dies_with_the_host_process(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root / 'out'
            out.mkdir()
            song = out / 'song.flac'
            song.write_bytes(b'\x00' * 10000)
            env = dict(os.environ)
            env.update({'BMD_DATA_DIR': str(root / 'data'), 'BMD_OUTPUT': str(out),
                        'BMD_INSTALL_ROOT': str(root / 'install'),
                        'BMD_APP_ROOT': str(HELPER_DIR.parent),
                        'BMD_NO_CONTACT_MARK': '1', 'PYTHONUTF8': '1',
                        'PYTHONDONTWRITEBYTECODE': '1'})
            for key in list(env):
                if key.startswith('PYTHON') and key not in ('PYTHONUTF8', 'PYTHONDONTWRITEBYTECODE'):
                    del env[key]
            proc = subprocess.Popen([sys.executable, str(HELPER_DIR / 'native_host.py')],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, cwd=str(root), env=env)

            def read_exact(count):
                chunks = []
                while count:
                    chunk = proc.stdout.read(count)
                    if not chunk:
                        raise EOFError('host closed the pipe')
                    chunks.append(chunk)
                    count -= len(chunk)
                return b''.join(chunks)

            def rpc(message):
                raw = json.dumps(message).encode()
                proc.stdin.write(struct.pack('<I', len(raw)) + raw)
                proc.stdin.flush()
                (size,) = struct.unpack('<I', read_exact(4))
                return json.loads(read_exact(size) if size else b'{}')
            try:
                session = rpc({'id': 1, 'method': 'media.session', 'params': {}})['data']
                track_id = 'a' * 32
                db = root / 'data' / 'queue.sqlite3'
                conn = sqlite3.connect(str(db), timeout=10)
                conn.execute("INSERT INTO tracks (id, video_id, path, size, added, updated, title, format) "
                             "VALUES (?,?,?,?,?,?,?,?)",
                             (track_id, None, str(song), song.stat().st_size, 1.0, 1.0, 'Song', 'flac'))
                conn.commit()
                conn.close()
                port = int(session['base_url'].rsplit(':', 1)[1])
                conn_http = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
                conn_http.request('GET', f"/media/{track_id}?t={session['token']}")
                resp = conn_http.getresponse()
                self.assertEqual(resp.status, 200)
                self.assertEqual(len(resp.read()), 10000)
                conn_http.close()
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        stream.close()
                    except Exception:
                        pass
            with self.assertRaises(OSError):
                conn_http = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
                conn_http.request('GET', f"/media/{track_id}?t={session['token']}")
                conn_http.getresponse()


if __name__ == '__main__':
    unittest.main()


class AuditFixRegressionTests(Base):
    def _track(self):
        path = self.out / 'audit.flac'
        path.write_bytes(b'x' * 100)
        tid = self.store.track_put({'path': str(path), 'size': 100, 'title': 'Audit',
                                    'artist': 'A', 'format': 'flac', 'user_tags': 'initial'})
        return self.store.track_get(tid)

    def test_user_tags_null_clears_without_crashing(self):
        track = self._track()
        result = native_host.dispatch('metadata.update', {'id': track['id'], 'fields': {'user_tags': None}})
        self.assertTrue(result['user_tags_only'])
        self.assertIsNone(self.store.track_get(track['id'])['user_tags'])

    def test_duplicate_filename_pattern_token_rejected(self):
        with self.assertRaises(ValueError):
            helper.parse_filename('a-a.mp3', '{artist}-{artist}')

    def test_track_delete_clears_related_rows(self):
        track = self._track()
        self.store.save_analysis_report(track['id'], 'v1', {'source_size': 100})
        self.store.conn.execute(
            "INSERT INTO metadata_history (id, track_id, created, before_json, after_json) VALUES (?,?,?,?,?)",
            ('h' * 32, track['id'], 1.0, '{}', '{}'))
        self.store.conn.commit()
        self.assertTrue(self.store.track_delete(track['id']))
        self.assertIsNone(self.store.latest_analysis_report(track['id']))
        row = self.store.conn.execute('SELECT COUNT(*) FROM metadata_history WHERE track_id=?',
                                      (track['id'],)).fetchone()
        self.assertEqual(row[0], 0)


class Prompt14ReviewFixTests(Base):
    def test_cursor_with_non_scalar_key_rejected_cleanly(self):
        import library_service as _ls
        bad = _ls._encode_cursor(['not', 'scalar'], 'a' * 32)
        with self.assertRaises(ValueError):
            _ls.search_tracks(self.store, cursor=bad)

    def test_provider_non_list_actions_dropped_not_crash(self):
        import ai_service as _ai
        valid, dropped = _ai._validate_actions(42, self.store)
        self.assertEqual((valid, dropped), ([], 1))

    def test_reconcile_reindexes_crash_displaced_file(self):
        # Simulate crash between os.rename and the DB commit: library row still
        # points at the old path, the file lives at the new one.
        new_path = self.out / 'Moved Song [abcdefghijk].flac'
        new_path.write_bytes(b'x' * 200)
        old_path = str(self.out / 'Original Name [abcdefghijk].flac')
        self.store.library_put('abcdefghijk', old_path, 200)
        helper.reconcile_library()
        row = self.store.track_by_path(str(new_path))
        self.assertIsNotNone(row, 'crash-displaced file must be re-indexed at its new path')

    def test_reconcile_does_not_resurrect_deliberately_removed_track(self):
        path = self.out / 'Gone Song [bcdefghijkl].flac'
        path.write_bytes(b'y' * 200)
        self.store.library_put('bcdefghijkl', str(path), 200)
        helper.reconcile_library()
        self.assertIsNone(self.store.track_by_path(str(path)),
                          'library-known file without a tracks row stays removed')


class Prompt14PinTests(Base):
    def test_shipped_audio_js_matches_test_copies(self):
        # Reviewer D M4: JS suites import tests/js copies of the audio modules;
        # pin them byte-identical to the shipped files so edits cannot drift.
        import hashlib as _hashlib
        from pathlib import Path as _P
        shipped = _P(__file__).resolve().parents[1] / 'app' / 'extension' / 'audio'
        copies = _P(__file__).resolve().parent / 'js'
        for name in ('audio_core_portable.js', 'audio_core_worker.js',
                     'audio_preprocess.js', 'ffmpeg_resample_kernel.js'):
            a = _hashlib.sha256((shipped / name).read_bytes()).hexdigest()
            b = _hashlib.sha256((copies / name).read_bytes()).hexdigest()
            self.assertEqual(a, b, f'{name} drifted between shipped and test copy')

    def test_run_capture_caps_binary_and_text(self):
        import intelligence as _intel

        class _FakeRun:
            returncode = 0
            stdout = b'x' * (17 * 1024 * 1024)
            stderr = b''

        def fake_run(*a, **k):
            return _FakeRun()

        with mock.patch.object(_intel.subprocess, 'run', fake_run):
            with self.assertRaises(RuntimeError, msg='over-cap decode output must fail loud, not truncate silently'):
                _intel._run_capture('intel-x', ['ffmpeg'], timeout=5, binary=True)

    def test_every_suite_registered_in_exactly_one_ci_tier(self):
        # Reviewer D L1: a new test file that no tier lists silently never runs in CI.
        from pathlib import Path as _P
        import re as _re
        ci = (_P(__file__).resolve().parents[1] / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
        listed = _re.findall(r'test_[a-z_0-9]+', ci)
        from collections import Counter as _Counter
        counts = _Counter(listed)
        modules = sorted(p.stem for p in (_P(__file__).resolve().parent).glob('test_*.py'))
        for module in modules:
            self.assertEqual(counts.get(module, 0), 1, f'{module} must be registered in exactly one CI tier')
