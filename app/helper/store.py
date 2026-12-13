"""SQLite job store: WAL + synchronous=FULL, indexed, keyset-paginated.

Schema history
  user_version 0  v2.0.x database (jobs table only)  -> migrated in place after a backup
  user_version 1  v2.3.0: rank/ord paging columns, composite indexes, library index
  user_version 2  BMD 3.0: jobs.priority, tracks index (+FTS5), playlists — additive only;
                  the v1 `library` table is retained as the download-dedup authority
  user_version 3  BMD 3.0 Prompt 7: tracks intelligence columns + analysis_reports (versioned)
  user_version 4  BMD 3.0 Prompt 8: metadata_history (retag undo/batch) — additive only
  user_version 5  BMD 3.0 Prompt 9: assistant conversations + tracks.user_tags — additive only
"""
import base64
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

LOG = logging.getLogger('bmd.store')

SCHEMA_VERSION = 5
STATES = {'queued', 'running', 'done', 'error', 'canceled'}
FINAL_STATES = {'done', 'error', 'canceled'}
JOB_ID = re.compile(r'^[0-9a-f]{32}$')
MAX_HISTORY = 5000
# Single source for the optional enqueue defaults (enqueue() signature below and
# native_host's dispatch both read this table; metadata/normalize stay required).
# musicbrainz defaults off (opt-in): jobs queued without an explicit value never
# contact MusicBrainz; an explicit stored/sent value is preserved as-is.
JOB_OPTION_DEFAULTS = {'musicbrainz': False, 'artwork': True, 'organize': True, 'trim_start': False}


def _rank(state):
    return 0 if state == 'running' else 1 if state == 'queued' else 2


def _order(state, created):
    # One ascending sort: running/queued oldest-first, finished newest-first.
    return created if _rank(state) < 2 else -created


def _unreadable_placeholder(ident, video_id='', created=0.0, updated=0.0):
    return {'id': ident, 'video_id': video_id, 'state': 'error', 'stage': 'error',
            'percent': None, 'created': created, 'updated': updated, 'url': '', 'title': '',
            'metadata': True, 'normalize': False, 'musicbrainz': False, 'artwork': True,
            'organize': True, 'trim_start': False, 'format': 'wav', 'attempts': 0,
            'message': 'Stored job data was unreadable',
            'last_error': 'Stored job data was unreadable'}


def _try_loads(packed):
    """Payload parse that never crashes the store (review L6): deeply nested or
    malformed JSON yields None; callers substitute _unreadable_placeholder."""
    try:
        job = json.loads(packed)
    except (ValueError, RecursionError):
        return None
    return job if isinstance(job, dict) else None


def _is_corruption(exc):
    """True for 'the file is not a readable database', False for transient errors
    (locked/busy) that must never trigger quarantine."""
    message = str(exc).lower()
    if 'locked' in message or 'busy' in message:
        return False
    return any(token in message for token in ('not a database', 'malformed', 'encrypted'))


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.backup_path = None
        self.quarantined_path = None
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        try:
            self._apply_pragmas()
            self._check_readable()
        except (sqlite3.DatabaseError, UnicodeDecodeError) as exc:
            # A corrupt page can also surface as UnicodeDecodeError from sqlite's
            # own error path (pragma/query on bit-rotted text) — that is corruption
            # by definition here, never a transient lock error.
            if isinstance(exc, UnicodeDecodeError) or _is_corruption(exc):
                self._quarantine(exc)
                self.conn = self._connect()
            else:
                self.conn.close()
                raise
        try:
            self._migrate()
            self.recovered = self.recover_interrupted()
        except BaseException:
            self.conn.close()   # never leak a half-open connection (Phase 3)
            raise

    def _apply_pragmas(self):
        self.conn.execute('PRAGMA busy_timeout=10000')
        self.conn.execute('PRAGMA journal_mode=WAL')
        self.conn.execute('PRAGMA synchronous=FULL')

    def _connect(self):
        conn = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        conn.execute('PRAGMA busy_timeout=10000')
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=FULL')
        return conn

    def _check_readable(self):
        """Fail fast on a corrupt file (quick_check), so quarantine can rebuild fresh
        instead of the host dying on first use. Healthy databases answer one 'ok' row;
        page-level corruption reports extra rows whose first is a banner, so ALL rows
        are checked (review M1) and any deviation is classified as corruption here."""
        rows = [r[0] for r in self.conn.execute('PRAGMA quick_check').fetchall()]
        if not rows or any(row != 'ok' for row in rows):
            bad = next((row for row in rows if row != 'ok'), 'no result')
            raise sqlite3.DatabaseError(f'malformed database (integrity check): {bad}')

    def _quarantine(self, cause):
        """Preserve an unreadable database (and its WAL sidecars) under a
        .corrupt-<timestamp> name and start fresh. Bytes are never deleted:
        the quarantined file remains for manual recovery, and the library
        index rebuilds from the music folder on the next reconcile pass.
        Sidecars move first and the main file last, so a failed rename rolls
        the partial move back instead of splitting the triple (review L3)."""
        self.conn.close()
        stamp = time.strftime('%Y%m%d-%H%M%S')
        base = self.path.with_name(f'{self.path.name}.corrupt-{stamp}')
        candidate, counter = base, 0
        while candidate.exists():
            counter += 1
            candidate = self.path.with_name(f'{base.name}-{counter}')
        moved = []
        try:
            for suffix in ('-wal', '-shm', ''):
                source = Path(str(self.path) + suffix)
                if source.exists():
                    target = Path(str(candidate) + suffix)
                    source.replace(target)
                    moved.append((target, source))
        except OSError as exc:
            for target, source in reversed(moved):
                try:
                    target.replace(source)
                except OSError:
                    pass
            LOG.error('Queue database was unreadable (%s) but could not be quarantined cleanly (%s); '
                      'leaving it in place', cause, exc)
            raise
        self.quarantined_path = candidate
        LOG.error('Queue database was unreadable (%s); quarantined to %s and rebuilt fresh', cause, candidate)

    # -- schema ---------------------------------------------------------
    def _migrate(self):
        c = self.conn
        version = c.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            raise RuntimeError('Queue database was created by a newer Brave Music Downloader')
        if version == SCHEMA_VERSION:
            # Covers databases that an older release already migrated while carrying an
            # incompatible leftover `library` table (found in the wild: a pre-2.3
            # songfinder-era index that made every download fail at commit). Runs in
            # a transaction like the migration below (Stage 5 LOW-5): a crash between
            # DROP and CREATE must not leave the database without a library table.
            c.execute('BEGIN IMMEDIATE')
            try:
                self._ensure_library_schema(c)
                self._ensure_v2_schema(c)
                self._ensure_v3_schema(c)
                self._ensure_v4_schema(c)
                self._ensure_v5_schema(c)
                c.execute('COMMIT')
            except BaseException:
                c.execute('ROLLBACK')
                raise
            return
        has_jobs = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone()
        if has_jobs:
            # Per-step backup name: a v0->v2 migration makes BOTH backups (.pre-2.3
            # for the v1 step's semantics is kept for the original step; v1->v2 uses
            # .pre-3.0.bak). One verified backup suffices for the whole txn below.
            suffix = {0: '.pre-2.3.bak', 1: '.pre-3.0.bak', 2: '.pre-3.0-v2.bak', 3: '.pre-3.0-v3.bak'}.get(version, '.pre-3.0-v4.bak')
            backup = self.path.with_name(self.path.name + suffix)

            def _backup_ok(path):
                try:
                    probe = sqlite3.connect(str(path))
                    try:
                        return probe.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
                    finally:
                        probe.close()
                except sqlite3.Error:
                    return False

            # Atomic backup (Stage E): write to a temp file, verify it, then rename
            # over the .bak. A crash mid-backup can no longer leave a partial .bak
            # that later starts mistake for a good one; a corrupt existing .bak is
            # redone instead of trusted.
            if not backup.exists() or not _backup_ok(backup):
                tmp_backup = backup.with_name(backup.name + '.tmp')
                try:
                    target = sqlite3.connect(str(tmp_backup))
                    try:
                        c.backup(target)
                    finally:
                        target.close()
                    verified = _backup_ok(tmp_backup)
                    if verified:
                        tmp_backup.replace(backup)
                        self.backup_path = backup
                except (sqlite3.Error, OSError) as exc:
                    tmp_backup.unlink(missing_ok=True)
                    raise RuntimeError(
                        'Queue database backup could not be verified; refusing to migrate '
                        f'the only copy ({exc}). Free space or fix the backup path, then retry.') from exc
                if not verified:
                    tmp_backup.unlink(missing_ok=True)
                    raise RuntimeError(
                        'Queue database backup could not be verified; refusing to migrate '
                        'the only copy. Free space or fix the backup path, then retry.')
        c.execute('BEGIN IMMEDIATE')
        try:
            c.execute('''CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, video_id TEXT NOT NULL, state TEXT NOT NULL,
                created REAL NOT NULL, updated REAL NOT NULL, payload TEXT NOT NULL)''')
            columns = {row[1] for row in c.execute('PRAGMA table_info(jobs)')}
            if 'rank' not in columns:
                c.execute('ALTER TABLE jobs ADD COLUMN rank INTEGER NOT NULL DEFAULT 2')
            if 'ord' not in columns:
                c.execute('ALTER TABLE jobs ADD COLUMN ord REAL NOT NULL DEFAULT 0')
            c.execute("""UPDATE jobs SET
                rank = CASE state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 ELSE 2 END,
                ord  = CASE WHEN state IN ('running','queued') THEN created ELSE -created END""")
            c.execute('CREATE INDEX IF NOT EXISTS jobs_page ON jobs(rank, ord, id)')
            c.execute('CREATE INDEX IF NOT EXISTS jobs_state_ord ON jobs(state, ord, id)')
            c.execute('CREATE INDEX IF NOT EXISTS jobs_video ON jobs(video_id)')
            self._ensure_library_schema(c)
            self._ensure_v2_schema(c)
            self._ensure_v3_schema(c)
            self._ensure_v4_schema(c)
            self._ensure_v5_schema(c)
            c.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
            c.execute('COMMIT')
        except BaseException:
            c.execute('ROLLBACK')
            raise

    def _ensure_library_schema(self, c):
        """The library index must have exactly the 2.3+ shape. A pre-2.3 database can carry
        its own `library` table with a different shape; CREATE IF NOT EXISTS would keep it and
        every later library write would fail, so an incompatible leftover is dropped. The
        index rebuilds itself from the actual music folder on the next reconcile pass, so no
        user data is lost - only the cached path hints."""
        lib_cols = {row[1] for row in c.execute('PRAGMA table_info(library)').fetchall()}
        if lib_cols and lib_cols != {'video_id', 'path', 'size', 'added'}:
            c.execute('DROP TABLE library')
        c.execute('''CREATE TABLE IF NOT EXISTS library (
            video_id TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER NOT NULL, added REAL NOT NULL)''')

    # Track index columns (everything except the surrogate id). `path` is the
    # upsert key: one row per file on disk, whatever its source. video_id is
    # deliberately NOT unique here — the same recording in two formats is two
    # files (the v1 `library` table remains the per-video dedup authority).
    TRACK_COLUMNS = ('video_id', 'path', 'size', 'added', 'updated', 'title', 'artist', 'album',
                     'album_artist', 'genre', 'year', 'track_no', 'disc_no', 'composer', 'publisher',
                     'isrc', 'bpm', 'bpm_alt', 'bpm_ambiguity', 'bpm_confidence', 'key_sig', 'camelot',
                     'source_url', 'artwork_source', 'format', 'duration_sec', 'sample_rate',
                     'channels', 'codec', 'bit_rate_kbps', 'loudness_lufs', 'true_peak_dbtp',
                     'clipping', 'file_mtime', 'user_tags')

    def _ensure_v2_schema(self, c):
        """BMD 3.0 additive schema: queue priority, the tracks library index with
        FTS5, and playlists/collections. Idempotent and transaction-safe: every
        statement is CREATE IF NOT EXISTS / guarded ALTER, so it runs identically
        for fresh databases, v1 upgrades, and already-v2 repairs. FTS5fts may be
        unavailable in exotic sqlite builds — search then falls back to LIKE and
        `self._fts` records which mode is live (never a migration failure)."""
        columns = {row[1] for row in c.execute('PRAGMA table_info(jobs)')}
        if 'priority' not in columns:
            c.execute('ALTER TABLE jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 1')
        c.execute('CREATE INDEX IF NOT EXISTS jobs_priority ON jobs(priority DESC, ord, id) '
                  "WHERE state='queued'")
        c.execute('''CREATE TABLE IF NOT EXISTS tracks (
            id TEXT PRIMARY KEY, video_id TEXT, path TEXT NOT NULL UNIQUE,
            size INTEGER NOT NULL, added REAL NOT NULL, updated REAL NOT NULL,
            title TEXT, artist TEXT, album TEXT, album_artist TEXT, genre TEXT,
            year INTEGER, track_no INTEGER, disc_no INTEGER, composer TEXT,
            publisher TEXT, isrc TEXT, bpm REAL, bpm_alt REAL, bpm_ambiguity TEXT,
            bpm_confidence REAL, key_sig TEXT, camelot TEXT, source_url TEXT,
            artwork_source TEXT, format TEXT, duration_sec REAL, sample_rate INTEGER,
            channels INTEGER, codec TEXT, bit_rate_kbps INTEGER, loudness_lufs REAL,
            true_peak_dbtp REAL, clipping TEXT, file_mtime REAL)''')
        c.execute('CREATE INDEX IF NOT EXISTS tracks_video ON tracks(video_id)')
        c.execute('CREATE INDEX IF NOT EXISTS tracks_artist ON tracks(artist, album, track_no)')
        c.execute('CREATE INDEX IF NOT EXISTS tracks_added ON tracks(added DESC, id)')
        c.execute('CREATE INDEX IF NOT EXISTS tracks_camelot ON tracks(camelot)')
        c.execute('CREATE INDEX IF NOT EXISTS tracks_bpm ON tracks(bpm)')
        c.execute('''CREATE TABLE IF NOT EXISTS playlists (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'manual',
            query_json TEXT, created REAL NOT NULL, updated REAL NOT NULL)''')
        c.execute('''CREATE TABLE IF NOT EXISTS playlist_tracks (
            playlist_id TEXT NOT NULL, track_id TEXT NOT NULL, position INTEGER NOT NULL,
            added_at REAL NOT NULL, PRIMARY KEY (playlist_id, track_id))''')
        c.execute('CREATE INDEX IF NOT EXISTS playlist_tracks_pos ON playlist_tracks(playlist_id, position)')
        self._fts = False
        try:
            fts_existed = c.execute("SELECT 1 FROM sqlite_master WHERE name='tracks_fts'").fetchone() is not None
            c.execute("CREATE VIRTUAL TABLE IF NOT EXISTS tracks_fts USING fts5("
                      "title, artist, album, album_artist, content='tracks', content_rowid='rowid')")
            for stmt in (
                "CREATE TRIGGER IF NOT EXISTS tracks_ai AFTER INSERT ON tracks BEGIN "
                "INSERT INTO tracks_fts(rowid, title, artist, album, album_artist) "
                "VALUES (new.rowid, new.title, new.artist, new.album, new.album_artist); END",
                "CREATE TRIGGER IF NOT EXISTS tracks_ad AFTER DELETE ON tracks BEGIN "
                "INSERT INTO tracks_fts(tracks_fts, rowid, title, artist, album, album_artist) "
                "VALUES ('delete', old.rowid, old.title, old.artist, old.album, old.album_artist); END",
                "CREATE TRIGGER IF NOT EXISTS tracks_au AFTER UPDATE ON tracks BEGIN "
                "INSERT INTO tracks_fts(tracks_fts, rowid, title, artist, album, album_artist) "
                "VALUES ('delete', old.rowid, old.title, old.artist, old.album, old.album_artist); "
                "INSERT INTO tracks_fts(rowid, title, artist, album, album_artist) "
                "VALUES (new.rowid, new.title, new.artist, new.album, new.album_artist); END",
            ):
                c.execute(stmt)
            if not fts_existed:
                c.execute("INSERT INTO tracks_fts(tracks_fts) VALUES ('rebuild')")
            self._fts = True
        except sqlite3.Error as exc:
            LOG.warning('FTS5 unavailable (%s); library search will use LIKE fallback', exc)

    # Intelligence columns mirrored onto tracks (the full versioned report lives
    # in analysis_reports; these are the latest values for list/UI queries).
    INTELLIGENCE_COLUMNS = ('spectral_centroid_hz', 'spectral_rolloff_hz', 'hf_energy_ratio',
                            'silence_ratio', 'leading_silence_sec', 'trailing_silence_sec',
                            'dynamic_range_db', 'fingerprint', 'analysed_at', 'analysis_version')

    def _ensure_v3_schema(self, c):
        """Prompt 7 additive schema: intelligence columns on tracks + versioned
        analysis_reports. Idempotent guarded ALTERs; safe on v2 and fresh DBs."""
        columns = {row[1] for row in c.execute('PRAGMA table_info(tracks)')}
        for col, kind in (('spectral_centroid_hz', 'REAL'), ('spectral_rolloff_hz', 'REAL'),
                          ('hf_energy_ratio', 'REAL'), ('silence_ratio', 'REAL'),
                          ('leading_silence_sec', 'REAL'), ('trailing_silence_sec', 'REAL'),
                          ('dynamic_range_db', 'REAL'), ('fingerprint', 'TEXT'),
                          ('analysed_at', 'REAL'), ('analysis_version', 'TEXT')):
            if col not in columns:
                c.execute(f'ALTER TABLE tracks ADD COLUMN {col} {kind}')
        report_cols = {row[1] for row in c.execute('PRAGMA table_info(analysis_reports)')}
        if report_cols and report_cols != {'id', 'track_id', 'algo_version', 'created',
                                           'source_size', 'source_mtime', 'report_json'}:
            c.execute('DROP TABLE analysis_reports')   # disposable history; tracks mirrors retain headlines
        c.execute('''CREATE TABLE IF NOT EXISTS analysis_reports (
            id TEXT PRIMARY KEY, track_id TEXT NOT NULL, algo_version TEXT NOT NULL,
            created REAL NOT NULL, source_size INTEGER, source_mtime REAL,
            report_json TEXT NOT NULL)''')
        c.execute('CREATE INDEX IF NOT EXISTS analysis_reports_track '
                  'ON analysis_reports(track_id, created DESC)')

    def save_analysis_report(self, track_id, algo_version, report, mirror=None):
        """Append a versioned report and mirror its headline fields onto the
        track row, in one transaction. Returns the report row id. Mirror keys
        are whitelisted (never interpolated unchecked); a track deleted
        mid-analysis makes the save fail closed with KeyError."""
        allowed = set(self.TRACK_COLUMNS) | set(self.INTELLIGENCE_COLUMNS)
        mirror = mirror or {}
        unknown = set(mirror) - allowed
        if unknown:
            raise ValueError(f'Unknown mirror columns: {sorted(unknown)}')
        now = time.time()
        ident = uuid.uuid4().hex
        with self.lock:
            self.conn.execute('BEGIN IMMEDIATE')
            try:
                if self.conn.execute('SELECT 1 FROM tracks WHERE id=?', (track_id,)).fetchone() is None:
                    raise KeyError('Unknown track')
                self.conn.execute(
                    'INSERT INTO analysis_reports (id, track_id, algo_version, created, '
                    'source_size, source_mtime, report_json) VALUES (?,?,?,?,?,?,?)',
                    (ident, track_id, algo_version, now,
                     report.get('source_size'), report.get('source_mtime'),
                     json.dumps(report, ensure_ascii=False)))
                if mirror:
                    assignments = ', '.join(f'{col}=?' for col in mirror)
                    self.conn.execute(f'UPDATE tracks SET {assignments}, updated=? WHERE id=?',
                                      tuple(mirror.values()) + (now, track_id))
                # Keep the newest 5 reports per track (history is evidence, not an archive).
                self.conn.execute(
                    'DELETE FROM analysis_reports WHERE track_id=? AND id NOT IN '
                    '(SELECT id FROM analysis_reports WHERE track_id=? ORDER BY created DESC, rowid DESC LIMIT 5)',
                    (track_id, track_id))
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            return ident

    def latest_analysis_report(self, track_id):
        with self.lock:
            row = self.conn.execute(
                'SELECT report_json FROM analysis_reports WHERE track_id=? ORDER BY created DESC, rowid DESC LIMIT 1',
                (track_id,)).fetchone()
            return json.loads(row[0]) if row else None

    def _ensure_v4_schema(self, c):
        """Prompt 8: metadata_history for retag undo (incl. batch undo via batch_id)."""
        cols = {row[1] for row in c.execute('PRAGMA table_info(metadata_history)')}
        expected = {'id', 'track_id', 'job_id', 'batch_id', 'created', 'before_json', 'after_json'}
        if cols and cols != expected:
            c.execute('DROP TABLE metadata_history')   # disposable undo history, mirrors retain current tags
        c.execute("""CREATE TABLE IF NOT EXISTS metadata_history (
            id TEXT PRIMARY KEY, track_id TEXT NOT NULL, job_id TEXT, batch_id TEXT,
            created REAL NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL)""")
        c.execute('CREATE INDEX IF NOT EXISTS metadata_history_track ON metadata_history(track_id, created DESC)')
        c.execute('CREATE INDEX IF NOT EXISTS metadata_history_batch ON metadata_history(batch_id)')

    def enqueue_side_job(self, kind, track, extra=None):
        """Create a queued retag/process/rename job for a tracks row (Prompt 8).
        The jobs table is the processing history; video_id carries the track's
        source id (or 'local') to satisfy the v1 NOT NULL column."""
        ident, now = uuid.uuid4().hex, time.time()
        video_id = track.get('video_id') or 'local'
        job = dict(id=ident, video_id=video_id, url=track.get('source_url') or '',
                   title=track.get('title') or 'Untitled', state='queued', stage='queued',
                   percent=0, message='Waiting in queue…', attempts=0, created=now, updated=now,
                   metadata=True, normalize=False, musicbrainz=False, artwork=True, organize=True,
                   trim_start=False, format=track.get('format') or 'wav', priority=1, rate_limit='',
                   metadata_match='pending', artwork_source='', album=track.get('album') or '',
                   artist=track.get('artist') or '', filename=Path(track['path']).name,
                   folder=str(Path(track['path']).parent), size_bytes=track.get('size') or 0,
                   kind=kind, track_id=track['id'])
        if extra:
            job.update(extra)
        with self.lock:
            self.conn.execute(
                'INSERT INTO jobs (id, video_id, state, created, updated, payload, rank, ord, priority) '
                'VALUES (?,?,?,?,?,?,?,?,?)',
                (ident, video_id, 'queued', now, now, json.dumps(job, ensure_ascii=False), 1, now, 1))
            self.conn.commit()
        return job

    def complete_side_job(self, ident, values, track_patch=None, history=None):
        """Finish a retag/process/rename job atomically: job state, optional
        tracks upsert, optional metadata_history row — all or none."""
        with self.lock:
            job = self.get(ident)
            if not job or job['state'] in ('done', 'canceled'):
                return job
            job.update(values)
            try:
                self.conn.execute('BEGIN IMMEDIATE')
                if track_patch is not None:
                    self._track_put_locked(track_patch)
                if history is not None:
                    self.conn.execute(
                        'INSERT INTO metadata_history (id, track_id, job_id, batch_id, created, '
                        'before_json, after_json) VALUES (?,?,?,?,?,?,?)',
                        (uuid.uuid4().hex, history['track_id'], ident, history.get('batch_id'),
                         time.time(), json.dumps(history.get('before') or {}, ensure_ascii=False),
                         json.dumps(history.get('after') or {}, ensure_ascii=False)))
                self._write_locked(job)
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            return job

    def latest_metadata_history(self, track_id):
        with self.lock:
            cur = self.conn.execute(
                'SELECT * FROM metadata_history WHERE track_id=? ORDER BY created DESC, rowid DESC LIMIT 1',
                (track_id,))
            row = self._row_dict(cur, cur.fetchone())
            if row:
                row['before'] = json.loads(row.pop('before_json'))
                row['after'] = json.loads(row.pop('after_json'))
            return row

    def metadata_history_for_batch(self, batch_id):
        with self.lock:
            cur = self.conn.execute(
                'SELECT * FROM metadata_history WHERE batch_id=? ORDER BY created, rowid', (batch_id,))
            rows = []
            cols = [c[0] for c in cur.description]
            for raw in cur.fetchall():
                row = dict(zip(cols, raw))
                row['before'] = json.loads(row.pop('before_json'))
                row['after'] = json.loads(row.pop('after_json'))
                rows.append(row)
            return rows

    def rename_track_path(self, track_id, new_path, size, mtime):
        """Atomically repoint a track (and its v1 dedup row) at a renamed file."""
        with self.lock:
            row = self.track_get(track_id)
            if row is None:
                raise KeyError('Unknown track')
            self.conn.execute('BEGIN IMMEDIATE')
            try:
                self.conn.execute('UPDATE tracks SET path=?, size=?, file_mtime=?, updated=? WHERE id=?',
                                  (str(new_path), int(size), mtime, time.time(), track_id))
                if row.get('video_id'):
                    self.conn.execute('UPDATE library SET path=?, size=? WHERE video_id=? AND path=?',
                                      (str(new_path), int(size), row['video_id'], row['path']))
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            return self.track_get(track_id)

    def _ensure_v5_schema(self, c):
        """Prompt 9: assistant conversations (local chat history) + tracks.user_tags."""
        columns = {row[1] for row in c.execute('PRAGMA table_info(tracks)')}
        if 'user_tags' not in columns:
            c.execute('ALTER TABLE tracks ADD COLUMN user_tags TEXT')
        c.execute("""CREATE TABLE IF NOT EXISTS assistant_conversations (
            id TEXT PRIMARY KEY, title TEXT, created REAL NOT NULL, updated REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS assistant_messages (
            id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, role TEXT NOT NULL,
            content TEXT NOT NULL, created REAL NOT NULL)""")
        c.execute('CREATE INDEX IF NOT EXISTS assistant_messages_conv '
                  'ON assistant_messages(conversation_id, created)')

    def assistant_conversation_create(self, title=''):
        ident, now = uuid.uuid4().hex, time.time()
        with self.lock:
            self.conn.execute('INSERT INTO assistant_conversations VALUES (?,?,?,?)',
                              (ident, (title or '')[:120], now, now))
            self.conn.commit()
        return ident

    def assistant_append(self, conversation_id, role, content):
        with self.lock:
            if self.conn.execute('SELECT 1 FROM assistant_conversations WHERE id=?',
                                 (conversation_id,)).fetchone() is None:
                raise KeyError('Unknown conversation')
            self.conn.execute('INSERT INTO assistant_messages VALUES (?,?,?,?,?)',
                              (uuid.uuid4().hex, conversation_id, role, content[:8000], time.time()))
            self.conn.execute('UPDATE assistant_conversations SET updated=? WHERE id=?',
                              (time.time(), conversation_id))
            self.conn.commit()

    def assistant_conversations(self):
        with self.lock:
            cur = self.conn.execute(
                'SELECT c.id, c.title, c.created, c.updated, COUNT(m.id) AS messages FROM '
                'assistant_conversations c LEFT JOIN assistant_messages m ON m.conversation_id=c.id '
                'GROUP BY c.id ORDER BY c.updated DESC LIMIT 50')
            cols = [c[0] for c in cur.description]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def assistant_conversation(self, conversation_id):
        with self.lock:
            cur = self.conn.execute('SELECT * FROM assistant_conversations WHERE id=?', (conversation_id,))
            row = self._row_dict(cur, cur.fetchone())
            if row is None:
                return None
            cur = self.conn.execute(
                'SELECT role, content, created FROM assistant_messages WHERE conversation_id=? '
                'ORDER BY created, rowid', (conversation_id,))
            row['messages'] = [dict(zip(('role', 'content', 'created'), r)) for r in cur.fetchall()]
            return row

    def assistant_conversation_delete(self, conversation_id):
        with self.lock:
            cur = self.conn.execute('DELETE FROM assistant_conversations WHERE id=?', (conversation_id,))
            self.conn.execute('DELETE FROM assistant_messages WHERE conversation_id=?', (conversation_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def tracks_fingerprints(self):
        """[(track_id, fingerprint_json)] for tracks that have been fingerprinted."""
        with self.lock:
            return self.conn.execute(
                "SELECT id, fingerprint FROM tracks WHERE fingerprint IS NOT NULL AND fingerprint != ''"
            ).fetchall()

    def recover_interrupted(self):
        """Jobs left 'running' by a crash or power loss go back to the queue."""
        recovered = []
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, video_id, created, updated, payload FROM jobs WHERE state='running'").fetchall()
            for ident, video_id, created, updated, packed in rows:
                job = _try_loads(packed)
                if job is None:
                    # One unreadable row must not poison startup for every other job:
                    # preserve it as a visible error placeholder (Phase 3).
                    LOG.error('Job %s payload is unreadable; preserving it as an error placeholder', ident)
                    self._write_locked(_unreadable_placeholder(ident, video_id, created, updated))
                    continue
                job.update(state='queued', stage='queued', percent=0,
                           message='Resumed after helper restart')
                self._write_locked(job)
                recovered.append(ident)
            self.conn.commit()
        return recovered

    def info(self):
        with self.lock:
            def _size(suffix):
                try:
                    return Path(str(self.path) + suffix).stat().st_size
                except OSError:
                    return 0
            return {
                'schema': self.conn.execute('PRAGMA user_version').fetchone()[0],
                'journal_mode': self.conn.execute('PRAGMA journal_mode').fetchone()[0],
                'synchronous': self.conn.execute('PRAGMA synchronous').fetchone()[0],
                'integrity': self.conn.execute('PRAGMA quick_check').fetchone()[0],
                'library_entries': self.conn.execute('SELECT COUNT(*) FROM library').fetchone()[0],
                'tracks': self.conn.execute('SELECT COUNT(*) FROM tracks').fetchone()[0],
                'db_bytes': _size(''),
                'wal_bytes': _size('-wal'),
            }

    # -- jobs -----------------------------------------------------------
    def _write_locked(self, job):
        job['updated'] = time.time()
        self.conn.execute(
            'UPDATE jobs SET state=?, updated=?, payload=?, rank=?, ord=?, priority=? WHERE id=?',
            (job['state'], job['updated'], json.dumps(job, ensure_ascii=False),
             _rank(job['state']), _order(job['state'], job['created']),
             int(job.get('priority', 1)), job['id']))

    def get(self, ident):
        with self.lock:
            row = self.conn.execute('SELECT payload FROM jobs WHERE id=?', (ident,)).fetchone()
            if not row:
                return None
            return _try_loads(row[0]) or _unreadable_placeholder(ident)

    def counts(self):
        with self.lock:
            return dict(self.conn.execute('SELECT state, COUNT(*) FROM jobs GROUP BY state').fetchall())

    @staticmethod
    def _encode_cursor(rank, order, ident):
        raw = json.dumps([rank, order, ident], separators=(',', ':')).encode()
        return base64.urlsafe_b64encode(raw).decode().rstrip('=')

    @staticmethod
    def _decode_cursor(cursor):
        try:
            if not isinstance(cursor, str) or len(cursor) > 200:
                raise ValueError
            raw = base64.urlsafe_b64decode(cursor + '=' * (-len(cursor) % 4))
            rank, order, ident = json.loads(raw)
            if rank not in (0, 1, 2) or not isinstance(order, (int, float)) \
                    or isinstance(order, bool) or not JOB_ID.fullmatch(str(ident)):
                raise ValueError
            return rank, float(order), ident
        except (ValueError, TypeError):
            raise ValueError('Invalid page cursor') from None

    def page(self, limit=50, cursor=None, state=None):
        """Return (jobs, next_cursor). Stable keyset paging, newest finished first."""
        if state is not None and state != 'active' and state not in STATES:
            raise ValueError('Unknown job state filter')
        limit = max(1, min(int(limit), 200))
        where, args = [], []
        single = state not in (None, 'active')
        if state == 'active':
            where.append("state IN ('queued','running')")
        elif state:
            where.append('state=?')
            args.append(state)
        if cursor:
            rank, order, ident = self._decode_cursor(cursor)
            if single:
                where.append('(ord, id) > (?, ?)')
                args += [order, ident]
            else:
                where.append('(rank, ord, id) > (?, ?, ?)')
                args += [rank, order, ident]
        sql = 'SELECT rank, ord, id, payload FROM jobs'
        if where:
            sql += ' WHERE ' + ' AND '.join(where)
        sql += ' ORDER BY ' + ('ord, id' if single else 'rank, ord, id') + ' LIMIT ?'
        with self.lock:
            rows = self.conn.execute(sql, args + [limit + 1]).fetchall()
        more = len(rows) > limit
        rows = rows[:limit]
        next_cursor = self._encode_cursor(*rows[-1][:3]) if more and rows else None
        return [(_try_loads(r[3]) or _unreadable_placeholder(r[2])) for r in rows], next_cursor

    def next_queued(self):
        with self.lock:
            rows = self.conn.execute(
                "SELECT id, video_id, created, updated, payload FROM jobs "
                "WHERE state='queued' ORDER BY priority DESC, ord, id").fetchall()
            for ident, video_id, created, updated, packed in rows:
                job = _try_loads(packed)
                if job is None:
                    # Unreadable queued row: persist its placeholder and move on to the
                    # next job instead of crashing the worker loop forever (review L6).
                    LOG.error('Queued job %s payload is unreadable; preserving it as an error placeholder', ident)
                    self._write_locked(_unreadable_placeholder(ident, video_id, created, updated))
                    continue
                job.update(state='running', stage='preparing', message='Starting job…', percent=0)
                self._write_locked(job)
                self.conn.commit()
                return job
            self.conn.commit()
            return None

    def update(self, ident, **values):
        with self.lock:
            job = self.get(ident)
            if not job or job['state'] in ('done', 'canceled'):
                return job
            job.update(values)
            self._write_locked(job)
            self.conn.commit()
            return job

    def commit_done(self, ident, values, library=None, track=None):
        """Mark a job done and index its file in ONE transaction (Stage C).

        `library` is (video_id, path, size) or None; `track` is an optional
        tracks-row dict (BMD 3.0) written in the same transaction. Either all
        writes land or none does: a crash between the file commit and this call
        can still leave an unindexed file (reconcile re-indexes it), but the DB
        never records done-without-index or index-without-done."""
        with self.lock:
            job = self.get(ident)
            if not job or job['state'] in ('done', 'canceled'):
                return job
            job.update(values)
            try:
                self.conn.execute('BEGIN IMMEDIATE')
                if library is not None:
                    video_id, path, size = library
                    self.conn.execute('INSERT OR REPLACE INTO library VALUES (?,?,?,?)',
                                      (video_id, str(path), int(size), time.time()))
                if track is not None:
                    self._track_put_locked(track)
                self._write_locked(job)
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            return job

    def enqueue(self, items, metadata, normalize, musicbrainz=JOB_OPTION_DEFAULTS['musicbrainz'],
                artwork=JOB_OPTION_DEFAULTS['artwork'], organize=JOB_OPTION_DEFAULTS['organize'],
                trim_start=JOB_OPTION_DEFAULTS['trim_start'], find_existing=None, format='wav',
                priority=1, rate_limit=''):
        result = {'added': [], 'duplicate': [], 'existing': []}
        with self.lock:
            count = self.conn.execute('SELECT COUNT(*) FROM jobs').fetchone()[0]
            if count + len(items) > MAX_HISTORY:
                raise ValueError('Queue history limit reached; clear finished jobs first')
            seen = set()
            for item in items:
                video_id = item['id']
                if video_id in seen:
                    continue
                seen.add(video_id)
                if find_existing and find_existing(video_id):
                    result['existing'].append(video_id)
                    continue
                active = self.conn.execute(
                    "SELECT 1 FROM jobs WHERE video_id=? AND state IN ('queued','running') LIMIT 1",
                    (video_id,)).fetchone()
                if active:
                    result['duplicate'].append(video_id)
                    continue
                ident, created = uuid.uuid4().hex, time.time()
                job = dict(id=ident, video_id=video_id,
                           url='https://www.youtube.com/watch?v=' + video_id,
                           title=item.get('title') or 'YouTube track', state='queued', stage='queued',
                           percent=0, message='Waiting in queue…', attempts=0, created=created,
                           updated=created, metadata=metadata, normalize=normalize,
                           musicbrainz=musicbrainz, artwork=artwork, organize=organize,
                           trim_start=trim_start, format=format,
                           priority=int(priority), rate_limit=rate_limit or '',
                           metadata_match='pending', artwork_source='',
                           album='', artist='', filename='', folder='', size_bytes=0)
                self.conn.execute(
                    'INSERT INTO jobs (id, video_id, state, created, updated, payload, rank, ord, priority) '
                    'VALUES (?,?,?,?,?,?,?,?,?)',
                    (ident, video_id, 'queued', created, created, json.dumps(job, ensure_ascii=False),
                     1, created, int(priority)))
                result['added'].append(ident)
            self.conn.commit()
        return result

    def cancel(self, ident):
        with self.lock:
            job = self.get(ident)
            if not job:
                raise KeyError('Unknown job')
            if job['state'] in FINAL_STATES:
                raise ValueError('This job is already finished')
            job.update(state='canceled', stage='canceled', percent=None, message='Canceled by user')
            self._write_locked(job)
            self.conn.commit()
            return job

    def retry(self, ident, find_existing=None):
        with self.lock:
            job = self.get(ident)
            if not job:
                raise KeyError('Unknown job')
            if job['state'] not in {'error', 'canceled'}:
                raise ValueError('Only failed or canceled jobs can be retried')
            if (job.get('kind') or 'download') == 'download' and find_existing and find_existing(job['video_id']):
                raise ValueError('Output already exists; skip duplicate')
            job.pop('last_error', None)   # a retried job must not carry its previous failure
            job.update(state='queued', stage='queued', percent=0, attempts=0,
                       message='Queued for retry…')
            self._write_locked(job)
            self.conn.commit()
            return job

    def clear_finished(self):
        with self.lock:
            cur = self.conn.execute("DELETE FROM jobs WHERE state IN ('done','error','canceled')")
            self.conn.commit()
            return cur.rowcount

    def states(self, ids):
        """Map job id -> (state, updated) for the ids that still exist."""
        found = {}
        with self.lock:
            for ident in ids:
                row = self.conn.execute('SELECT state, updated FROM jobs WHERE id=?', (ident,)).fetchone()
                if row:
                    found[ident] = (row[0], row[1])
        return found

    # -- library index (video id -> saved WAV) ------------------------------
    def library_get(self, video_id):
        with self.lock:
            row = self.conn.execute('SELECT path FROM library WHERE video_id=?', (video_id,)).fetchone()
            return row[0] if row else None

    def library_put(self, video_id, path, size):
        with self.lock:
            self.conn.execute('INSERT OR REPLACE INTO library VALUES (?,?,?,?)',
                              (video_id, str(path), int(size), time.time()))
            self.conn.commit()

    def library_upsert_many(self, rows):
        """Index many (video_id, path, size, added) rows in ONE transaction; returns rows inserted or changed.

        Unchanged rows are left untouched (no write), so rescanning an unchanged library writes nothing.
        """
        with self.lock:
            before = self.conn.total_changes
            self.conn.executemany(
                'INSERT INTO library (video_id, path, size, added) VALUES (?,?,?,?) '
                'ON CONFLICT(video_id) DO UPDATE SET path=excluded.path, size=excluded.size '
                'WHERE library.path != excluded.path OR library.size != excluded.size', rows)
            self.conn.commit()
            return self.conn.total_changes - before

    def library_page(self, after='', limit=2000):
        """Keyset page over the index (releases the lock between pages)."""
        with self.lock:
            return self.conn.execute('SELECT video_id, path FROM library WHERE video_id > ? ORDER BY video_id LIMIT ?',
                                     (after, limit)).fetchall()

    def library_forget_many(self, video_ids):
        with self.lock:
            self.conn.executemany('DELETE FROM library WHERE video_id=?', [(v,) for v in video_ids])
            self.conn.commit()

    def library_forget(self, video_id):
        with self.lock:
            self.conn.execute('DELETE FROM library WHERE video_id=?', (video_id,))
            self.conn.commit()

    # -- queue priority ---------------------------------------------------
    def set_priority(self, ident, priority):
        """Reprioritize a queued/running job (0 low, 1 normal, 2 high). The
        payload is the durable copy; the jobs.priority column is its index."""
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 2:
            raise ValueError('Invalid priority')
        with self.lock:
            job = self.get(ident)
            if not job:
                raise KeyError('Unknown job')
            if job['state'] not in ('queued', 'running'):
                raise ValueError('Only queued or running jobs can be reprioritized')
            job['priority'] = priority
            self._write_locked(job)
            self.conn.commit()
            return job

    # -- tracks library index (BMD 3.0) ------------------------------------
    @staticmethod
    def _row_dict(cursor, row):
        return dict(zip((col[0] for col in cursor.description), row)) if row else None

    def _track_values(self, track):
        now = time.time()
        values = {col: track.get(col) for col in self.TRACK_COLUMNS}
        values['path'] = str(track['path'])
        if values['added'] is None:
            values['added'] = now
        values['updated'] = now
        return values

    def _track_put_locked(self, track):
        values = self._track_values(track)
        cols = self.TRACK_COLUMNS
        assignments = ', '.join(f'{col}=excluded.{col}' for col in cols if col != 'path')
        self.conn.execute(
            f"INSERT INTO tracks (id, {', '.join(cols)}) VALUES ({', '.join(['?'] * (len(cols) + 1))}) "
            f'ON CONFLICT(path) DO UPDATE SET {assignments}',
            (track.get('id') or uuid.uuid4().hex, *[values[col] for col in cols]))
        row = self.conn.execute('SELECT id FROM tracks WHERE path=?', (values['path'],)).fetchone()
        return row[0] if row else track.get('id')

    def track_put(self, track):
        """Upsert one tracks row by path; returns the row id (preserved across updates)."""
        with self.lock:
            track_id = self._track_put_locked({**track, 'id': track.get('id') or uuid.uuid4().hex})
            self.conn.commit()
            return track_id

    def tracks_put_many(self, tracks):
        with self.lock:
            for track in tracks:
                self._track_put_locked(track)
            self.conn.commit()
            return len(tracks)

    def track_get(self, track_id):
        with self.lock:
            cur = self.conn.execute('SELECT * FROM tracks WHERE id=?', (track_id,))
            return self._row_dict(cur, cur.fetchone())

    def track_by_path(self, path):
        with self.lock:
            cur = self.conn.execute('SELECT * FROM tracks WHERE path=?', (str(path),))
            return self._row_dict(cur, cur.fetchone())

    def track_paths(self):
        """{path: (size, file_mtime)} for reconcile diffing (one short read txn)."""
        with self.lock:
            return {path: (size, mtime) for path, size, mtime in
                    self.conn.execute('SELECT path, size, file_mtime FROM tracks').fetchall()}

    def track_delete(self, track_id):
        """Remove a track row (and its playlist entries). The audio file and any
        other track sharing its video_id are untouched; the v1 dedup row goes
        only when it points at this track's path."""
        with self.lock:
            cur = self.conn.execute('SELECT * FROM tracks WHERE id=?', (track_id,))
            row = self._row_dict(cur, cur.fetchone())
            if row is None:
                return False
            self.conn.execute('DELETE FROM playlist_tracks WHERE track_id=?', (track_id,))
            self.conn.execute('DELETE FROM analysis_reports WHERE track_id=?', (track_id,))
            self.conn.execute('DELETE FROM metadata_history WHERE track_id=?', (track_id,))
            self.conn.execute('DELETE FROM tracks WHERE id=?', (track_id,))
            # The v1 dedup row deliberately survives: the file is still on disk,
            # and reconcile uses library-without-tracks as the 'removed' marker.
            self.conn.commit()
            return True

    def tracks_forget_paths(self, paths):
        with self.lock:
            ids = [r[0] for r in self.conn.execute(
                'SELECT id FROM tracks WHERE path IN (%s)' % ','.join('?' * len(paths)),
                [str(p) for p in paths]).fetchall()] if paths else []
            if ids:
                marks = ','.join('?' * len(ids))
                self.conn.execute(f'DELETE FROM playlist_tracks WHERE track_id IN ({marks})', ids)
                self.conn.execute(f'DELETE FROM analysis_reports WHERE track_id IN ({marks})', ids)
                self.conn.execute(f'DELETE FROM metadata_history WHERE track_id IN ({marks})', ids)
            self.conn.executemany('DELETE FROM tracks WHERE path=?', [(str(p),) for p in paths])
            self.conn.commit()
            return len(paths)

    # -- playlists & collections (BMD 3.0) ----------------------------------
    def playlist_create(self, name, kind='manual', query_json=None):
        ident, now = uuid.uuid4().hex, time.time()
        with self.lock:
            self.conn.execute('INSERT INTO playlists VALUES (?,?,?,?,?,?)',
                              (ident, name, kind, query_json, now, now))
            self.conn.commit()
        return self.get_playlist(ident)

    def get_playlist(self, playlist_id):
        with self.lock:
            cur = self.conn.execute('SELECT * FROM playlists WHERE id=?', (playlist_id,))
            row = self._row_dict(cur, cur.fetchone())
            if row is None:
                return None
            if row['kind'] == 'manual':
                cur = self.conn.execute(
                    'SELECT t.* FROM playlist_tracks pt JOIN tracks t ON t.id=pt.track_id '
                    'WHERE pt.playlist_id=? ORDER BY pt.position, pt.added_at', (playlist_id,))
                row['tracks'] = [self._row_dict(cur, r) for r in cur.fetchall()]
            else:
                row['tracks'] = []   # smart collections resolve via library search at read time
            return row

    def playlists_list(self):
        with self.lock:
            cur = self.conn.execute(
                'SELECT p.*, (SELECT COUNT(*) FROM playlist_tracks pt WHERE pt.playlist_id=p.id) AS manual_count '
                'FROM playlists p ORDER BY p.created, p.id')
            return [self._row_dict(cur, r) for r in cur.fetchall()]

    def playlist_delete(self, playlist_id):
        with self.lock:
            cur = self.conn.execute('DELETE FROM playlists WHERE id=?', (playlist_id,))
            self.conn.execute('DELETE FROM playlist_tracks WHERE playlist_id=?', (playlist_id,))
            self.conn.commit()
            return cur.rowcount > 0

    def _playlist_row(self, playlist_id):
        cur = self.conn.execute('SELECT * FROM playlists WHERE id=?', (playlist_id,))
        return self._row_dict(cur, cur.fetchone())

    def playlist_add(self, playlist_id, track_id):
        with self.lock:
            row = self._playlist_row(playlist_id)
            if row is None:
                raise KeyError('Unknown playlist')
            if row['kind'] != 'manual':
                raise ValueError('Smart collections are computed from a saved search')
            if self.conn.execute('SELECT 1 FROM tracks WHERE id=?', (track_id,)).fetchone() is None:
                raise KeyError('Unknown track')
            position = self.conn.execute(
                'SELECT COALESCE(MAX(position), -1) + 1 FROM playlist_tracks WHERE playlist_id=?',
                (playlist_id,)).fetchone()[0]
            self.conn.execute('INSERT OR IGNORE INTO playlist_tracks VALUES (?,?,?,?)',
                              (playlist_id, track_id, position, time.time()))
            self.conn.execute('UPDATE playlists SET updated=? WHERE id=?', (time.time(), playlist_id))
            self.conn.commit()
            return self.get_playlist(playlist_id)

    def playlist_remove_track(self, playlist_id, track_id):
        with self.lock:
            if self._playlist_row(playlist_id) is None:
                raise KeyError('Unknown playlist')
            self.conn.execute('DELETE FROM playlist_tracks WHERE playlist_id=? AND track_id=?',
                              (playlist_id, track_id))
            self.conn.execute('UPDATE playlists SET updated=? WHERE id=?', (time.time(), playlist_id))
            self.conn.commit()
            return self.get_playlist(playlist_id)

    def playlist_set_order(self, playlist_id, track_ids):
        """Replace a manual playlist's membership+order in one transaction.
        Every track id must exist; validation happens before any write."""
        with self.lock:
            row = self._playlist_row(playlist_id)
            if row is None:
                raise KeyError('Unknown playlist')
            if row['kind'] != 'manual':
                raise ValueError('Smart collections are computed from a saved search')
            for track_id in track_ids:
                if self.conn.execute('SELECT 1 FROM tracks WHERE id=?', (track_id,)).fetchone() is None:
                    raise KeyError('Unknown track')
            self.conn.execute('DELETE FROM playlist_tracks WHERE playlist_id=?', (playlist_id,))
            now = time.time()
            self.conn.executemany('INSERT INTO playlist_tracks VALUES (?,?,?,?)',
                                  [(playlist_id, tid, pos, now) for pos, tid in enumerate(track_ids)])
            self.conn.execute('UPDATE playlists SET updated=? WHERE id=?', (now, playlist_id))
            self.conn.commit()
            return self.get_playlist(playlist_id)

    def checkpoint(self):
        """Fold the WAL back into the main file (passive: never blocks writers)."""
        with self.lock:
            self.conn.execute('PRAGMA wal_checkpoint(PASSIVE)')

    def close(self):
        with self.lock:
            try:
                self.conn.execute('PRAGMA wal_checkpoint(PASSIVE)')
            except sqlite3.Error:
                pass
            self.conn.close()
