"""BMD 3.0 Prompt 5: schema v2 migration, tracks library, playlists,
duplicate identification, queue priority, and bandwidth validation."""
import json
import sqlite3
import time
import unittest

from test_app import Base  # support.py puts app/helper on sys.path first

import helper
import library_service
import native_host
import store as store_mod


def make_v1_db(path, jobs=1, library_rows=1):
    c = sqlite3.connect(str(path))
    c.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, video_id TEXT NOT NULL, state TEXT NOT NULL,"
              " created REAL NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL,"
              " rank INTEGER NOT NULL DEFAULT 2, ord REAL NOT NULL DEFAULT 0)")
    c.execute("CREATE TABLE library (video_id TEXT PRIMARY KEY, path TEXT NOT NULL,"
              " size INTEGER NOT NULL, added REAL NOT NULL)")
    for i in range(jobs):
        ident = '%032x' % (i + 1)
        payload = {'id': ident, 'video_id': 'v1test0000%d' % i, 'state': 'done',
                   'created': 100.0 + i, 'updated': 100.0 + i}
        c.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?)',
                  (ident, payload['video_id'], 'done', 100.0 + i, 100.0 + i,
                   json.dumps(payload), 2, -(100.0 + i)))
    for i in range(library_rows):
        c.execute('INSERT INTO library VALUES (?,?,?,?)',
                  ('v1test0000%d' % i, f'C:/music/track{i}.flac', 1000 + i, 50.0))
    c.execute('PRAGMA user_version=1')
    c.commit()
    c.close()


class MigrationV2Tests(Base):
    def test_v1_database_migrates_preserving_jobs_and_library(self):
        db = self.tmp / 'v1.sqlite3'
        make_v1_db(db, jobs=3, library_rows=2)
        store = store_mod.Store(db)
        try:
            self.assertEqual(store.info()['schema'], 5)
            self.assertEqual(store.info()['tracks'], 0)
            self.assertEqual(store.info()['library_entries'], 2)
            self.assertEqual(store.counts().get('done'), 3, 'download history preserved')
            self.assertEqual(store.library_get('v1test00000'), 'C:/music/track0.flac')
            tables = {r[0] for r in store.conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','virtual table')").fetchall()}
            self.assertTrue({'tracks', 'tracks_fts', 'playlists', 'playlist_tracks'} <= tables, tables)
            cols = {r[1] for r in store.conn.execute('PRAGMA table_info(jobs)')}
            self.assertIn('priority', cols)
        finally:
            store.close()
        self.assertTrue((self.tmp / 'v1.sqlite3.pre-3.0.bak').exists(), 'verified pre-migration backup')
        reopened = store_mod.Store(db)   # second open is a no-op repair pass
        self.assertEqual(reopened.info()['schema'], 5)
        reopened.close()

    def test_newer_database_is_refused(self):
        db = self.tmp / 'future.sqlite3'
        make_v1_db(db)
        c = sqlite3.connect(str(db))
        c.execute('PRAGMA user_version=99')
        c.commit()
        c.close()
        with self.assertRaises(RuntimeError):
            store_mod.Store(db)


class LibraryTestBase(Base):
    def add_track(self, name='song.flac', content=b'x' * 2048, **fields):
        path = self.out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        row = {'path': str(path), 'size': len(content), 'title': fields.pop('title', 'A Song'),
               'artist': fields.pop('artist', 'An Artist'), 'album': fields.pop('album', 'An Album'),
               'format': fields.pop('format', 'flac'), 'file_mtime': path.stat().st_mtime}
        row.update(fields)
        row['id'] = self.store.track_put(row)
        return row


class SearchTests(LibraryTestBase):
    def test_fts_search_filters_sort_and_cursor(self):
        a = self.add_track('a.flac', title='Midnight Run', artist='The Examples', bpm=128.0, duration_sec=200.0)
        b = self.add_track('b.wav', title='Midnight Sun', artist='Other Band', bpm=95.0, duration_sec=180.0, format='wav')
        self.add_track('c.mp3', title='Daylight', artist='The Examples', bpm=140.0, duration_sec=210.0, format='mp3')
        hits = library_service.search_tracks(self.store, query='midnight')
        self.assertEqual({h['id'] for h in hits['tracks']}, {a['id'], b['id']})
        hits = library_service.search_tracks(self.store, filters={'artist': 'the examples'})
        self.assertEqual(len(hits['tracks']), 2)
        hits = library_service.search_tracks(self.store, filters={'bpm_min': 100, 'bpm_max': 135})
        self.assertEqual([h['id'] for h in hits['tracks']], [a['id']])
        hits = library_service.search_tracks(self.store, sort='bpm')
        self.assertEqual(hits['tracks'][0]['bpm'], 140.0)
        self.assertTrue(all(h['file_present'] for h in hits['tracks']))
        # Cursor walk over all three, no repeats.
        seen, cursor = [], None
        while True:
            page = library_service.search_tracks(self.store, limit=2, cursor=cursor)
            seen += [t['id'] for t in page['tracks']]
            cursor = page['next_cursor']
            if not cursor:
                break
        self.assertEqual(len(seen), 3)
        self.assertEqual(len(set(seen)), 3)

    def test_cursor_walk_reaches_null_sortkey_tracks(self):
        # Regression (post-3.0 review F1): keyset paging must not drop rows whose
        # sort key is NULL — DESC sorts NULLs last, ASC first; both transitions
        # (values -> NULLs and NULLs -> values) must be walkable to exhaustion.
        hot = self.add_track('hot.flac', title='Hot', bpm=120.0, duration_sec=200.0)
        warm = self.add_track('warm.flac', title='Warm', bpm=119.0, duration_sec=190.0)
        cold1 = self.add_track('cold1.flac', title='Cold One', bpm=None, duration_sec=None)
        cold2 = self.add_track('cold2.flac', title='Cold Two', bpm=None, duration_sec=None)
        untitled = self.add_track('untitled.flac', title=None, bpm=100.0, duration_sec=180.0)
        expected = {hot['id'], warm['id'], cold1['id'], cold2['id'], untitled['id']}
        for sort in ('bpm', 'duration', 'title'):
            seen, cursor = [], None
            for _ in range(10):
                page = library_service.search_tracks(self.store, sort=sort, limit=2, cursor=cursor)
                seen += [t['id'] for t in page['tracks']]
                cursor = page['next_cursor']
                if not cursor:
                    break
            self.assertEqual(set(seen), expected, f'sort={sort}: NULL-key tracks unreachable')
            self.assertEqual(len(seen), len(expected), f'sort={sort}: repeats or extra pages')
        # DESC order sanity: highest bpm first, NULL-bpm tracks last.
        hits = library_service.search_tracks(self.store, sort='bpm', limit=50)
        self.assertEqual(hits['tracks'][0]['id'], hot['id'])
        self.assertEqual({t['id'] for t in hits['tracks'][-2:]}, {cold1['id'], cold2['id']})

    def test_cursor_walk_title_sort_non_ascii(self):
        # W1 regression: SQLite LOWER() folds ASCII only, Python lower() folds
        # Unicode — the cursor must carry the SQL-computed key or rows after a
        # non-ASCII title page boundary (Éclair -> Épée) become unreachable.
        ids = {self.add_track('a1.flac', title='apple')['id'],
               self.add_track('a2.flac', title='Éclair')['id'],
               self.add_track('a3.flac', title='Épée')['id']}
        seen, cursor = [], None
        for _ in range(6):
            page = library_service.search_tracks(self.store, sort='title', limit=2, cursor=cursor)
            seen += [t['id'] for t in page['tracks']]
            cursor = page['next_cursor']
            if not cursor:
                break
        self.assertEqual(set(seen), ids)
        self.assertEqual(len(seen), 3)

    def test_hostile_query_is_literal_not_sql(self):
        self.add_track()
        hits = library_service.search_tracks(self.store, query='"; DROP TABLE tracks; --')
        self.assertEqual(hits['tracks'], [])
        self.assertEqual(self.store.info()['tracks'], 1, 'table untouched')

    def test_fts_trigger_keeps_index_current_on_update(self):
        row = self.add_track(title='Original Name')
        self.store.track_put({**row, 'title': 'Renamed Completely'})
        self.assertEqual(library_service.search_tracks(self.store, query='renamed')['tracks'][0]['id'], row['id'])
        self.assertEqual(library_service.search_tracks(self.store, query='original')['tracks'], [])

    def test_facets_and_stats(self):
        self.add_track('a.flac', content=b'a' * 100)
        self.add_track('b.wav', content=b'b' * 300, format='wav', title='Second', camelot='8A')
        facets = library_service.facets(self.store)
        self.assertEqual(facets['formats'], {'flac': 1, 'wav': 1})
        self.assertEqual(facets['camelots'], {'8A': 1})
        self.assertEqual(facets['artists'][0]['count'], 2)
        stats = library_service.library_stats(self.store)
        self.assertEqual((stats['tracks'], stats['bytes'], stats['missing_files']), (2, 400, 0))

    def test_large_library_search_is_fast_enough(self):
        rows = [{'path': str(self.tmp / f't{i}.flac'), 'size': 100, 'title': f'Track {i}',
                 'artist': f'Artist {i % 50}', 'album': 'Big', 'format': 'flac',
                 'bpm': 90.0 + (i % 60)} for i in range(2000)]
        self.store.tracks_put_many(rows)
        started = time.monotonic()
        hits = library_service.search_tracks(self.store, query='track 1999')
        elapsed = time.monotonic() - started
        self.assertEqual(len(hits['tracks']), 1)
        self.assertLess(elapsed, 2.0, f'2000-track FTS search took {elapsed:.2f}s')


class DuplicateAndConsistencyTests(LibraryTestBase):
    def test_exact_duplicates_are_content_proven(self):
        content = b'same-bytes' * 500
        a = self.add_track('a.flac', content=content)
        b = self.add_track('b.flac', content=content, title='Copy')
        self.add_track('c.flac', content=b'different' * 500, title='Other')
        groups = library_service.find_duplicates(self.store)['groups']
        exact = [g for g in groups if g['class'] == 'exact_file_duplicate']
        self.assertEqual(len(exact), 1)
        self.assertEqual(set(exact[0]['track_ids']), {a['id'], b['id']})
        for row in (a, b):
            self.assertTrue((self.out / row['path'].split('\\')[-1].split('/')[-1]).exists(),
                            'duplicate reporting never deletes files')

    def test_similar_recording_is_labelled_heuristic_not_exact(self):
        a = self.add_track('a.flac', content=b'a' * 900, title='Same Song', artist='Same Band',
                           duration_sec=200.0)
        b = self.add_track('b.mp3', content=b'b' * 700, title='Same Song!', artist='same band',
                           duration_sec=201.0, format='mp3')
        groups = library_service.find_duplicates(self.store)['groups']
        possible = [g for g in groups if g['class'] == 'possible_same_recording']
        self.assertEqual(len(possible), 1)
        self.assertEqual(set(possible[0]['track_ids']), {a['id'], b['id']})

    def test_consistency_report(self):
        self.add_track('ok.flac')
        gone = self.add_track('gone.flac')
        (self.out / 'gone.flac').unlink()
        drift = self.add_track('drift.flac')
        with open(drift['path'], 'ab') as fh:
            fh.write(b'more')
        untagged_id = self.store.track_put({'path': str(self.out / 'ok.flac'), 'size': 2048,
                                            'title': None, 'artist': None, 'album': None})
        report = library_service.consistency_report(self.store)
        self.assertIn(gone['id'], report['missing_files'])
        self.assertIn(drift['id'], report['size_drift'])
        self.assertIn(untagged_id, report['untagged'])


class PlaylistTests(LibraryTestBase):
    def test_manual_playlist_lifecycle_and_order(self):
        a = self.add_track('a.flac', title='A')
        b = self.add_track('b.flac', title='B')
        playlist = self.store.playlist_create('Favourites')
        pid = playlist['id']
        self.store.playlist_add(pid, a['id'])
        self.store.playlist_add(pid, b['id'])
        row = self.store.get_playlist(pid)
        self.assertEqual([t['id'] for t in row['tracks']], [a['id'], b['id']])
        reordered = self.store.playlist_set_order(pid, [b['id'], a['id']])
        self.assertEqual([t['id'] for t in reordered['tracks']], [b['id'], a['id']])
        with self.assertRaises(KeyError):
            self.store.playlist_add(pid, 'f' * 32)
        with self.assertRaises(KeyError):
            self.store.playlist_set_order(pid, ['f' * 32])
        self.assertEqual([t['id'] for t in self.store.get_playlist(pid)['tracks']], [b['id'], a['id']],
                         'a rejected set_order leaves the playlist unchanged')
        self.store.playlist_remove_track(pid, a['id'])
        self.assertEqual([t['id'] for t in self.store.get_playlist(pid)['tracks']], [b['id']])
        self.assertTrue(self.store.playlist_delete(pid))
        self.assertIsNone(self.store.get_playlist(pid))

    def test_smart_collection_computes_from_saved_search(self):
        self.add_track('a.flac', title='Jazz One', artist='Blue Trio')
        self.add_track('b.flac', title='Rock One', artist='Red Band')
        via_host = native_host.dispatch('playlists.create',
                                        {'name': 'Blue', 'kind': 'smart', 'query': {'filters': {'artist': 'Blue Trio'}}})
        row = native_host.dispatch('playlists.get', {'id': via_host['id']})
        self.assertEqual(len(row['tracks']), 1)
        self.assertEqual(row['tracks'][0]['title'], 'Jazz One')
        with self.assertRaises(ValueError):
            self.store.playlist_add(via_host['id'], row['tracks'][0]['id'])


class PriorityAndBandwidthTests(Base):
    def _enqueue(self, vid, **kw):
        opts = dict(metadata=True, normalize=False, find_existing=helper.find_existing)
        opts.update(kw)
        return self.store.enqueue([{'id': vid, 'title': 'T'}], opts.pop('metadata'),
                                  opts.pop('normalize'), **opts)['added'][0]

    def test_high_priority_runs_first(self):
        low = self._enqueue('lowpri00001', priority=0)
        normal = self._enqueue('normpri0001', priority=1)
        high = self._enqueue('highpri0001', priority=2)
        self.assertEqual(self.store.next_queued()['id'], high)
        self.store.cancel(high)
        self.assertEqual(self.store.next_queued()['id'], normal)
        self.store.set_priority(low, 2)
        self.assertEqual(self.store.next_queued()['id'], low)

    def test_set_priority_validation_and_finished_rejection(self):
        ident = self._enqueue('pripri00001')
        for bad in (-1, 3, True, 'high'):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.store.set_priority(ident, bad)
        self.store.cancel(ident)
        with self.assertRaises(ValueError):
            self.store.set_priority(ident, 2)

    def test_priority_persists_across_reopen(self):
        ident = self._enqueue('persist0001', priority=2)
        self.store.close()
        self.store = helper.open_store(self.tmp / 'queue.sqlite3')
        job = self.store.get(ident)
        self.assertEqual(job['priority'], 2)
        self.assertEqual(self.store.next_queued()['id'], ident)

    def test_rate_limit_validation_at_host_boundary(self):
        cases = {'': '', None: '', '0': '', '500K': '500K', '1.5m': '1.5M', '2048': '2048'}
        for given, expected in cases.items():
            self.assertEqual(native_host._validate_rate_limit(given), expected, repr(given))
        for bad in ('fast', '1; rm -rf', 'K', '--limit-rate'):
            with self.assertRaises(ValueError, msg=repr(bad)):
                native_host._validate_rate_limit(bad)
        self.assertEqual(helper._rate_args('500K'), ['--limit-rate', '500K'])
        self.assertEqual(helper._rate_args(''), [])

    def test_enqueue_dispatch_carries_priority_and_rate_limit(self):
        outcome = native_host.dispatch('enqueue', {
            'format': 'wav', 'metadata': True, 'normalize': False, 'priority': 2,
            'rate_limit': '500k', 'items': [{'id': 'bandwid0001', 'title': 'T'}]})
        job = self.store.get(outcome['added'][0])
        self.assertEqual((job['priority'], job['rate_limit']), (2, '500K'))
        with self.assertRaises(ValueError):
            native_host.dispatch('enqueue', {
                'format': 'wav', 'metadata': True, 'normalize': False, 'priority': 9,
                'items': [{'id': 'bandwid0002', 'title': 'T'}]})


class TrackCommitTests(LibraryTestBase):
    def test_commit_done_writes_track_row_in_same_transaction(self):
        ident = self.enqueue()
        self.store.next_queued()
        path = self.out / 'committed.flac'
        path.write_bytes(b'z' * 100)
        self.store.commit_done(ident, {'state': 'done'}, library=(path.name, path, 100),
                               track={'video_id': 'committed01', 'path': str(path), 'size': 100,
                                      'title': 'Committed', 'format': 'flac'})
        row = self.store.track_by_path(str(path))
        self.assertIsNotNone(row)
        self.assertEqual(row['title'], 'Committed')
        via_service = library_service.get_track(self.store, row['id'])
        self.assertTrue(via_service['file_present'])

    def test_track_delete_keeps_the_file(self):
        row = self.add_track('keep.flac')
        self.assertTrue(self.store.track_delete(row['id']))
        self.assertTrue((self.out / 'keep.flac').exists(), 'library removal never deletes audio files')
        self.assertFalse(self.store.track_delete(row['id']))


if __name__ == '__main__':
    unittest.main()
