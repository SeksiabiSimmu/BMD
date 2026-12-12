"""SQLite job store: WAL + synchronous=FULL, indexed, keyset-paginated.

Schema history
  user_version 0  v2.0.x database (jobs table only)  -> migrated in place after a backup
  user_version 1  v2.3.0: rank/ord paging columns, composite indexes, library index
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

SCHEMA_VERSION = 1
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
        except sqlite3.DatabaseError as exc:
            if not _is_corruption(exc):
                self.conn.close()
                raise
            self._quarantine(exc)
            self.conn = self._connect()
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
                c.execute('COMMIT')
            except BaseException:
                c.execute('ROLLBACK')
                raise
            return
        has_jobs = c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='jobs'").fetchone()
        if has_jobs:
            backup = self.path.with_name(self.path.name + '.pre-2.3.bak')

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
                'db_bytes': _size(''),
                'wal_bytes': _size('-wal'),
            }

    # -- jobs -----------------------------------------------------------
    def _write_locked(self, job):
        job['updated'] = time.time()
        self.conn.execute(
            'UPDATE jobs SET state=?, updated=?, payload=?, rank=?, ord=? WHERE id=?',
            (job['state'], job['updated'], json.dumps(job, ensure_ascii=False),
             _rank(job['state']), _order(job['state'], job['created']), job['id']))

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
                "WHERE state='queued' ORDER BY ord, id").fetchall()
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

    def commit_done(self, ident, values, library=None):
        """Mark a job done and index its file in ONE transaction (Stage C).

        `library` is (video_id, path, size) or None. Either both writes land or
        neither does: a crash between the file commit and this call can still
        leave an unindexed file (reconcile re-indexes it), but the DB never
        records done-without-index or index-without-done."""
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
                self._write_locked(job)
                self.conn.execute('COMMIT')
            except BaseException:
                self.conn.execute('ROLLBACK')
                raise
            return job

    def enqueue(self, items, metadata, normalize, musicbrainz=JOB_OPTION_DEFAULTS['musicbrainz'],
                artwork=JOB_OPTION_DEFAULTS['artwork'], organize=JOB_OPTION_DEFAULTS['organize'],
                trim_start=JOB_OPTION_DEFAULTS['trim_start'], find_existing=None, format='wav'):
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
                           metadata_match='pending', artwork_source='',
                           album='', artist='', filename='', folder='', size_bytes=0)
                self.conn.execute(
                    'INSERT INTO jobs (id, video_id, state, created, updated, payload, rank, ord) '
                    'VALUES (?,?,?,?,?,?,?,?)',
                    (ident, video_id, 'queued', created, created, json.dumps(job, ensure_ascii=False),
                     1, created))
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
            if find_existing and find_existing(job['video_id']):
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
