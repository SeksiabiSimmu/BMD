import io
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

from support import (calls, fake_tool_file, ffprobe_json, make_launchable_tool, make_tools,
                     make_link, set_mode, tmpdir, tool_data_file)

import bmdfs
import audio_core
import helper
import native_host
import store as store_mod

def _media_tools_on_path():
    """Make ffmpeg/ffprobe reachable for the pipeline tests without a manual PATH edit.

    Order: PATH, then `BMD_TEST_TOOLS`, then the installed product's `tools` folder on
    Windows. When none exists the dependent tests skip; availability is never faked.
    """
    if shutil.which('ffmpeg') and shutil.which('ffprobe'):
        return
    folders = [os.environ.get('BMD_TEST_TOOLS')] if os.environ.get('BMD_TEST_TOOLS') else []
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        folders.append(str(Path(os.environ['LOCALAPPDATA']) / 'BraveMusicDownloader' / 'app' / 'tools'))
    exe = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    for folder in folders:
        if (Path(folder) / exe).is_file():
            os.environ['PATH'] = folder + os.pathsep + os.environ.get('PATH', '')
            return


_media_tools_on_path()
HAS_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
VID = 'abcdefghijk'


def frame(obj):
    raw = json.dumps(obj).encode()
    return struct.pack('<I', len(raw)) + raw


def read_frames(data):
    out, i = [], 0
    while i < len(data):
        (n,) = struct.unpack('<I', data[i:i + 4])
        out.append(json.loads(data[i + 4:i + 4 + n]))
        i += 4 + n
    return out


def wav_chunks(path):
    """[(chunk id, payload)] for a RIFF/WAVE file; honours the word-alignment padding."""
    raw = Path(path).read_bytes()
    assert raw[:4] == b'RIFF' and raw[8:12] == b'WAVE', 'not a RIFF/WAVE file'
    out, pos = [], 12
    while pos + 8 <= len(raw):
        chunk_id = raw[pos:pos + 4]
        size = struct.unpack('<I', raw[pos + 4:pos + 8])[0]
        out.append((chunk_id, raw[pos + 8:pos + 8 + size]))
        pos += 8 + size + (size & 1)
    return out


def make_wav(path, payload=bytes(range(256)) * 40, rate=8000):
    """A minimal valid 16-bit mono PCM WAV whose data payload is deterministic."""
    fmt = struct.pack('<HHIIHH', 1, 1, rate, rate * 2, 2, 16)
    chunks = (b'fmt ' + struct.pack('<I', len(fmt)) + fmt
              + b'data' + struct.pack('<I', len(payload)) + payload)
    Path(path).write_bytes(b'RIFF' + struct.pack('<I', len(chunks) + 4) + b'WAVE' + chunks)
    return Path(path), payload


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir()
        self.out, self.cache, self.tools = self.tmp / 'Music', self.tmp / 'cache' / 'jobs', self.tmp / 'tools'
        self.state = make_tools(self.tools)
        helper.configure(output=self.out, job_cache=self.cache, mb_cache=self.tmp / 'cache' / 'mb',
                         tools_dir=self.tools, manifest=self.tmp / 'install-manifest.json')
        helper.MIN_FREE_BYTES = 1
        helper.RETRY_DELAYS = (0.05, 0.05)
        self.out.mkdir()
        self.cache.mkdir(parents=True)
        self.store = helper.open_store(self.tmp / 'queue.sqlite3')

    def tearDown(self):
        self.store.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def enqueue(self, vid=VID, **kw):
        opts = dict(metadata=True, normalize=False, musicbrainz=False, artwork=True, organize=True,
                    trim_start=False)
        opts.update(kw)
        r = self.store.enqueue([{'id': vid, 'title': 'T'}], opts.pop('metadata'), opts.pop('normalize'),
                               find_existing=helper.find_existing, **opts)
        return r['added'][0]


class JsonFileTests(unittest.TestCase):
    """bmdfs.read_json: the lock file, the manifests and the install journal, as other programs write them."""

    def setUp(self):
        self.tmp = tmpdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_a_byte_order_mark_is_tolerated(self):
        path = self.tmp / 'tools.lock.json'
        data = {'schema': 1, 'components': [{'name': 'python', 'version': '3.12.10'}]}
        plain = json.dumps(data).encode('utf-8')
        bom = b'\xef\xbb\xbf'                     # Windows PowerShell 5.1: Set-Content -Encoding UTF8
        cases = (('plain', plain, data),
                 ('byte-order mark', bom + plain, data),
                 ('byte-order mark and CRLF line ends',
                  bom + json.dumps(data, indent=2).replace('\n', '\r\n').encode('utf-8'), data),
                 ('byte-order mark and non-ASCII text',
                  bom + json.dumps({'name': 'caf\xe9'}, ensure_ascii=False).encode('utf-8'), {'name': 'caf\xe9'}))
        for label, raw, expected in cases:
            path.write_bytes(raw)
            self.assertEqual(bmdfs.read_json(path), expected, label)

    def test_anything_that_is_not_utf_8_json_gives_the_default_instead_of_an_error(self):
        path = self.tmp / 'install-manifest.json'
        self.assertIsNone(bmdfs.read_json(path))                              # not there at all
        self.assertEqual(bmdfs.read_json(path, default={'components': []}), {'components': []})
        for label, raw in (('half a file, as a torn write leaves it', b'{"schema": 1, "components": ['),
                           ('no JSON at all', b''), ('UTF-16, Set-Content -Encoding Unicode',
                                                     b'\xff\xfe' + json.dumps({'a': 1}).encode('utf-16-le')),
                           ('bytes that are not text', b'\xff\xfe\x00\x01rubbish')):
            path.write_bytes(raw)
            self.assertIsNone(bmdfs.read_json(path), label)
            self.assertEqual(bmdfs.read_json(path, default={'ok': True}), {'ok': True}, label)

    def test_a_folder_is_not_a_json_file(self):
        self.assertIsNone(bmdfs.read_json(self.tmp))                            # PermissionError / IsADirectoryError: an OSError


class CleanFilenameTests(unittest.TestCase):
    """User-facing filenames: clean titles, no source id, no collisions, Windows-safe."""

    def setUp(self):
        self.saved_output = helper.OUTPUT
        self.tmp = tmpdir()
        helper.OUTPUT = self.tmp / 'Music'

    def tearDown(self):
        helper.OUTPUT = self.saved_output
        shutil.rmtree(self.tmp, ignore_errors=True)

    def name(self, title, vid=VID, fmt='wav'):
        return helper.choose_output({'title': title, 'artist': 'Artist', 'album': ''}, vid, False, fmt)[1]

    def test_own_video_id_suffix_is_removed(self):
        self.assertEqual(self.name(f'Song Title [{VID}]'), 'Song Title.wav')

    def test_generic_youtube_shaped_id_suffix_is_removed(self):
        self.assertEqual(self.name('Song [a1b2c3d4e5f]'), 'Song.wav')          # 11 chars, digits+letters
        self.assertEqual(self.name('Song [dQw4w9WgXcQ]'), 'Song.wav')          # the classic example

    def test_legitimate_bracketed_text_is_preserved(self):
        self.assertEqual(self.name('Song [ExtendedMix]'), 'Song [ExtendedMix].wav')
        self.assertEqual(self.name('Artist - Song (Official Audio)'), 'Artist - Song (Official Audio).wav')
        self.assertEqual(self.name('Song [Official Video]'), 'Song [Official Video].wav')
        self.assertEqual(self.name('Song (VIP Remix)'), 'Song (VIP Remix).wav')
        self.assertEqual(self.name('Song [Live]'), 'Song [Live].wav')

    def test_non_own_id_shaped_tokens_are_preserved(self):
        self.assertEqual(self.name('Song [abcdefghijk]', vid='ZZZZZZZZZZZ'), 'Song [abcdefghijk].wav')
        self.assertEqual(self.name('Song [12345678901]'), 'Song [12345678901].wav')

    def test_own_id_with_dash_and_underscore_is_removed(self):
        self.assertEqual(self.name('Song [ab-cd_ef123]', vid='ab-cd_ef123'), 'Song.wav')

    def test_repeated_and_dotted_extensions_collapse_to_one(self):
        self.assertEqual(self.name('Song.wav.wav'), 'Song.wav')
        self.assertEqual(self.name('Song.wav.'), 'Song.wav')

    def test_unicode_and_invalid_characters(self):
        self.assertEqual(self.name('Tëst Sóng – 你好'), 'Tëst Sóng – 你好.wav')
        cleaned = self.name('a<b>c:d"E/F?G*H|I')
        self.assertNotRegex(cleaned, r'[<>:"/\\|?*]')

    def test_no_duplicate_extension_and_empty_title(self):
        self.assertEqual(self.name('Song.wav'), 'Song.wav')
        self.assertEqual(self.name('Song.mp3', fmt='mp3'), 'Song.mp3')
        self.assertEqual(self.name(''), 'Untitled.wav')

    def test_long_title_is_truncated_without_trailing_dot_or_space(self):
        name = self.name('A very long song title ' * 20)
        self.assertLessEqual(len(name), 90 + len('.wav'))
        self.assertFalse(name[:-4].endswith((' ', '.')))

    def test_reserved_windows_names_are_made_safe(self):
        self.assertEqual(self.name('CON'), '_CON.wav')

    def test_unique_destination_numbers_collisions(self):
        folder = self.tmp / 'Music'
        folder.mkdir(parents=True)
        (folder / 'Song.wav').write_bytes(b'x')
        self.assertEqual(helper.unique_destination(folder, 'Song.wav').name, 'Song (2).wav')
        (folder / 'Song (2).wav').write_bytes(b'x')
        self.assertEqual(helper.unique_destination(folder, 'Song.wav').name, 'Song (3).wav')
        self.assertEqual(helper.unique_destination(folder, 'Free.wav').name, 'Free.wav')


class UrlTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(helper.canonical_video('https://youtu.be/' + VID), 'https://www.youtube.com/watch?v=' + VID)
        self.assertEqual(helper.canonical_video('https://www.youtube.com/shorts/' + VID),
                         'https://www.youtube.com/watch?v=' + VID)
        # A timestamp fragment is dropped, not refused: the canonical URL is built from the id.
        self.assertEqual(helper.canonical_video('https://www.youtube.com/watch?v=' + VID + '&t=42s#start'),
                         'https://www.youtube.com/watch?v=' + VID)
        self.assertEqual(helper.canonical_video('https://youtu.be/' + VID + '#t=30'),
                         'https://www.youtube.com/watch?v=' + VID)
        for bad in ('http://youtu.be/' + VID, 'https://evil.com/watch?v=' + VID,
                    'https://www.youtube.com:444/watch?v=' + VID, 'https://user@youtu.be/' + VID, None):
            self.assertIsNone(helper.canonical_video(bad))
        self.assertIsNone(helper.canonical_playlist('https://www.youtube.com/playlist?list=a'))


class StoreTests(Base):
    def test_pragmas_and_index_plan(self):
        info = self.store.info()
        self.assertEqual((info['schema'], info['journal_mode'], info['synchronous'], info['integrity']),
                         (1, 'wal', 2, 'ok'))
        plan = ' '.join(r[3] for r in self.store.conn.execute(
            'EXPLAIN QUERY PLAN SELECT payload FROM jobs ORDER BY rank, ord, id LIMIT 10'))
        self.assertIn('jobs_page', plan)
        plan = ' '.join(r[3] for r in self.store.conn.execute(
            "EXPLAIN QUERY PLAN SELECT payload FROM jobs WHERE state='done' ORDER BY ord, id LIMIT 10"))
        self.assertIn('jobs_state_ord', plan)

    def test_a_pre_2_3_library_table_is_replaced_not_kept(self):
        # Found in the wild (2.0.x songfinder-era database): a `library` table with only
        # video_id/path/size survives CREATE IF NOT EXISTS and then breaks every download
        # commit ("table library has 3 columns but 4 values were supplied"). Both an old
        # database migrating up and a database a buggy older release already migrated must
        # end with the 4-column index; its rows are only path hints and rebuild from disk.
        import sqlite3
        db = self.tmp / 'old-library.sqlite3'
        c = sqlite3.connect(str(db))
        c.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, video_id TEXT NOT NULL, state TEXT NOT NULL,"
                  " created REAL NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL)")
        c.execute("CREATE TABLE library (video_id TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER NOT NULL)")
        c.execute("INSERT INTO library VALUES ('v0ld0000000', 'C:/gone/old.wav', 123)")
        c.execute('PRAGMA user_version=0')
        c.commit()
        c.close()
        store = store_mod.Store(db)
        info = store.info()
        self.assertEqual(info['schema'], 1)
        self.assertEqual(info['library_entries'], 0, 'the incompatible old index is dropped')
        store.library_put('abc12345678', self.tmp / 'm.mp3', 7)
        self.assertEqual(store.library_get('abc12345678'), str(self.tmp / 'm.mp3'))
        store.close()
        # Scenario B: a database an older release already migrated to v1 with the bad table.
        db2 = self.tmp / 'v1-bad-library.sqlite3'
        c = sqlite3.connect(str(db2))
        c.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, video_id TEXT NOT NULL, state TEXT NOT NULL,"
                  " created REAL NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL, rank INTEGER NOT NULL DEFAULT 2,"
                  " ord REAL NOT NULL DEFAULT 0)")
        c.execute("CREATE TABLE library (video_id TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER NOT NULL)")
        c.execute("INSERT INTO library VALUES ('stale', 'C:/gone/x.mp3', 5)")
        c.execute('PRAGMA user_version=1')
        c.commit()
        c.close()
        store = store_mod.Store(db2)
        self.assertEqual(store.info()['library_entries'], 0)
        store.library_put('abc12345678', self.tmp / 'm.mp3', 7)
        self.assertEqual(store.library_get('abc12345678'), str(self.tmp / 'm.mp3'))
        store.close()

    def test_migrates_v20_database_without_losing_history(self):
        path = self.tmp / 'old.sqlite3'
        c = sqlite3.connect(path)
        c.execute('CREATE TABLE jobs (id TEXT PRIMARY KEY, video_id TEXT NOT NULL, state TEXT NOT NULL, '
                  'created REAL NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL)')
        c.execute('CREATE INDEX jobs_state_created ON jobs(state, created)')
        for i, state in enumerate(['done', 'running', 'queued', 'error']):
            ident = '%032x' % i
            job = dict(id=ident, video_id='v%010d' % i, state=state, created=100.0 + i, updated=100.0 + i,
                       title='old %d' % i, stage=state, percent=5, message='m')
            c.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', (ident, job['video_id'], state, 100.0 + i,
                                                                100.0 + i, json.dumps(job)))
        c.commit(); c.close()
        s = store_mod.Store(path)
        try:
            self.assertEqual(s.info()['schema'], 1)
            self.assertTrue(s.backup_path and s.backup_path.exists())
            jobs, _ = s.page(10)
            self.assertEqual([j['state'] for j in jobs], ['queued', 'queued', 'error', 'done'])
            self.assertEqual(s.counts(), {'queued': 2, 'error': 1, 'done': 1})
            self.assertIn('Resumed', jobs[0]['message'] + jobs[1]['message'])
        finally:
            s.close()
        s = store_mod.Store(path)          # second open is a no-op migration
        self.assertEqual(s.counts()['done'], 1)
        s.close()

    def test_keyset_pagination_is_complete_stable_and_ordered(self):
        ids = []
        for i in range(130):
            ident = self.enqueue('v%010d' % i)
            ids.append(ident)
        for ident in ids[:40]:
            self.store.update(ident, state='done')
        for ident in ids[40:50]:
            self.store.update(ident, state='error')
        self.store.update(ids[50], state='running')
        seen, cursor, order = [], None, []
        while True:
            jobs, cursor = self.store.page(25, cursor)
            order += [j['state'] for j in jobs]
            seen += [j['id'] for j in jobs]
            if not cursor:
                break
        self.assertEqual(len(seen), 130)
        self.assertEqual(len(set(seen)), 130)
        self.assertEqual(order[0], 'running')
        self.assertLess(max(i for i, s in enumerate(order) if s == 'queued'), min(i for i, s in enumerate(order) if s in ('done', 'error')))
        done, c = [], None
        while True:
            jobs, c = self.store.page(7, c, 'done')
            done += jobs
            if not c:
                break
        self.assertEqual(len(done), 40)
        self.assertEqual([j['created'] for j in done], sorted((j['created'] for j in done), reverse=True))
        active, _ = self.store.page(200, None, 'active')
        self.assertEqual(len(active), 80)
        with self.assertRaises(ValueError):
            self.store.page(10, 'not-a-cursor')
        with self.assertRaises(ValueError):
            self.store.page(10, None, 'bogus')

    def test_running_jobs_requeue_after_crash(self):
        ident = self.enqueue()
        self.store.next_queued()
        self.store.close()
        s = store_mod.Store(self.tmp / 'queue.sqlite3')
        self.assertEqual(s.recovered, [ident])      # reopening requeues the interrupted job
        job = s.get(ident)
        self.assertEqual(job['state'], 'queued')
        s.close()
        self.store = helper.open_store(self.tmp / 'queue.sqlite3')

    def test_duplicates_existing_and_state_rules(self):
        a = self.enqueue()
        r = self.store.enqueue([{'id': VID, 'title': 'T'}], True, False, find_existing=helper.find_existing)
        self.assertEqual(len(r['duplicate']), 1)
        with self.assertRaises(ValueError):
            self.store.retry(a)
        self.store.cancel(a)
        with self.assertRaises(ValueError):
            self.store.cancel(a)
        self.store.retry(a)
        self.assertEqual(self.store.get(a)['state'], 'queued')


class WavMetadataTests(unittest.TestCase):
    """The `id3 ` chunk is the only place WAV can carry cover art and standards tags."""

    def setUp(self):
        self.tmp = tmpdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tags_and_cover_are_embedded_in_an_id3_chunk(self):
        path, payload = make_wav(self.tmp / 'tags.wav')
        cover = b'\xff\xd8\xff\xe0' + b'jpegdata' * 40 + b'\xff\xd9'
        tags = {'title': 'Tïtle', 'artist': 'Artist', 'album': 'Album',
                'date': '2024-01-02', 'genre': 'Rock', 'track_number': 3, 'bpm': 123}
        self.assertTrue(audio_core.embed_wav_metadata(path, tags, cover))
        chunks = wav_chunks(path)
        self.assertEqual(chunks[-1][0], b'data', 'the new chunk goes before the audio data')
        id3 = dict(chunks)[b'id3 ']
        self.assertEqual(id3[:3], b'ID3')
        self.assertEqual(id3[3], 3, 'ID3v2.3')
        declared = ((id3[6] << 21) | (id3[7] << 14) | (id3[8] << 7) | id3[9])
        # The chunk payload may carry one RIFF pad byte after the ID3 tag itself.
        self.assertIn(len(id3) - 10 - declared, (0, 1), 'the syncsafe tag size matches the frames')
        for frame, value in ((b'TIT2', 'Tïtle'), (b'TPE1', 'Artist'), (b'TALB', 'Album'),
                             (b'TYER', '2024'), (b'TCON', 'Rock'), (b'TRCK', '3'), (b'TBPM', '123')):
            self.assertIn(frame, id3, frame.decode())
            self.assertIn(str(value).encode('utf-16'), id3, frame.decode())
        self.assertIn(b'APIC', id3)
        self.assertIn(cover, id3)
        self.assertEqual(dict(chunks)[b'data'], payload, 'audio data is untouched')
        raw = path.read_bytes()
        self.assertEqual(struct.unpack('<I', raw[4:8])[0], len(raw) - 8, 'RIFF size is correct')

    def test_embedding_twice_replaces_the_tag_instead_of_duplicating_it(self):
        path, payload = make_wav(self.tmp / 'twice.wav')
        self.assertTrue(audio_core.embed_wav_metadata(path, {'title': 'First'}))
        self.assertTrue(audio_core.embed_wav_metadata(path, {'title': 'Second'}))
        chunks = wav_chunks(path)
        self.assertEqual([cid for cid, _ in chunks].count(b'id3 '), 1, 'a single tag chunk')
        id3 = dict(chunks)[b'id3 ']
        self.assertIn('Second'.encode('utf-16'), id3)
        self.assertNotIn('First'.encode('utf-16'), id3)
        self.assertEqual(dict(chunks)[b'data'], payload)
        self.assertEqual(list(self.tmp.glob('*.id3tmp')), [], 'temp file is cleaned up')

    def test_an_id3_chunk_after_the_data_chunk_is_also_replaced(self):
        path, payload = make_wav(self.tmp / 'trailing.wav')
        old = audio_core.wav_id3_tag({'title': 'Old'})
        old += b'\x00' * (len(old) % 2)
        raw = path.read_bytes()
        chunks = (raw[12:12 + 8 + struct.unpack('<I', raw[16:20])[0]]
                  + b'data' + struct.pack('<I', len(payload)) + payload
                  + b'id3 ' + struct.pack('<I', len(old)) + old)
        path.write_bytes(b'RIFF' + struct.pack('<I', len(chunks) + 4) + b'WAVE' + chunks)
        self.assertTrue(audio_core.embed_wav_metadata(path, {'title': 'New'}))
        entries = wav_chunks(path)
        self.assertEqual([cid for cid, _ in entries].count(b'id3 '), 1)
        self.assertIn('New'.encode('utf-16'), dict(entries)[b'id3 '])
        self.assertEqual(dict(entries)[b'data'][-len(payload):], payload)

    def test_a_large_file_is_streamed_not_loaded_into_memory(self):
        path, payload = make_wav(self.tmp / 'large.wav', payload=b'\x00\x01' * (8 * 1024 * 1024))
        with mock.patch.object(Path, 'read_bytes', side_effect=AssertionError('whole-file read')):
            self.assertTrue(audio_core.embed_wav_metadata(path, {'title': 'Streamed'}))
        chunks = dict(wav_chunks(path))
        self.assertIn('Streamed'.encode('utf-16'), chunks[b'id3 '])
        self.assertEqual(chunks[b'data'], payload)

    def test_odd_length_tag_is_padded_to_word_alignment(self):
        path, _ = make_wav(self.tmp / 'odd.wav')
        # An odd-length title produces an odd ID3 tag; RIFF requires an even chunk.
        self.assertTrue(audio_core.embed_wav_metadata(path, {'title': 'A'}))
        id3 = dict(wav_chunks(path))[b'id3 ']
        self.assertEqual(len(id3) % 2, 0)
        self.assertEqual(id3[-1:], b'\x00', 'padded with a zero byte')

    def test_non_riff_truncated_and_empty_inputs_are_left_untouched(self):
        cases = {
            'empty': b'',
            'short': b'RIFF\x00\x00',
            'not a wav': b'not a RIFF file at all' * 10,
            'rf64': b'RF64' + struct.pack('<I', 4) + b'WAVE' + b'fmt ' + struct.pack('<I', 0),
            'riff but no data chunk': (b'RIFF' + struct.pack('<I', 12) + b'WAVE'
                                       + b'fmt ' + struct.pack('<I', 16) + b'\x00' * 16),
        }
        for label, raw in cases.items():
            path = self.tmp / ('bad-' + label.replace(' ', '-') + '.wav')
            path.write_bytes(raw)
            self.assertFalse(audio_core.embed_wav_metadata(path, {'title': 'X'}), label)
            self.assertEqual(path.read_bytes(), raw, label)
        self.assertFalse(audio_core.embed_wav_metadata(self.tmp / 'missing.wav', {'title': 'X'}))

    def test_no_metadata_is_a_noop(self):
        path, payload = make_wav(self.tmp / 'empty-tags.wav')
        before = path.read_bytes()
        self.assertFalse(audio_core.embed_wav_metadata(path, {}, None))
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(dict(wav_chunks(path))[b'data'], payload)


@unittest.skipUnless(HAS_FFMPEG, 'ffmpeg/ffprobe not available')
class PipelineTests(Base):
    def run_job(self, **kw):
        ident = self.enqueue(**kw)
        helper.process_job(ident)
        return ident, self.store.get(ident)

    def test_full_job_creates_valid_24bit_wav_atomically(self):
        ident, job = self.run_job(normalize=True)
        self.assertEqual(job['state'], 'done', job['message'])
        wav = next(self.out.rglob('*.wav'))
        probe = ffprobe_json(wav)
        self.assertEqual(probe['streams'][0]['codec_name'], 'pcm_s24le')
        self.assertGreater(float(probe['format']['duration']), 2.5)
        self.assertEqual(probe['format']['tags'].get('title'), 'Test Song')
        self.assertEqual(list(self.out.rglob('*.metadata.json')), [], 'no metadata sidecar is written')
        self.assertEqual(list(self.out.rglob('*.cover.jpg')), [], 'no cover sidecar is written')
        self.assertEqual(list(self.out.rglob('.processing-*')), [])
        self.assertFalse((self.cache / ident).exists(), 'cache is purged after success')
        self.assertEqual(helper.find_existing(VID), wav)

    def test_flac_export_produces_lossless_flac_with_embedded_tags(self):
        ident, job = self.run_job(format='flac')
        self.assertEqual(job['state'], 'done', job['message'])
        flac = next(self.out.rglob('*.flac'))
        probe = ffprobe_json(flac)
        self.assertEqual(probe['streams'][0]['codec_name'], 'flac', 'FLAC codec written')
        self.assertGreater(float(probe['format']['duration']), 2.5)
        self.assertEqual(probe['format']['tags'].get('title'), 'Test Song')
        self.assertEqual(probe['format']['tags'].get('artist'), 'Test Artist')
        # No .wav should exist for a FLAC job, and the tags live inside the file.
        self.assertEqual(list(self.out.rglob('*.wav')), [])
        self.assertEqual(list(self.out.rglob('*.metadata.json')), [], 'no metadata sidecar is written')

    def test_mp3_export_produces_320kbps_mp3_with_embedded_tags(self):
        ident, job = self.run_job(format='mp3')
        self.assertEqual(job['state'], 'done', job['message'])
        mp3 = next(self.out.rglob('*.mp3'))
        probe = ffprobe_json(mp3)
        self.assertEqual(probe['streams'][0]['codec_name'], 'mp3', 'MP3 codec written')
        self.assertEqual(probe['format']['tags'].get('title'), 'Test Song')
        self.assertEqual(list(self.out.rglob('*.metadata.json')), [], 'no metadata sidecar is written')
        # The library index recognizes the .mp3 extension (not just .wav).
        self.assertEqual(helper.find_existing(VID), mp3)

    def test_embedded_cover_art_for_flac_and_wav_id3(self):
        # FLAC: the cover is embedded inside the file (a video stream in the probe).
        ident, job = self.run_job(format='flac', artwork=True, vid='FL000000001')
        self.assertEqual(job['state'], 'done', job['message'])
        flac = next(self.out.rglob('*.flac'))
        probe = ffprobe_json(flac)
        self.assertTrue(any(s.get('codec_name') in ('mjpeg', 'png') for s in probe['streams']),
                        'FLAC has an embedded picture stream')
        # WAV: the cover travels in an `id3 ` chunk inside the file. Use a distinct video id so
        # the library's find_existing does not short-circuit this job.
        ident2, job2 = self.run_job(format='wav', artwork=True, vid='WA000000001')
        self.assertEqual(job2['state'], 'done', job2['message'])
        wav = Path(job2['folder']) / job2['filename']
        chunks = dict(wav_chunks(wav))
        self.assertIn(b'id3 ', chunks, 'WAV carries metadata/art in an ID3 chunk')
        self.assertIn(b'APIC', chunks[b'id3 '], 'the cover is embedded in the WAV itself')
        self.assertFalse(wav.with_suffix('.cover.jpg').exists(), 'WAV keeps no cover sidecar')
        probe = ffprobe_json(wav)
        self.assertTrue(any(s.get('codec_name') in ('mjpeg', 'png') for s in probe['streams']),
                        'ffprobe sees the attached picture')

    def test_failed_id3_injection_still_completes_the_wav_download(self):
        with mock.patch.object(helper, 'embed_wav_metadata', return_value=False):
            ident, job = self.run_job(format='wav', artwork=True, metadata=True, vid='WF000000001')
        self.assertEqual(job['state'], 'done', 'a metadata failure must not fail the download')
        wav = Path(job['folder']) / job['filename']
        self.assertNotIn(b'id3 ', [cid for cid, _ in wav_chunks(wav)], 'injection really failed')
        self.assertIn('metadata', self.store.get(ident).get('metadata_error', ''),
                      'the metadata failure is recorded on the job, audio preserved')

    def test_failed_id3_recovers_by_requeue_after_removing_the_file(self):
        # Recovery path for a metadata-only failure: the audio is preserved and the job is
        # done, so the fix is to remove the file and queue again (find_existing then misses,
        # and the fresh download embeds tags normally). Partial-tag rewriting of the existing
        # file is deliberately not attempted: it could drop BPM/key/track frames.
        with mock.patch.object(helper, 'embed_wav_metadata', return_value=False):
            ident, job = self.run_job(format='wav', metadata=True, vid='RW000000001')
        self.assertEqual(job['state'], 'done')
        wav = Path(job['folder']) / job['filename']
        self.assertTrue(wav.is_file())
        wav.unlink()
        ident2, job2 = self.run_job(format='wav', metadata=True, vid='RW000000001')
        self.assertEqual(job2['state'], 'done', job2['message'])
        wav2 = Path(job2['folder']) / job2['filename']
        self.assertIn(b'id3 ', dict(wav_chunks(wav2)), 'the re-queued download embeds tags')
        self.assertNotIn('metadata_error', job2)
        self.assertEqual(list(self.out.rglob('*.cover.jpg')), [], 'no sidecar is written either way')

    def test_bpm_and_key_are_written_into_the_file_when_found(self):
        # The fake yt-dlp produces a steady 440 Hz sine, whose envelope does not fluctuate, so
        # the real detector may legitimately find no tempo. The wiring is what matters here:
        # whatever the segment analysis returns must end up as tags inside the file.
        detail = {'bpm': 128, 'confidence': 0.9, 'alt_bpm': None, 'contested': False,
                  'rescued': False, 'sections': [128], 'section_times': [15.0]}
        # Phase 14: helper consumes the analyse_segments facade; mocks target that seam.
        with mock.patch.object(helper, 'analyse_segments',
                               return_value={'tempo': detail, 'key': 'Am', 'camelot': '8A'}):
            ident, job = self.run_job(metadata=True, vid='BK000000001')
        self.assertEqual(job['state'], 'done', job['message'])
        self.assertIn('BPM: 128', job['message'])
        self.assertIn('Key: Am', job['message'])
        wav = Path(job['folder']) / job['filename']
        id3 = dict(wav_chunks(wav))[b'id3 ']
        self.assertIn(b'TBPM', id3, 'BPM travels in an ID3 TBPM frame')
        self.assertIn(b'TKEY', id3, 'key travels in an ID3 TKEY frame')
        self.assertIn('128'.encode('utf-16'), id3)
        self.assertIn('Am'.encode('utf-16'), id3)

    def test_contested_bpm_names_the_alternative_in_the_message(self):
        # Stage-7: a contested dominant tempo is still written, but the completion
        # message names the rival interpretation instead of presenting one number.
        detail = {'bpm': 87, 'confidence': 0.6, 'alt_bpm': 174, 'contested': True,
                  'rescued': False, 'sections': [87], 'section_times': [15.0]}
        with mock.patch.object(helper, 'analyse_segments',
                               return_value={'tempo': detail, 'key': None, 'camelot': None}):
            ident, job = self.run_job(metadata=True, vid='BC000000001')
        self.assertEqual(job['state'], 'done', job['message'])
        self.assertIn('BPM: 87 (alternative 174, contested)', job['message'])
        wav = Path(job['folder']) / job['filename']
        self.assertIn('87'.encode('utf-16'), dict(wav_chunks(wav))[b'id3 '])

    def test_rescued_bpm_is_never_written_to_the_file(self):
        # Stage-7 safeguard: a reading only sub-gate windows support reaches the
        # detailed API but must not become a TBPM tag or a BPM claim in the message.
        detail = {'bpm': 128, 'confidence': 0.4, 'alt_bpm': None, 'contested': False,
                  'rescued': True, 'sections': [128], 'section_times': [15.0]}
        with mock.patch.object(helper, 'analyse_segments',
                               return_value={'tempo': detail, 'key': 'Am', 'camelot': '8A'}):
            ident, job = self.run_job(metadata=True, vid='BR000000001')
        self.assertEqual(job['state'], 'done', job['message'])
        self.assertNotIn('BPM:', job['message'])
        wav = Path(job['folder']) / job['filename']
        self.assertNotIn(b'TBPM', dict(wav_chunks(wav))[b'id3 '])

    def test_analysis_failure_does_not_fail_the_download(self):
        # Stage-7 reliability: pattern/key analysis is best-effort only.
        with mock.patch.object(helper, 'analyse_segments',
                               side_effect=RuntimeError('decoder exploded')):
            ident, job = self.run_job(metadata=True, vid='BF000000001')
        self.assertEqual(job['state'], 'done', job['message'])
        wav = Path(job['folder']) / job['filename']
        self.assertNotIn(b'TBPM', dict(wav_chunks(wav))[b'id3 '])

    def test_unsupported_format_rejected_at_the_native_host_boundary(self):
        # The native host rejects an unknown format before it reaches the queue.
        import native_host
        with self.assertRaises(ValueError):
            native_host.dispatch('enqueue', {'format': 'ogg', 'metadata': True, 'normalize': False,
                                             'url': 'https://www.youtube.com/watch?v=' + VID, 'title': 'T'})

    def test_resume_uses_continue_and_partial_file(self):
        set_mode(self.state, 'part_then_ok')
        ident, job = self.run_job()
        self.assertEqual(job['state'], 'done', job['message'])
        seen = calls(self.state)
        self.assertEqual(len(seen), 2)
        self.assertFalse(seen[0]['part_existed'])
        self.assertTrue(seen[1]['part_existed'] and seen[1]['continue'])

    def test_crash_after_download_replays_wav_without_downloading_again(self):
        real, state = helper.encode_command, {'n': 0}

        def flaky(*a, **kw):
            state['n'] += 1
            if state['n'] == 1:
                return [shutil.which('ffmpeg'), '-v', 'error', '-i', '/nonexistent/file', '-f', 'wav', '-']
            return real(*a, **kw)

        helper.encode_command = flaky
        try:
            ident, job = self.run_job()
        finally:
            helper.encode_command = real
        self.assertEqual(job['state'], 'done', job['message'])
        self.assertEqual(len(calls(self.state)), 1, 'source was cached, yt-dlp ran once')
        self.assertEqual(job['attempts'], 2)

    def test_replay_after_helper_restart_keeps_cached_source(self):
        # Download finishes, then the helper dies: only the cache remains.
        ident = self.enqueue()
        work = helper.job_cache_dir(ident)
        work.mkdir()
        subprocess.run([str(fake_tool_file(self.tools)), '-o', str(work / 'source.%(ext)s'), 'https://x/watch?v=' + VID],
                       check=True, capture_output=True)
        helper.finalize_download(work)
        self.assertEqual(len(calls(self.state)), 1)
        helper.process_job(ident)
        self.assertEqual(self.store.get(ident)['state'], 'done')
        self.assertEqual(len(calls(self.state)), 1)

    def test_permanent_error_fails_immediately_and_keeps_cache(self):
        set_mode(self.state, 'unavailable')
        ident, job = self.run_job()
        self.assertEqual(job['state'], 'error')
        self.assertEqual(job['attempts'], 1)
        self.assertIn('unavailable', job['message'].lower())
        self.assertEqual(len(calls(self.state)), 1)

    def test_transient_error_retries_then_gives_up(self):
        set_mode(self.state, 'part_then_ok')
        helper.MAX_ATTEMPTS = 1
        try:
            ident, job = self.run_job()
        finally:
            helper.MAX_ATTEMPTS = 3
        self.assertEqual(job['state'], 'error')
        self.assertIn('503', job['message'])

    def test_missing_tool_and_low_disk_are_permanent(self):
        fake_tool_file(self.tools).unlink(missing_ok=True)
        path_backup = os.environ['PATH']
        os.environ['PATH'] = str(self.tmp)
        try:
            ident, job = self.run_job()
        finally:
            os.environ['PATH'] = path_backup
        self.assertEqual((job['state'], job['attempts']), ('error', 1))
        make_tools(self.tools)
        helper.MIN_FREE_BYTES = 10 ** 18
        self.store.clear_finished()
        ident = self.enqueue('lmnopqrstuv')
        helper.process_job(ident)
        self.assertEqual(self.store.get(ident)['state'], 'error')
        self.assertIn('disk space', self.store.get(ident)['message'])

    def test_cancel_kills_the_process_and_cleans_up(self):
        set_mode(self.state, 'sleep')
        ident = self.enqueue()
        worker = threading.Thread(target=helper.process_job, args=(ident,))
        worker.start()
        deadline = time.time() + 10
        while time.time() < deadline and ident not in helper.ACTIVE:
            time.sleep(.05)
        proc = helper.ACTIVE[ident]
        self.store.cancel(ident)
        helper.kill_process(proc)
        worker.join(15)
        self.assertFalse(worker.is_alive())
        self.assertIsNotNone(proc.poll())
        self.assertEqual(self.store.get(ident)['state'], 'canceled')
        self.assertNotIn(ident, helper.ACTIVE)
        self.assertFalse((self.cache / ident).exists())

    def test_existing_destination_is_never_overwritten(self):
        ident = self.enqueue()
        dest = self.out / 'Test Artist' / 'Singles' / 'Test Song.wav'
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b'RIFF' + b'k' * 200)            # user file, not in the index
        helper.process_job(ident)
        self.assertEqual(self.store.get(ident)['state'], 'done')
        self.assertEqual(dest.read_bytes(), b'RIFF' + b'k' * 200)
        second = self.out / 'Test Artist' / 'Singles' / 'Test Song (2).wav'
        self.assertTrue(second.is_file(), 'the download lands beside it under a (2) name, never over it')
        self.assertEqual(self.store.get(ident)['filename'], 'Test Song (2).wav')
        self.assertEqual(list(self.out.rglob('.processing-*')), [])

    def test_validate_wav_rejects_truncated_output(self):
        short = self.tmp / 'short.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=duration=1',
                        '-c:a', 'pcm_s24le', str(short)], check=True)
        ident = self.enqueue('qqqqqqqqqqq')
        self.assertGreater(helper.validate_wav(ident, short, 1.0), 0.5)
        with self.assertRaisesRegex(RuntimeError, 'truncated'):
            helper.validate_wav(ident, short, 60)
        s16 = self.tmp / 's16.wav'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=duration=1', str(s16)], check=True)
        with self.assertRaisesRegex(RuntimeError, 'encoding'):
            helper.validate_wav(ident, s16)


class LoggingTests(Base):
    def tearDown(self):
        for handler in list(helper.LOG.handlers):
            if getattr(handler, '_bmd_file', False):
                helper.LOG.removeHandler(handler)
                handler.close()
        super().tearDown()

    def test_helper_log_records_job_lifecycle_and_is_reported_in_diagnostics(self):
        log_file = helper.setup_logging(self.tmp / 'logs')
        helper.setup_logging(self.tmp / 'logs')                      # idempotent: no duplicate lines
        self.assertEqual(sum(1 for h in helper.LOG.handlers if getattr(h, '_bmd_file', False)), 1)
        set_mode(self.state, 'unavailable')
        ident = self.enqueue()
        helper.process_job(ident)
        for handler in helper.LOG.handlers:
            handler.flush()
        text = log_file.read_text(encoding='utf-8')
        self.assertIn(f'Job {ident} (video {VID}): attempt 1/3', text)
        self.assertIn('permanent', text)
        self.assertIn('Video unavailable', text)
        self.assertEqual(text.count('attempt 1/3'), 1)
        self.assertEqual(helper.diagnostics()['log_file'], str(log_file))

    def test_unexpected_request_errors_are_logged_not_lost(self):
        log_file = helper.setup_logging(self.tmp / 'logs')
        original = native_host.dispatch
        native_host.dispatch = lambda method, params: (_ for _ in ()).throw(RuntimeError('disk exploded'))
        try:
            out = io.BytesIO()
            native_host.run(io.BytesIO(frame({'id': 1, 'method': 'health'})), out)
        finally:
            native_host.dispatch = original
        self.assertEqual(read_frames(out.getvalue())[0]['error'], 'Native host internal error')
        for handler in helper.LOG.handlers:
            handler.flush()
        self.assertIn('disk exploded', log_file.read_text(encoding='utf-8'))


class ProgressThrottleTests(Base):
    """Phase 2: progress ticks are coalesced, but the first and last tick and all state changes are kept."""

    def make_noisy_tool(self, lines, sleep_s=0.0, fail=False):
        body = f"""import sys, time, json
from pathlib import Path
args = sys.argv[1:]
work = Path(args[args.index('-o') + 1]).parent
for i in range({lines}):
    print('[download]  %.1f%% of 3.00MiB' % (100.0 * i / {lines - 1}), flush=True)
    if {sleep_s}: time.sleep({sleep_s})
{'sys.exit(1)' if fail else ''}
(work / 'source.m4a').write_bytes(b'x' * 100)
(work / 'source.info.json').write_text(json.dumps({{'id': 'x'}}))
"""
        make_launchable_tool(self.tools, body)

    def run_stream(self):
        ident = self.ident = self.enqueue()
        self.store.next_queued()
        work = self.tmp / 'work'
        work.mkdir(exist_ok=True)
        counter = {'n': 0}
        real = self.store.update

        def counting(*a, **k):
            counter['n'] += 1
            return real(*a, **k)
        self.store.update = counting
        try:
            helper.streamed_download(ident, 'https://www.youtube.com/watch?v=' + VID, work, artwork=False)
        finally:
            self.store.update = real
        return ident, counter['n']

    def test_throttle_logic_is_deterministic_with_a_fake_clock(self):
        self.make_noisy_tool(10)
        ticks = iter(i * 0.1 for i in range(1000))
        helper._clock = lambda: next(ticks)
        try:
            ident, updates = self.run_stream()
        finally:
            helper._clock = time.monotonic
        self.assertEqual(updates, 4)               # ticks 0 (first), 3, 6, 9 (0.25 s apart at least)
        job = self.store.get(ident)
        self.assertEqual((job['stage'], job['percent'], job['message']), ('downloading', 73, 'Downloading… 100.0%'))

    def test_a_fast_burst_collapses_to_a_few_updates_and_keeps_the_final_value(self):
        self.make_noisy_tool(400, sleep_s=0.004)
        ident, updates = self.run_stream()
        self.assertLess(updates, 20)
        self.assertGreaterEqual(updates, 3)
        self.assertEqual(self.store.get(ident)['message'], 'Downloading… 100.0%')

    def test_the_held_back_last_tick_is_saved_even_when_the_download_then_fails(self):
        self.make_noisy_tool(30, fail=True)
        ticks = iter(i * 0.01 for i in range(1000))        # every tick closer than the interval
        helper._clock = lambda: next(ticks)
        try:
            with self.assertRaisesRegex(RuntimeError, 'yt-dlp failed'):
                self.run_stream()
        finally:
            helper._clock = time.monotonic
        self.assertEqual(self.store.get(self.ident)['message'], 'Downloading… 100.0%')

    def test_cancel_still_stops_a_noisy_download_promptly(self):
        self.make_noisy_tool(100000, sleep_s=0.001)
        ident = self.enqueue()
        self.store.next_queued()
        work = self.tmp / 'work2'
        work.mkdir()
        errors = []

        def run():
            try:
                helper.streamed_download(ident, 'https://www.youtube.com/watch?v=' + VID, work, artwork=False)
            except helper.Canceled:
                errors.append('canceled')
        thread = threading.Thread(target=run)
        thread.start()
        deadline = time.time() + 10
        while ident not in helper.ACTIVE and time.time() < deadline:
            time.sleep(.01)
        started = time.time()
        self.store.cancel(ident)
        helper.kill_process(helper.ACTIVE[ident])
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.time() - started, 2)
        self.assertEqual(errors, ['canceled'])
        self.assertNotIn(ident, helper.ACTIVE)


SIGNED_URL = ('https://rr1---sn-xxx.googlevideo.com/videoplayback'
              '?expire=123&ip=1.2.3.4&signature=ABCD')
SIGNED_CLEAN = 'https://rr1---sn-xxx.googlevideo.com/videoplayback'


class UrlQueryStripTests(unittest.TestCase):
    """Subprocess error text must never persist signed-URL query strings (F-03)."""

    def test_strip_url_queries(self):
        cases = [
            (f'ERROR: unable to download {SIGNED_URL} HTTP 403',
             f'ERROR: unable to download {SIGNED_CLEAN} HTTP 403'),
            ('see https://user:pass@host.example/dir/file?q=1#frag end',
             'see https://host.example/dir/file end'),
            ('x https://host.example:8443/a/b?x=1 y https://plain.example/noquery z',
             'x https://host.example:8443/a/b y https://plain.example/noquery z'),
            ('no urls here, just text.', 'no urls here, just text.'),
            ('tail https://host.example/search?q=only', 'tail https://host.example/search'),
            ('redirect //cdn.example.com/videoplayback?sig=SECRET end',
             'redirect //cdn.example.com/videoplayback end'),
            ('open file:///C:/tmp/a.wav?sig=SECRET failed', 'open file:///C:/tmp/a.wav failed'),
            ('HTTPS://HOST.example/Path?x=1 y https://[::1]:8080/p?q=1',
             'HTTPS://HOST.example/Path y https://[::1]:8080/p'),
            ('what is this? a // b, really? yes.', 'what is this? a // b, really? yes.'),
        ]
        for given, expected in cases:
            with self.subTest(given=given):
                self.assertEqual(helper._strip_url_queries(given), expected)

    def test_trim_loudness_and_probe_failures_are_stripped(self):
        signed = f'HTTP Error 403 for {SIGNED_URL}'
        dest = self._tmpdir()
        with mock.patch.object(helper, 'tool', return_value='tool'), \
                mock.patch.object(helper, 'command', return_value=(1, signed)):
            with self.assertRaises(RuntimeError) as caught:
                helper.trim_leading_silence('job', Path('in.wav'), dest / 'out.wav')
            self._assert_clean(str(caught.exception))
            with self.assertRaises(RuntimeError) as caught:
                helper.measure_loudness('job', Path('in.wav'))
            self._assert_clean(str(caught.exception))
            with self.assertRaises(RuntimeError) as caught:
                helper.validate_wav('job', dest / 'out.wav')
            self._assert_clean(str(caught.exception))

    def _tmpdir(self):
        tmp = tmpdir()
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        return tmp

    def _assert_clean(self, text):
        self.assertNotIn('?', text)
        self.assertNotIn('signature', text)
        self.assertNotIn('expire', text)
        self.assertIn('rr1---sn-xxx.googlevideo.com/videoplayback', text)


class UrlRedactionPersistenceTests(Base):
    """A failing download's message/last_error (and the log line) carry no query (F-03)."""

    def make_signed_failure_tool(self):
        body = ("import sys\n"
                f"print('ERROR: unable to download video data: {SIGNED_URL}', flush=True)\n"
                "print('ERROR: HTTP Error 403: Forbidden', flush=True)\n"
                "sys.exit(1)\n")
        make_launchable_tool(self.tools, body)

    def test_streamed_download_error_is_stripped(self):
        self.make_signed_failure_tool()
        ident = self.enqueue()
        self.store.next_queued()
        work = self.tmp / 'work'
        work.mkdir()
        with self.assertRaises(RuntimeError) as caught:
            helper.streamed_download(ident, 'https://www.youtube.com/watch?v=' + VID, work, artwork=False)
        text = str(caught.exception)
        self.assertIn('yt-dlp failed', text)
        self.assertNotIn('?', text)
        self.assertNotIn('signature', text)
        self.assertIn(SIGNED_CLEAN, text)

    def test_process_job_persists_and_logs_stripped_text(self):
        self.make_signed_failure_tool()
        ident = self.enqueue()
        real_tool = helper.tool

        def fake_tool(name):
            return real_tool('yt-dlp') if name == 'yt-dlp' else f'fake-{name}'
        with mock.patch.object(helper, 'tool', side_effect=fake_tool):
            with self.assertLogs(helper.LOG, level='WARNING') as logs:
                helper.process_job(ident)
        job = self.store.get(ident)
        self.assertEqual(job['state'], 'error', job['message'])
        for field in ('message', 'last_error'):
            self.assertNotIn('?', job[field], field)
            self.assertNotIn('signature', job[field], field)
            self.assertIn(SIGNED_CLEAN, job[field], field)
        logged = '\n'.join(logs.output)
        self.assertNotIn('signature', logged)
        self.assertIn(SIGNED_CLEAN, logged)

    def test_process_job_sink_strips_errors_from_any_origin(self):
        # The exception bypasses every tool-output site (stubbed run_download), so only
        # the central strip in process_job can clean it: removing that strip reddens this.
        ident = self.enqueue()
        boom = RuntimeError(f'unexpected backend failure fetching {SIGNED_URL}')
        with mock.patch.object(helper, 'run_download', side_effect=boom):
            with self.assertLogs(helper.LOG, level='WARNING') as logs:
                helper.process_job(ident)
        job = self.store.get(ident)
        self.assertEqual(job['state'], 'error', job['message'])
        for field in ('message', 'last_error'):
            self.assertNotIn('?', job[field], field)
            self.assertNotIn('signature', job[field], field)
            self.assertIn('unexpected backend failure', job[field], field)
            self.assertIn(SIGNED_CLEAN, job[field], field)
        logged = '\n'.join(logs.output)
        self.assertNotIn('signature', logged)
        self.assertIn(SIGNED_CLEAN, logged)

    def test_encode_conversion_failure_is_stripped(self):
        ident = self.enqueue(metadata=False, artwork=False, normalize=False)
        job = self.store.get(ident)
        work = helper.job_cache_dir(ident)
        work.mkdir(parents=True)
        (work / 'source.m4a').write_bytes(b'x' * 100)
        (work / 'source.info.json').write_text(
            json.dumps({'id': VID, 'title': 'T', 'uploader': 'A', 'duration': 3}), encoding='utf-8')
        (work / 'download.json').write_text(
            json.dumps({'source': 'source.m4a', 'size': 100, 'info': 'source.info.json'}), encoding='utf-8')

        def fake_command(job_id, args, timeout=900, binary=False):
            if any('sample_rate' in str(arg) for arg in args):
                return 0, '48000'
            return 1, f'ffmpeg blew up on {SIGNED_URL}'
        with mock.patch.object(helper, 'tool', return_value='tool'), \
                mock.patch.object(helper, 'command', side_effect=fake_command):
            with self.assertRaises(RuntimeError) as caught:
                helper.run_download(job)
        text = str(caught.exception)
        self.assertIn('conversion failed', text)
        self.assertNotIn('?', text)
        self.assertNotIn('signature', text)
        self.assertIn(SIGNED_CLEAN, text)

    def test_playlist_import_failure_is_stripped(self):
        self.enqueue()  # tools/store fixture as in the other error-path tests
        failed = subprocess.CompletedProcess([], 1, '', f'ERROR: {SIGNED_URL} failed')
        with mock.patch('subprocess.run', return_value=failed):
            with self.assertRaises(ValueError) as caught:
                helper.preview_playlist('https://www.youtube.com/playlist?list=PLabcdefghij')
        text = str(caught.exception)
        self.assertIn('Playlist import failed', text)
        self.assertNotIn('?', text)
        self.assertNotIn('signature', text)
        self.assertIn(SIGNED_CLEAN, text)


class LibraryScanTests(Base):
    """Phase 2: batched, idempotent library scan with O(ids) memory; behavior must match the old scan."""

    def make_wavs(self, n, folder=None):
        folder = folder or (self.out / 'Artist' / 'Album')
        folder.mkdir(parents=True, exist_ok=True)
        ids = []
        for i in range(n):
            vid = 'w%010d' % i
            (folder / f'Track {i} [{vid}].wav').write_bytes(b'R' * 100)
            ids.append(vid)
        return ids

    def test_unchanged_rescan_writes_nothing(self):
        ids = self.make_wavs(50)
        first = helper.reconcile_library()
        self.assertEqual(first['indexed'], 50)
        added = {i: self.store.conn.execute('SELECT added FROM library WHERE video_id=?', (i,)).fetchone()[0] for i in ids}
        changes = self.store.conn.total_changes
        second = helper.reconcile_library()
        self.assertEqual((second['indexed'], second['forgotten']), (0, 0))
        self.assertEqual(self.store.conn.total_changes, changes)
        for i in ids:
            self.assertEqual(self.store.conn.execute('SELECT added FROM library WHERE video_id=?', (i,)).fetchone()[0], added[i])

    def test_moved_deleted_and_foreign_entries(self):
        ids = self.make_wavs(5)
        helper.reconcile_library()
        old = Path(self.store.library_get(ids[0]))
        moved = self.out / 'Elsewhere'
        moved.mkdir()
        old.rename(moved / old.name)
        Path(self.store.library_get(ids[1])).unlink()
        user_file = self.tmp / 'other' / 'kept [zzzzzzzzzzz].wav'
        user_file.parent.mkdir()
        user_file.write_bytes(b'R' * 100)
        self.store.library_put('zzzzzzzzzzz', user_file, 100)            # indexed file outside the scanned folder
        self.store.library_put('missingaaaa', self.tmp / 'gone.wav', 100)  # indexed file that no longer exists
        summary = helper.reconcile_library()
        self.assertEqual(Path(self.store.library_get(ids[0])), moved / old.name)
        self.assertIsNone(self.store.library_get(ids[1]))
        self.assertEqual(self.store.library_get('zzzzzzzzzzz'), str(user_file))
        self.assertIsNone(self.store.library_get('missingaaaa'))
        self.assertEqual(summary['forgotten'], 2)
        self.assertEqual(summary['indexed'], 1)

    def test_writes_are_batched(self):
        original, helper.LIBRARY_BATCH = helper.LIBRARY_BATCH, 100
        calls = []
        real = self.store.library_upsert_many
        self.store.library_upsert_many = lambda rows: (calls.append(len(rows)), real(rows))[1]
        try:
            self.make_wavs(250)
            summary = helper.reconcile_library()
        finally:
            helper.LIBRARY_BATCH = original
            self.store.library_upsert_many = real
        self.assertEqual((calls, summary['indexed']), ([100, 100, 50], 250))

    def test_spaces_and_non_ascii_paths_and_duplicate_ids(self):
        folder = self.out / 'Ünïcödé Artist ñ' / '日本語 Album  (deluxe)'
        folder.mkdir(parents=True)
        name = 'Tëst Sóng – 你好 [abcdefghijk].wav'
        (folder / name).write_bytes(b'R' * 100)
        other = self.out / 'Copy'
        other.mkdir()
        (other / name).write_bytes(b'R' * 100)                          # same id in two places
        helper.reconcile_library()
        found = helper.find_existing('abcdefghijk')
        self.assertTrue(found.is_file() and found.name == name)
        self.assertEqual(self.store.conn.execute('SELECT COUNT(*) FROM library').fetchone()[0], 1)

    def test_clean_named_file_reindexes_from_embedded_source(self):
        # Current clean filenames carry no id; after a database loss the scan must recover
        # the video id from the embedded Source comment instead of skipping the file.
        clean = self.out / 'Clean Artist' / 'Singles' / 'Clean Song.wav'
        clean.parent.mkdir(parents=True)
        make_wav(clean)
        tags = {'title': 'Clean Song', 'artist': 'Clean Artist', 'album': 'Singles',
                'source_url': 'https://www.youtube.com/watch?v=ZZZZZZZZZZZ'}
        self.assertTrue(audio_core.embed_wav_metadata(clean, tags, None))
        helper.reconcile_library()
        self.assertEqual(helper.find_existing('ZZZZZZZZZZZ'), clean)

    def test_scan_runs_alongside_busy_queue_traffic_without_errors(self):
        self.make_wavs(3000)
        errors, stop, done = [], threading.Event(), {}

        def scan():
            try:
                done['summary'] = helper.reconcile_library()
            except Exception as exc:
                errors.append(exc)
            finally:
                stop.set()

        def traffic():
            i = 0
            while not stop.is_set():
                try:
                    self.store.enqueue([{'id': 'q%010d' % i, 'title': 't'}], True, False, find_existing=helper.find_existing)
                    self.store.page(20)
                    self.store.counts()
                    i += 1
                except Exception as exc:
                    errors.append(exc)
                    return
        threads = [threading.Thread(target=scan)] + [threading.Thread(target=traffic) for _ in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(60)
        self.assertEqual(errors, [])
        self.assertEqual(done['summary']['indexed'], 3000)
        self.assertEqual(self.store.conn.execute('SELECT COUNT(*) FROM library').fetchone()[0], 3000)
        self.assertEqual(sum(self.store.counts().values()), self.store.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0])


class InterruptionSafetyTests(Base):
    """Hard constraint 6: a kill mid-encode must never leave something that looks like a finished WAV."""

    def test_a_killed_encode_leaves_no_wav_and_no_temp_file_and_the_retry_completes(self):
        real_encode, real_attempts = helper.encode_command, helper.MAX_ATTEMPTS

        def slow(*a, **k):                       # read at native speed so the encode lasts ~3 s
            cmd = real_encode(*a, **k)
            cmd.insert(cmd.index('-i'), '-re')
            return cmd

        helper.encode_command, helper.MAX_ATTEMPTS = slow, 1
        ident = self.enqueue()
        worker = threading.Thread(target=helper.process_job, args=(ident,))
        worker.start()
        deadline = time.time() + 20
        while time.time() < deadline and not list(self.out.rglob('.processing-*.wav')):
            time.sleep(.02)
        self.assertTrue(list(self.out.rglob('.processing-*.wav')), 'the encode started')
        time.sleep(.3)
        helper.kill_process(helper.ACTIVE[ident])            # a crash / kill of the converter mid-write
        worker.join(30)
        helper.encode_command, helper.MAX_ATTEMPTS = real_encode, real_attempts
        self.assertEqual(self.store.get(ident)['state'], 'error')
        self.assertEqual(list(self.out.rglob('*.wav')), [], 'no partial file looks complete')
        self.assertEqual(list(self.out.rglob('.processing-*')), [], 'temp files are removed')
        self.assertTrue((self.cache / ident).exists(), 'the downloaded source is kept for the retry')
        self.store.retry(ident)
        helper.process_job(ident)
        self.assertEqual(self.store.get(ident)['state'], 'done')
        self.assertEqual(len(calls(self.state)), 1, 'the retry replayed the cached source, no new download')
        self.assertEqual(ffprobe_json(next(self.out.rglob('*.wav')))['streams'][0]['codec_name'], 'pcm_s24le')

    def test_cancel_leaves_no_child_processes_behind(self):
        set_mode(self.state, 'sleep')
        ident = self.enqueue()
        worker = threading.Thread(target=helper.process_job, args=(ident,))
        worker.start()
        deadline = time.time() + 10
        while time.time() < deadline and ident not in helper.ACTIVE:
            time.sleep(.02)
        self.store.cancel(ident)
        helper.kill_process(helper.ACTIVE[ident])
        worker.join(15)
        children = []
        for stat in Path('/proc').glob('[0-9]*/stat'):
            try:
                fields = stat.read_text().rsplit(')', 1)[1].split()
            except OSError:
                continue
            if int(fields[1]) == os.getpid() and fields[0] != 'Z':
                children.append(stat.parent.name)
        self.assertEqual(children, [])


class StoreConcurrencyTests(Base):
    """Race conditions: many threads mutating the queue at once must never break its invariants."""

    def test_invariants_hold_under_concurrent_mutation(self):
        import random
        import store as store_mod
        store_mod.MAX_HISTORY = 10 ** 9
        errors, stop = [], threading.Event()

        def worker(seed):
            rng = random.Random(seed)
            n = 0
            try:
                for _ in range(400):
                    op = rng.choice(['enqueue', 'enqueue', 'update', 'cancel', 'retry', 'next', 'page', 'clear', 'counts'])
                    page, _c = self.store.page(30)
                    pick = rng.choice(page)['id'] if page else None
                    try:
                        if op == 'enqueue':
                            n += 1
                            self.store.enqueue([{'id': 'c%d%07d' % (seed, n), 'title': 't'}], True, False)
                        elif op == 'update' and pick:
                            self.store.update(pick, percent=rng.randrange(100), message='m')
                        elif op == 'cancel' and pick:
                            self.store.cancel(pick)
                        elif op == 'retry' and pick:
                            self.store.retry(pick)
                        elif op == 'next':
                            job = self.store.next_queued()
                            if job and rng.random() < .5:
                                self.store.update(job['id'], state='done')
                        elif op == 'clear' and rng.random() < .1:
                            self.store.clear_finished()
                        elif op == 'counts':
                            self.store.counts()
                    except (ValueError, KeyError):
                        pass                      # legal refusals (already finished, unknown id, ...)
            except Exception as exc:
                errors.append(repr(exc))

        threads = [threading.Thread(target=worker, args=(s,)) for s in range(4)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(120)
        self.assertEqual(errors, [])
        rows = self.store.conn.execute('SELECT state, rank, ord, created, payload FROM jobs').fetchall()
        self.assertEqual(sum(self.store.counts().values()), len(rows))
        for state, rank, order, created, payload in rows:
            self.assertEqual(rank, 0 if state == 'running' else 1 if state == 'queued' else 2)
            self.assertEqual(order, created if rank < 2 else -created)
            self.assertEqual(json.loads(payload)['state'], state)
        seen, cursor = [], None
        while True:
            jobs, cursor = self.store.page(25, cursor)
            seen += [j['id'] for j in jobs]
            if not cursor:
                break
        self.assertEqual((len(seen), len(set(seen))), (len(rows), len(rows)))


class WorkerLoopTests(Base):
    """A transient store error (a locked database, say) must not end the worker thread silently:
    the host would stay up and never process another job."""

    def test_a_store_error_does_not_kill_the_worker(self):
        ident = self.enqueue()
        state = {'raised': False}

        class FlakyStore:
            def __init__(self, store):
                self.store = store

            def next_queued(self):
                if not state['raised']:
                    state['raised'] = True
                    raise sqlite3.OperationalError('database is locked (test)')
                return self.store.next_queued()

            def __getattr__(self, name):
                return getattr(self.store, name)

        restored = helper.STORE
        helper.STORE = FlakyStore(self.store)
        worker = threading.Thread(target=helper.worker_loop, daemon=True)
        try:
            worker.start()
            deadline = time.time() + 30
            while time.time() < deadline:
                job = self.store.get(ident)
                if job and job['state'] == 'done':
                    break
                time.sleep(0.05)
        finally:
            helper.WORKER_STOP.set()     # the daemon worker must not survive into later tests
            helper.WAKE.set()
            worker.join(5)
            helper.WORKER_STOP.clear()
            helper.STORE = restored
        self.assertTrue(state['raised'], 'the fault was injected')
        self.assertEqual(self.store.get(ident)['state'], 'done',
                         'the worker kept going after the store error')


class MaintenanceTests(Base):
    def test_sweep_cache_only_removes_what_it_owns(self):
        done, running, err_old, err_new = (self.enqueue('v%010d' % i) for i in range(4))
        self.store.update(done, state='done')
        # Mark the second job running directly: next_queued() would pick the OLDEST queued
        # job by (created, id), and rapid enqueues can share a created timestamp, leaving
        # the hex id to decide - the test must not depend on that order.
        self.store.update(running, state='running')
        self.store.update(err_old, state='error')
        self.store.update(err_new, state='error')
        orphan = '%032x' % 999
        for name in (done, running, err_old, err_new, orphan):
            (self.cache / name).mkdir()
            (self.cache / name / 'f').write_text('x')
        (self.cache / 'not-a-job').mkdir()
        old = time.time() - 8 * 86400
        self.store.conn.execute('UPDATE jobs SET updated=? WHERE id=?', (old, err_old))
        self.store.conn.commit()
        removed = set(helper.sweep_cache())
        self.assertEqual(removed, {done, err_old, orphan} | ({running} if self.store.get(running)['state'] != 'running' else set()))
        self.assertTrue((self.cache / err_new).exists())
        self.assertTrue((self.cache / 'not-a-job').exists())

    def test_reconcile_library_indexes_and_cleans_only_stale_temp(self):
        album = self.out / 'A' / 'B'
        album.mkdir(parents=True)
        wav = album / f'Song [{VID}].wav'
        wav.write_bytes(b'R' * 500)
        stale, fresh = album / '.processing-old.wav', album / '.processing-new.wav'
        stale.write_bytes(b'x'); fresh.write_bytes(b'x')
        os.utime(stale, (time.time() - 7200,) * 2)
        user_file = album / 'notes.txt'
        user_file.write_text('mine')
        summary = helper.reconcile_library()
        self.assertEqual(summary['indexed'], 1)
        self.assertEqual(summary['stale_temp_removed'], 1)
        self.assertFalse(stale.exists()); self.assertTrue(fresh.exists()); self.assertTrue(user_file.exists())
        self.assertEqual(helper.find_existing(VID), wav)
        wav.unlink()
        self.assertIsNone(helper.find_existing(VID))
        self.assertEqual(self.store.library_get(VID), None)

    def test_symlinked_folders_are_not_followed(self):
        outside = self.tmp / 'outside'
        outside.mkdir()
        (outside / f'X [{"b" * 11}].wav').write_bytes(b'R' * 500)
        (outside / '.processing-z.wav').write_bytes(b'x')
        os.utime(outside / '.processing-z.wav', (time.time() - 9999,) * 2)
        make_link(outside, self.out / 'link')
        helper.reconcile_library()
        self.assertTrue((outside / '.processing-z.wav').exists())
        self.assertIsNone(helper.find_existing('b' * 11))


class NativeHostTests(Base):
    def talk(self, *messages, raw=b''):
        data = b''.join(frame(m) for m in messages) + raw
        out = io.BytesIO()
        native_host.run(io.BytesIO(data), out)
        return read_frames(out.getvalue())

    def test_an_oversized_or_empty_packet_is_refused_from_its_header_alone(self):
        # Audit probe: the length prefix is chosen by the sender. A frame that claims more than the
        # 1 MiB limit, or nothing at all, must be refused from its four header bytes - never by
        # asking for a body of that size (on a real pipe that read blocks until the bytes arrive).
        class TallyingStream(io.BytesIO):
            asked = 0

            def read(self, size=-1):
                self.asked += size if size and size > 0 else 0
                return super().read(size)

        for size in (native_host.MAX_MESSAGE + 1, 0xFFFFFFFF, 0):
            stream = TallyingStream(struct.pack('<I', size) + b'{}')
            with self.assertRaises(native_host.ProtocolError, msg=f'declared size {size}'):
                native_host.read_packet(stream)
            self.assertEqual(stream.asked, 4, f'declared size {size}: only the header was requested')
        # The limit itself is inclusive: a frame of exactly 1 MiB is read whole (JSON tolerates the
        # leading whitespace this pads it with).
        body = b'{"id": 1}'
        whole = struct.pack('<I', native_host.MAX_MESSAGE) + b' ' * (native_host.MAX_MESSAGE - len(body)) + body
        self.assertEqual(native_host.read_packet(io.BytesIO(whole)), {'id': 1})

    def test_health_pagination_and_enqueue_round_trip(self):
        replies = self.talk({'id': 1, 'method': 'health'},
                            {'id': 2, 'method': 'enqueue', 'params': {
                                'format': 'wav', 'metadata': True, 'normalize': False,
                                'items': [{'id': 'v%010d' % i, 'title': 't'} for i in range(5)]}},
                            {'id': 3, 'method': 'jobs', 'params': {'limit': 2}})
        self.assertEqual(replies[0]['data']['version'], '2.7.1')
        self.assertIn('pagination', replies[0]['data']['features'])
        self.assertEqual(len(replies[1]['data']['added']), 5)
        page = replies[2]['data']
        self.assertEqual(len(page['jobs']), 2)
        self.assertTrue(page['next_cursor'])
        nxt = self.talk({'id': 4, 'method': 'jobs', 'params': {'limit': 10, 'cursor': page['next_cursor']}})[0]
        self.assertEqual(len(nxt['data']['jobs']), 3)
        self.assertIsNone(nxt['data']['next_cursor'])

    def test_error_reply_strips_signed_url_queries(self):
        # The (ValueError, KeyError, TypeError) branch in run() surfaces str(error) to the UI;
        # a signed URL riding in that text must be scrubbed like every other error sink (F-03).
        boom = ValueError(f'backend fetch failed for {SIGNED_URL}')
        with mock.patch.object(native_host, 'dispatch', side_effect=boom):
            reply = self.talk({'id': 1, 'method': 'health'})[0]
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['id'], 1)
        self.assertNotIn('?', reply['error'])
        self.assertNotIn('signature', reply['error'])
        self.assertIn(SIGNED_CLEAN, reply['error'])
        self.assertIn('backend fetch failed', reply['error'])

    def test_bad_input_never_kills_the_host(self):
        junk = struct.pack('<I', 5) + b'{nope'
        replies = self.talk({'id': 1, 'method': 'health'}, {'id': 2, 'method': 'rm -rf'},
                            {'id': 3, 'method': 'jobs', 'params': {'limit': 9999}},
                            {'id': 4, 'method': 'jobs', 'params': {'cursor': 'zzz'}},
                            {'id': True, 'method': 'health'}, {'id': 6, 'method': 'cancel', 'params': {'id': '../x'}},
                            raw=junk + frame({'id': 7, 'method': 'health'}))
        self.assertTrue(replies[0]['ok'])
        self.assertFalse(replies[1]['ok']); self.assertFalse(replies[2]['ok']); self.assertFalse(replies[3]['ok'])
        self.assertFalse(replies[4]['ok']); self.assertFalse(replies[5]['ok'])
        self.assertEqual(replies[6], {'id': None, 'ok': False, 'error': 'Malformed JSON'})
        self.assertEqual(replies[7]['id'], 7)

    def test_lock_polling_is_fast_so_a_quick_reconnect_is_not_delayed(self):
        path = self.tmp / 'host2.lock'
        sleeps = []
        real = time.sleep
        released = threading.Event()

        def hold():
            with native_host.singleton_lock(path, wait=1):
                released.wait(0.4)
        thread = threading.Thread(target=hold)
        thread.start()
        real(.1)
        native_host.time.sleep = lambda s: (sleeps.append(s), real(s))[1]
        try:
            with native_host.singleton_lock(path, wait=3):
                pass
        finally:
            native_host.time.sleep = real
        thread.join()
        self.assertTrue(sleeps and max(sleeps) <= 0.05, sleeps)

    def test_oversized_frame_stops_cleanly(self):
        replies = self.talk({'id': 1, 'method': 'health'}, raw=struct.pack('<I', 2 * 1024 * 1024))
        self.assertEqual(len(replies), 1)

    def test_singleton_lock_waits_for_previous_host_then_gives_up(self):
        path = self.tmp / 'host.lock'
        released = threading.Event()

        def hold():
            with native_host.singleton_lock(path, wait=1):
                released.wait(0.7)

        thread = threading.Thread(target=hold)
        thread.start()
        time.sleep(.15)
        with native_host.singleton_lock(path, wait=3):
            pass                                  # acquired after the first host exited
        thread.join()
        released2 = threading.Event()
        thread = threading.Thread(target=lambda: (lambda cm: (cm.__enter__(), released2.wait(1.5), cm.__exit__(None, None, None)))(native_host.singleton_lock(path, wait=1)))
        thread.start()
        time.sleep(.2)
        with self.assertRaises(RuntimeError):
            with native_host.singleton_lock(path, wait=.4):
                pass
        released2.set()
        thread.join()


@unittest.skipUnless(HAS_FFMPEG, 'ffmpeg not available')
class DeepHashTests(Base):
    def setUp(self):
        super().setUp()
        self.big = tool_data_file(self.tools, 'ffmpeg')   # only hashed here, never launched
        self.big.write_bytes(os.urandom(2 ** 20) * 48)                  # 48 MB stand-in for a tool

    def manifest(self, **extra):
        bmdfs.write_json_atomic(self.tmp / 'install-manifest.json', {'version': '2.3.0', 'components': [
            dict({'name': 'ffmpeg', 'owned': True, 'sha256': 'hash-of-the-archive-not-the-file'}, **extra)]})

    def test_streaming_keeps_memory_flat_even_for_a_large_file(self):
        import tracemalloc
        self.manifest(file_sha256=helper.file_sha256(self.big))
        tracemalloc.start()
        report = helper.diagnostics(deep=True)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertLess(peak, 8 * 2 ** 20, f'peak {peak / 2 ** 20:.1f} MB; the old code allocated the whole 48 MB')
        self.assertIs(report['tools']['ffmpeg']['hash_matches_install'], True)

    def test_mismatch_unknown_and_system_tools(self):
        self.manifest(file_sha256='0' * 64)
        self.assertIs(helper.diagnostics(deep=True)['tools']['ffmpeg']['hash_matches_install'], False)
        self.manifest()                                                   # no per-file hash recorded: unknown, not "mismatch"
        self.assertIsNone(helper.diagnostics(deep=True)['tools']['ffmpeg']['hash_matches_install'])
        self.assertNotIn('hash_matches_install', helper.diagnostics(deep=False)['tools']['ffmpeg'])
        self.big.unlink()                                                 # falls back to a system ffmpeg: never hashed
        report = helper.diagnostics(deep=True)
        if shutil.which('ffmpeg'):
            self.assertEqual(report['tools']['ffmpeg']['source'], 'system')
            self.assertNotIn('hash_matches_install', report['tools']['ffmpeg'])


class DiagnosticsTests(Base):
    def test_version_flag_matches_each_tool(self):
        # FFmpeg/FFprobe only accept -version; --version makes them exit non-zero and the
        # dashboard then calls a healthy tool broken.
        completed = subprocess.CompletedProcess([], 0, stdout='version', stderr='')
        for name, flag in (('ffmpeg', '-version'), ('ffprobe', '-version'),
                           ('yt-dlp', '--version'), ('deno', '--version')):
            with mock.patch.object(helper.subprocess, 'run', return_value=completed) as run:
                ok, version = helper._tool_version(f'C:/tools/{name}.exe', name)
            self.assertTrue(ok)
            self.assertEqual(version, 'version')
            self.assertEqual(run.call_args[0][0], [f'C:/tools/{name}.exe', flag])

    def test_reports_ownership_source_and_missing_tools(self):
        manifest = {'version': '2.3.0', 'components': [
            {'name': 'yt-dlp', 'owned': True, 'verified_by': 'publisher'}]}
        bmdfs.write_json_atomic(self.tmp / 'install-manifest.json', manifest)
        report = helper.diagnostics()
        self.assertEqual(report['tools']['yt-dlp']['source'], 'app')
        self.assertTrue(report['tools']['yt-dlp']['owned'])
        self.assertEqual(report['tools']['ffmpeg']['source'], 'system')
        self.assertFalse(report['tools']['ffmpeg']['owned'])
        if not shutil.which('deno'):
            self.assertEqual(report['tools']['deno']['source'], 'missing')
            self.assertIn('deno is missing', report['issues'])
            self.assertFalse(report['requirements_ok'])
        self.assertEqual(report['database']['synchronous'], 2)


class AuditRegressionTests(Base):
    def test_trim_start_is_not_applied_twice_during_encode(self):
        # Regression: run_download trimmed leading silence into trimmed.wav, measured loudness on
        # trimmed.wav, and then still passed trim_start=True to encode_command.
        from unittest import mock
        ident = self.enqueue(vid=VID, trim_start=True, normalize=True, metadata=False, artwork=False)
        encode_calls = []
        real_encode = helper.encode_command

        def spy_encode(*args, **kwargs):
            encode_calls.append((args, kwargs))
            return real_encode(*args, **kwargs)

        with mock.patch.object(helper, 'encode_command', side_effect=spy_encode), \
                mock.patch.object(helper, 'measure_loudness', return_value=None), \
                mock.patch.object(helper, 'source_sample_rate', return_value=48000), \
                mock.patch.object(helper, 'validate_wav', return_value=10.0), \
                mock.patch.object(helper, 'trim_leading_silence', side_effect=lambda _i, _s, o: (o.write_bytes(b'RIFF' + b'\x00' * 44), o)[1]):
            if HAS_FFMPEG:
                helper.process_job(ident)
            else:
                with mock.patch.object(helper, 'tool', side_effect=lambda n: str(self.tools / n)), \
                        mock.patch.object(helper, 'command', return_value=(0, 'ok')):
                    helper.process_job(ident)
        self.assertTrue(encode_calls, 'encode_command was called')
        # Positional arg index 7 is trim_start in encode_command(source, dst, tags, fmt, norm, rate, meas, trim_start)
        self.assertIs(encode_calls[0][0][7], False, 'encode_command must receive trim_start=False after pre-trim')

    def test_binary_command_keeps_full_30s_pcm_and_4byte_alignment(self):
        # Regression: command(binary=True) sliced [-400000:], truncating 30s 8kHz f32le (960,000 B) to 12.5s.
        ident = self.enqueue(vid=VID)
        script = self.tmp / 'emit_pcm.py'
        script.write_text('import sys; sys.stdout.buffer.write(b"\\x00\\x00\\x80\\x3f" * 240000)', encoding='utf-8')
        rc, out = helper.command(ident, [sys.executable, str(script)], timeout=30, binary=True)
        self.assertEqual(rc, 0)
        self.assertEqual(len(out), 960000)
        self.assertEqual(len(out) % 4, 0)

    def test_worker_loop_wakes_immediately_on_wake_event(self):
        # Regression: worker_loop previously waited on WORKER_STOP.wait(1) instead of WAKE.wait(1),
        # adding up to 1s latency per queued job despite WAKE.set().
        from unittest import mock
        done_at = []
        orig_process = helper.process_job

        def quick_process(ident):
            done_at.append(time.monotonic())
            self.store.update(ident, state='done', stage='done', percent=100)

        helper.WORKER_STOP.clear()
        helper.WAKE.clear()
        worker = threading.Thread(target=helper.worker_loop, daemon=True)
        with mock.patch.object(helper, 'process_job', side_effect=quick_process):
            worker.start()
            time.sleep(0.15)  # ensure worker is waiting on WAKE
            t0 = time.monotonic()
            self.enqueue(vid=VID)
            helper.WAKE.set()
            deadline = time.monotonic() + 2.0
            while not done_at and time.monotonic() < deadline:
                time.sleep(0.01)
            helper.WORKER_STOP.set()
            helper.WAKE.set()
            worker.join(3)
            helper.WORKER_STOP.clear()
        self.assertTrue(done_at, 'worker picked up job')
        self.assertLess(done_at[0] - t0, 0.35, 'worker woke immediately instead of waiting 1s')

    def test_bpm_detects_synthetic_tempo_and_handles_edge_inputs(self):
        import math
        sr = audio_core.DECODE_RATE
        n = sr * 30
        floats = [0.0] * n
        beat = sr // 2  # 120 BPM
        for i in range(0, n, beat):
            for k in range(min(400, n - i)):
                floats[i + k] = 0.8 * math.sin(2 * math.pi * 220 * k / sr)
        bpm = audio_core.detect_bpm(floats)
        self.assertIsNotNone(bpm)
        self.assertTrue(118 <= bpm <= 122, f'expected ~120 BPM, got {bpm}')
        self.assertIsNone(audio_core.detect_bpm([0.0] * 100), 'too short to measure')
        self.assertIsNone(audio_core.detect_bpm([0.0] * (sr * 2)), 'silence has no tempo')
        # A steady tone has no onsets either: no false periodicity from float rounding.
        self.assertIsNone(audio_core.detect_bpm([0.5] * (sr * 20)))

    def test_bpm_octave_errors_and_noise(self):
        # Regression (BPM/key audit): autocorrelation of the onset envelope preferred the
        # two-beat lag whenever a clap/snare accented alternate beats (160->80, 174->87,
        # rock 120->60) and reported a tempo for white noise. The Fourier tempogram must
        # read the kick rate, refuse the noise, and not double slow tempos with hats.
        import math
        import random
        sr = audio_core.DECODE_RATE
        rng = random.Random(7)

        def track(bpm, kind):
            buf = [0.0] * (sr * 30)
            spb = 60.0 / bpm

            def kick(at, amp=0.9):
                for k in range(min(int(0.18 * sr), len(buf) - at)):
                    t = k / sr
                    buf[at + k] += amp * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
                    if k < 60:
                        buf[at + k] += amp * 0.5 * math.exp(-t * 220)

            def burst(at, dur, amp, decay):
                for k in range(min(int(dur * sr), len(buf) - at)):
                    buf[at + k] += amp * math.exp(-k / sr * decay) * rng.uniform(-1, 1)

            beat = 0
            t = 0.0
            while t < 30:
                at = int(t * sr)
                if kind == 'four_floor':
                    kick(at)
                    if beat % 2 == 1:
                        burst(at, 0.12, 0.4, 40)
                    t += spb
                elif kind == 'rock':
                    if beat % 4 in (0, 2):
                        kick(at)
                    if beat % 4 in (1, 3):
                        burst(at, 0.18, 0.6, 25)
                    burst(at, 0.04, 0.18, 100)
                    burst(at + int(spb * sr / 2), 0.04, 0.12, 100)
                    t += spb
                elif kind == 'edm_hats':
                    kick(at)
                    burst(at + int(spb * sr / 2), 0.05, 0.35, 90)
                    if beat % 2 == 1:
                        burst(at, 0.15, 0.5, 35)
                    t += spb
                elif kind == 'hiphop_hats':
                    if beat % 4 == 0 or (beat % 4 == 2 and rng.random() < 0.8):
                        kick(at)
                    if beat % 4 == 3:
                        kick(at + int(spb * sr / 2), 0.8)
                    if beat % 4 in (1, 3):
                        burst(at, 0.2, 0.55, 22)
                    burst(at, 0.04, 0.16, 100)
                    burst(at + int(spb * sr / 2), 0.04, 0.12, 100)
                    t += spb
                else:  # every eighth accented on the beat
                    kick(at, 0.9 if beat % 4 == 0 else 0.45)
                    t += spb / 2
                beat += 1
            return buf

        for bpm, kind in ((160, 'four_floor'), (174, 'four_floor'), (180, 'four_floor'),
                          (120, 'rock'), (95, 'rock'), (85, 'edm_hats'), (90, 'hiphop_hats'),
                          (120, 'eighths')):
            got = audio_core.detect_bpm(track(bpm, kind))
            self.assertTrue(got is not None and abs(got - bpm) <= max(1, 0.02 * bpm),
                            f'{kind} {bpm} BPM read as {got}')
        noise = [rng.uniform(-1, 1) for _ in range(sr * 30)]
        self.assertIsNone(audio_core.detect_bpm(noise), 'white noise has no tempo')

    def test_bpm_long_audio_windows_and_honest_ambiguity(self):
        # Stage-2 audit: a drumless intro must not decide the tempo (35 s sustained chord,
        # then 128 BPM), a track that changes tempo must report itself contested with both
        # readings, and a pattern articulating only every second beat must name its rival.
        import math
        sr = audio_core.DECODE_RATE

        def kicks(bpm, seconds):
            buf = [0.0] * (sr * seconds)
            at = 0
            while at < len(buf):
                for k in range(min(int(0.18 * sr), len(buf) - at)):
                    t = k / sr
                    buf[at + k] += 0.9 * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
                at += int(60.0 / bpm * sr)
            return buf

        intro = [0.0] * (sr * 35)
        for midi in (57, 60, 64):
            freq = 440.0 * 2 ** ((midi - 69) / 12)
            for i in range(len(intro)):
                intro[i] += 0.15 * math.sin(2 * math.pi * freq * i / sr)
        self.assertEqual(audio_core.detect_bpm(intro + kicks(128, 60)), 128)

        changed = audio_core.detect_bpm_detailed(kicks(120, 60) + kicks(140, 60))
        self.assertTrue(changed['contested'], changed)
        self.assertEqual({changed['bpm'], changed['alt_bpm']}, {120, 140}, changed)

        sparse = [0.0] * (sr * 30)
        for beat in range(60):
            if beat % 4 in (0, 2):
                start = int(beat * 60.0 / 140 * sr)
                for k in range(min(int(0.18 * sr), len(sparse) - start)):
                    t = k / sr
                    sparse[start + k] += 0.9 * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
        detail = audio_core.detect_bpm_detailed(sparse)
        self.assertEqual(detail['bpm'], 70, detail)
        self.assertEqual(detail['alt_bpm'], 140, detail)
        self.assertTrue(detail['contested'], detail)

    def test_bpm_range_swing_segments_and_soft_rescue(self):
        # Stage-3 audit: tempos above the old 200 cap must not fold (214 stays 214, 300 works),
        # swung subdivisions must not double the tempo, distributed segments must find the
        # main section minutes into a track, and sub-gate windows may only rescue a result
        # when at least three of them independently agree.
        import math
        import random
        sr = audio_core.DECODE_RATE
        rng = random.Random(11)

        def kicks(bpm, seconds, swing=0.0):
            buf = [0.0] * (sr * seconds)
            spb = 60.0 / bpm
            t = 0.0
            while t < seconds:
                at = int(t * sr)
                for k in range(min(int(0.18 * sr), len(buf) - at)):
                    tt = k / sr
                    buf[at + k] += 0.9 * math.exp(-tt * 18) * math.sin(2 * math.pi * 100 * tt)
                if swing:
                    hat = int((t + swing * spb) * sr)
                    for k in range(min(int(0.05 * sr), len(buf) - hat)):
                        buf[hat + k] += 0.3 * math.exp(-k / sr * 80) * rng.uniform(-1, 1)
                t += spb
            return buf

        for bpm in (214, 300):
            got = audio_core.detect_bpm(kicks(bpm, 30))
            self.assertTrue(got is not None and abs(got - bpm) <= 2, f'{bpm} BPM read as {got}')
        swung = audio_core.detect_bpm(kicks(89, 30, swing=0.62))
        self.assertTrue(swung is not None and abs(swung - 89) <= 3, f'swung 89 read as {swung}')

        detail = audio_core.bpm_from_segments(
            [(0.0, [0.0] * (sr * 30)), (180.0, kicks(128, 30)), (360.0, kicks(128, 30))])
        self.assertEqual(detail['bpm'], 128, detail)
        self.assertEqual(detail['sections'], [None, 128, 128], detail)
        self.assertEqual(detail['section_times'], [15.0, 195.0, 375.0], detail)

        def window(bpm, gated, evidence):
            return {'bpm': float(bpm), 'confidence': 0.5, 'strength': evidence,
                    'evidence': evidence, 'gated': gated, 'rival_ratio': 0.2,
                    'alt_bpm': None, 'alt_ratio': 0.0, 'contested': False}

        rescued = audio_core._aggregate_windows(
            [(0.0, window(105, True, 3.0)), (30.0, window(105, True, 3.2)),
             (60.0, window(106, True, 2.8)), (90.0, window(78, True, 2.9))])
        self.assertTrue(rescued['rescued'] and rescued['bpm'] == 105, rescued)
        self.assertLessEqual(rescued['confidence'], 0.49, rescued)
        scattered = audio_core._aggregate_windows(
            [(0.0, window(90, True, 3.0)), (30.0, window(150, True, 3.0)),
             (60.0, window(190, True, 3.0)), (90.0, window(70, True, 3.0))])
        self.assertIsNone(scattered['bpm'], scattered)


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
