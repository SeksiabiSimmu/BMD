"""Music-library queries over the store's tracks index (BMD 3.0, Prompt 5).

Pure read-side service: search (FTS5 with LIKE fallback), facets, storage
statistics, duplicate identification, and metadata-consistency reporting.
It never writes files and never deletes anything; the only writes in the
library domain are track upserts at commit/reconcile time (store.py) and
user-confirmed playlist edits (store.py). File reads here are bounded stats
and optional content hashing for exact-duplicate proof.
"""
import base64
import hashlib
import json
import math
import os
import re
import sqlite3

import bmdfs
import intelligence

_SORTS = {
    'added': ('t.added', 'DESC'),
    'title': ('LOWER(t.title)', 'ASC'),
    'bpm': ('t.bpm', 'DESC'),
    'duration': ('t.duration_sec', 'DESC'),
}
_MAX_HASH_FILES = 256
_HASH_CHUNK = 1024 * 1024


def _encode_cursor(key, ident):
    raw = json.dumps([key, ident], separators=(',', ':')).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')


def _decode_cursor(cursor):
    try:
        if not isinstance(cursor, str) or len(cursor) > 200:
            raise ValueError
        raw = base64.urlsafe_b64decode(cursor + '=' * (-len(cursor) % 4))
        key, ident = json.loads(raw)
        if not isinstance(ident, str) or not re.fullmatch(r'[0-9a-f]{32}', ident):
            raise ValueError
        if key is not None and not isinstance(key, (str, int, float)):
            raise ValueError
        return key, ident
    except (ValueError, TypeError):
        raise ValueError('Invalid page cursor') from None


def _fts_expr(query):
    tokens = re.findall(r'[\w]+', query, flags=re.UNICODE)
    if not tokens:
        return None
    return ' AND '.join('"' + token.replace('"', '""') + '"*' for token in tokens)


def _like_expr(query):
    escaped = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f"%{escaped}%"


def _present(row):
    try:
        return os.path.isfile(row['path']) and not bmdfs.is_link(row['path'])
    except OSError:
        return False


def _with_present(rows):
    for row in rows:
        row['file_present'] = _present(row)
    return rows


def search_tracks(store, query='', filters=None, sort='added', limit=50, cursor=None):
    """Keyset-paged track search. Filters: artist/album/format/key/camelot (exact,
    case-insensitive), bpm_min/bpm_max (inclusive), rating_min, played (bool,
    tracks.play_count>0 — requires the column; absent column = filter ignored
    by caller validation). Unknown filter keys are ignored, never interpolated."""
    filters = filters or {}
    if not isinstance(sort, str) or sort not in _SORTS:
        raise ValueError('Unknown sort')
    limit = max(1, min(int(limit), 200))
    sort_col, direction = _SORTS[sort]
    where, args = [], []
    use_fts = bool(getattr(store, '_fts', False)) and bool(query and _fts_expr(query)) \
        and not filters.get('_force_like')
    with store.lock:
        if use_fts:
            where.append('t.rowid IN (SELECT rowid FROM tracks_fts WHERE tracks_fts MATCH ?)')
            args.append(_fts_expr(query))
        elif query:
            pattern = _like_expr(query)
            where.append("(t.title LIKE ? ESCAPE '\\' OR t.artist LIKE ? ESCAPE '\\' "
                         "OR t.album LIKE ? ESCAPE '\\' OR t.album_artist LIKE ? ESCAPE '\\')")
            args += [pattern] * 4
        for column, key in (('artist', 'artist'), ('album', 'album'), ('format', 'format'),
                            ('key_sig', 'key'), ('camelot', 'camelot')):
            if filters.get(key):
                where.append(f'LOWER(t.{column}) = LOWER(?)')
                args.append(str(filters[key]))
        for key, op in (('bpm_min', '>='), ('bpm_max', '<=')):
            if filters.get(key) is not None:
                try:
                    bound = float(filters[key])
                except (TypeError, ValueError):
                    raise ValueError('Invalid BPM filter') from None
                where.append(f't.bpm {op} ?')
                args.append(bound)
        if cursor:
            key, ident = _decode_cursor(cursor)
            op = '>' if direction == 'ASC' else '<'
            # (sortkey, id) tuple comparison. NULL sortkeys are reachable in
            # both directions (SQLite: NULLs first ASC, last DESC): a non-NULL
            # DESC cursor is followed by every NULL row; a NULL ASC cursor is
            # followed by the remaining NULLs and then every non-NULL row.
            if key is None:
                if direction == 'ASC':
                    where.append(f'({sort_col} IS NULL AND t.id > ? OR {sort_col} IS NOT NULL)')
                else:
                    where.append(f'({sort_col} IS NULL AND t.id < ?)')
                args.append(ident)
            elif direction == 'DESC':
                where.append(f'({sort_col} < ? OR ({sort_col} IS ? AND t.id < ?) OR {sort_col} IS NULL)')
                args += [key, key, ident]
            else:
                where.append(f'({sort_col} > ? OR ({sort_col} IS ? AND t.id > ?))')
                args += [key, key, ident]
        # The title sort key is SQL LOWER(title) (ASCII-only); select it verbatim
        # for the cursor instead of re-lowering in Python, whose Unicode lower()
        # disagrees on non-ASCII titles and would drop rows at page boundaries.
        sql = 'SELECT t.*, LOWER(t.title) AS _sort_key FROM tracks t' if sort == 'title' \
            else 'SELECT t.* FROM tracks t'
        if where:
            sql += ' WHERE ' + ' AND '.join(where)
        sql += f' ORDER BY {sort_col} {direction}, t.id {direction} LIMIT ?'
        try:
            rows = _fetch(store, sql, args + [limit + 1])
        except sqlite3.OperationalError:
            if not use_fts:
                raise
            # FTS syntax edge (e.g. stopword-only query): literal fallback, same page shape.
            return search_tracks(store, query=query, filters={**filters, '_force_like': True},
                                 sort=sort, limit=limit, cursor=cursor)
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = None
    if more and rows:
        last = rows[-1]
        key = last['_sort_key'] if sort == 'title' \
            else last[sort_col.split('.')[-1].strip('LOWER()')]
        next_cursor = _encode_cursor(key, last['id'])
    for row in rows:
        row.pop('fingerprint', None)   # large, never needed by list/search surfaces
        row.pop('_sort_key', None)     # internal cursor column, not an API field
    return {'tracks': _with_present(rows), 'next_cursor': next_cursor}


def _fetch(store, sql, args):
    cur = store.conn.execute(sql, args)
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def get_track(store, track_id):
    row = store.track_get(track_id)
    if row is None:
        return None
    return _with_present([row])[0]


def facets(store, cap=500):
    with store.lock:
        artists = _fetch(store, "SELECT artist AS name, COUNT(*) AS count FROM tracks "
                                "WHERE artist IS NOT NULL AND artist != '' GROUP BY artist "
                                "ORDER BY count DESC, artist LIMIT ?", [cap])
        albums = _fetch(store, "SELECT COALESCE(album_artist, artist, '') AS artist, "
                               "COALESCE(album, '') AS album, COUNT(*) AS count, MIN(year) AS year "
                               "FROM tracks GROUP BY 1, 2 ORDER BY count DESC, 2 LIMIT ?", [cap])
        formats = _fetch(store, "SELECT COALESCE(format, 'unknown') AS format, COUNT(*) AS count "
                                "FROM tracks GROUP BY 1 ORDER BY count DESC", [])
        camelots = _fetch(store, "SELECT camelot, COUNT(*) AS count FROM tracks "
                                 "WHERE camelot IS NOT NULL GROUP BY camelot ORDER BY camelot", [])
    return {'artists': artists, 'albums': albums,
            'formats': {r['format']: r['count'] for r in formats},
            'camelots': {r['camelot']: r['count'] for r in camelots}}


def library_stats(store):
    """Storage statistics. `bytes` sums indexed sizes; `missing` stats every
    path (bounded by library size, called on demand — native_host caches 30 s)."""
    with store.lock:
        total, total_bytes = store.conn.execute(
            'SELECT COUNT(*), COALESCE(SUM(size), 0) FROM tracks').fetchone()
        by_format = _fetch(store, "SELECT COALESCE(format, 'unknown') AS format, COUNT(*) AS count, "
                                  "COALESCE(SUM(size), 0) AS bytes FROM tracks GROUP BY 1 ORDER BY bytes DESC", [])
        paths = [r[0] for r in store.conn.execute('SELECT path FROM tracks').fetchall()]
    missing = sum(1 for p in paths if not _present({'path': p}))
    return {'tracks': total, 'bytes': int(total_bytes), 'missing_files': missing,
            'by_format': by_format}


def _sha256_file(path, budget):
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        while True:
            chunk = fh.read(_HASH_CHUNK)
            if not chunk:
                break
            digest.update(chunk)
            budget[0] -= len(chunk)
            if budget[0] <= 0:
                return None
    return digest.hexdigest()


def _normalise(text):
    return re.sub(r'[^a-z0-9]+', ' ', (text or '').lower()).strip()


def find_duplicates(store, hash_budget_bytes=64 * 1024 * 1024):
    """Duplicate groups in three evidence classes — reported, never acted on:
    - exact_file_duplicate: same size AND same SHA-256 of file content (proof).
    - same_isrc: different files carrying the same ISRC (same recording, noted).
    - possible_same_recording: same normalised title+artist and durations within
      2 s (heuristic only — NOT an acoustic fingerprint match; no fingerprinting
      is claimed anywhere in this API).
    - acoustic_match: chroma-sequence fingerprint similarity >= 0.95 (Prompt 7) —
      a *possible* same recording to review, never proof and never auto-merged.
    """
    with store.lock:
        rows = _fetch(store, 'SELECT id, path, size, title, artist, duration_sec, isrc, format '
                             'FROM tracks ORDER BY id', [])
    groups = []
    exact_members = set()
    by_size = {}
    for row in rows:
        if row['size'] and row['size'] > 0:
            by_size.setdefault(row['size'], []).append(row)
    budget = [hash_budget_bytes]
    hashed = 0
    for size, members in sorted(by_size.items()):
        if len(members) < 2:
            continue
        by_hash = {}
        for row in members:
            if hashed >= _MAX_HASH_FILES or budget[0] <= 0 or not _present(row):
                continue
            try:
                digest = _sha256_file(row['path'], budget)
            except OSError:
                continue
            hashed += 1
            if digest:
                by_hash.setdefault(digest, []).append(row)
        for digest, same in by_hash.items():
            if len(same) > 1:
                ids = [r['id'] for r in same]
                exact_members.update(ids)
                groups.append({'class': 'exact_file_duplicate', 'sha256': digest, 'size': size,
                               'track_ids': ids})
    by_isrc = {}
    for row in rows:
        if row.get('isrc'):
            by_isrc.setdefault(row['isrc'], []).append(row)
    for isrc, members in by_isrc.items():
        ids = [r['id'] for r in members if r['id'] not in exact_members]
        if len(ids) > 1:
            groups.append({'class': 'same_isrc', 'isrc': isrc, 'track_ids': ids})
    by_title = {}
    for row in rows:
        key = (_normalise(row['title']), _normalise(row['artist']))
        if key[0]:
            by_title.setdefault(key, []).append(row)
    for (title, artist), members in by_title.items():
        if len(members) < 2:
            continue
        remaining = [r for r in members if r['id'] not in exact_members]
        # Pairwise duration proximity within the group (small groups in practice).
        linked = []
        for i, row in enumerate(remaining):
            for other in remaining[i + 1:]:
                if row['duration_sec'] is not None and other['duration_sec'] is not None \
                        and abs(row['duration_sec'] - other['duration_sec']) <= 2.0 \
                        and row['path'] != other['path']:
                    linked.append((row['id'], other['id']))
        if linked:
            ids = sorted({tid for pair in linked for tid in pair})
            if len(ids) > 1:
                groups.append({'class': 'possible_same_recording', 'title': title, 'artist': artist,
                               'track_ids': ids})
    # Acoustic matches: chroma-sequence fingerprints (Prompt 7), only among
    # tracks already analysed. Candidates are bucketed by (length, first top
    # pitch class) so this never degrades to all-pairs on large libraries;
    # a pair still needs similarity >= threshold on the full alignment score.
    exact_pairs = set()
    for group in groups:
        if group['class'] == 'exact_file_duplicate':
            ids = group['track_ids']
            exact_pairs.update((ids[i], ids[j]) for i in range(len(ids)) for j in range(i + 1, len(ids)))
    try:
        fingerprints = {}
        for track_id, raw in store.tracks_fingerprints():
            try:
                blocks = json.loads(raw).get('blocks') or []
            except (ValueError, TypeError, AttributeError):
                continue
            valid = [b for b in blocks if isinstance(b, (list, tuple)) and len(b) >= 4
                     and all(isinstance(v, int) for v in b[:4])]
            if valid:
                fingerprints[track_id] = valid
    except AttributeError:
        fingerprints = {}
    if len(fingerprints) >= 2:
        buckets = {}
        for tid, blocks in fingerprints.items():
            buckets.setdefault((blocks[0][1], len(blocks) // 2), []).append(tid)
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        weakest = {}
        for (top, size_bucket), members in buckets.items():
            for neighbour_bucket in (size_bucket - 1, size_bucket, size_bucket + 1):
                others = buckets.get((top, neighbour_bucket), [])
                for i, left in enumerate(members):
                    for right in others:
                        if right <= left:
                            continue
                        if (left, right) in exact_pairs or (right, left) in exact_pairs:
                            continue
                        score = intelligence.fingerprint_similarity(fingerprints[left], fingerprints[right])
                        if score >= intelligence.FP_MATCH_THRESHOLD:
                            union(left, right)
                            key = (left, right)
                            weakest[key] = min(score, weakest.get(key, score))
        components = {}
        for tid in parent:
            components.setdefault(find(tid), []).append(tid)
        for members in components.values():
            if len(members) > 1:
                ids = sorted(members)
                scores = [v for (a, b), v in weakest.items() if a in ids and b in ids]
                groups.append({'class': 'acoustic_match',
                               'similarity': min(scores) if scores else None,
                               'track_ids': ids})
    return {'groups': groups, 'hashed_files': hashed, 'budget_exhausted': hashed >= _MAX_HASH_FILES or budget[0] <= 0}


def consistency_report(store):
    """Metadata/file consistency: missing files, size drift vs the index, and
    tracks with no title/artist/album at all (untagged). Read-only."""
    with store.lock:
        rows = _fetch(store, 'SELECT id, path, size, title, artist, album FROM tracks ORDER BY id', [])
    missing, drift, untagged = [], [], []
    for row in rows:
        if not _present(row):
            missing.append(row['id'])
            continue
        try:
            actual = os.path.getsize(row['path'])
        except OSError:
            missing.append(row['id'])
            continue
        if actual != row['size']:
            drift.append(row['id'])
        if not (row['title'] or row['artist'] or row['album']):
            untagged.append(row['id'])
    return {'total': len(rows), 'missing_files': missing, 'size_drift': drift, 'untagged': untagged}


# ---------------------------------------------------------- DJ intelligence --
# Deterministic compatibility scoring (no AI, no egress): key (Camelot wheel),
# tempo ratio (1x / half / double), an energy *estimate* from measured
# loudness + dynamic range, and genre/user-tag overlap. Every factor is
# reported in the explanation; missing data excludes that factor (weights
# renormalise) instead of guessing. Scores are compatibility heuristics —
# never presented as guaranteed musical correctness.

def energy_estimate(track):
    """0..1 energy estimate from measured loudness (70%) and dynamic range
    (30%): louder + more compressed reads as higher energy. None without LUFS."""
    loud = track.get('loudness_lufs')
    if loud is None:
        return None
    loud_part = max(0.0, min(1.0, (float(loud) + 36.0) / 24.0))
    dr = track.get('dynamic_range_db')
    dr_part = 1.0 - min(float(dr), 24.0) / 24.0 if dr is not None else 0.5
    return round(0.7 * loud_part + 0.3 * dr_part, 4)


def _tag_tokens(track):
    text = f"{track.get('genre') or ''} {track.get('user_tags') or ''}"
    return {t for t in re.split(r'[^a-z0-9]+', text.lower()) if len(t) > 2}


def _camelot_parts(code):
    m = re.fullmatch(r'(\d{1,2})([AB])', str(code or ''))
    return (int(m.group(1)), m.group(2)) if m else None


def _key_compat(a, b):
    ca, cb = _camelot_parts(a.get('camelot')), _camelot_parts(b.get('camelot'))
    if ca and cb:
        if ca == cb:
            return 1.0, f"Same Camelot key {a['camelot']}"
        if ca[0] == cb[0]:
            return 0.7, f"Relative major/minor ({a['camelot']} to {b['camelot']})"
        if ca[1] == cb[1] and abs(ca[0] - cb[0]) in (1, 11):
            return 0.8, f"Adjacent Camelot ({a['camelot']} to {b['camelot']}, fifth relation)"
        return 0.15, f"Distant Camelot keys ({a['camelot']} to {b['camelot']})"
    if a.get('key_sig') and b.get('key_sig'):
        if a['key_sig'] == b['key_sig']:
            return 1.0, f"Same key {a['key_sig']}"
        return 0.3, f"Different keys ({a['key_sig']} to {b['key_sig']})"
    return None, None


def _bpm_compat(a, b):
    if not a.get('bpm') or not b.get('bpm'):
        return None, None
    ratio = float(b['bpm']) / float(a['bpm'])
    dist = min(abs(math.log2(ratio)), abs(math.log2(ratio) - 1), abs(math.log2(ratio) + 1))
    score = max(0.0, 1.0 - dist * 2.5)
    relation = 'matches' if dist < 0.03 else ('half/double-time match' if dist < 0.06 else 'tempo differs')
    return round(score, 4), f"Tempo {relation} ({int(a['bpm'])} to {int(b['bpm'])} BPM)"


def _score_pair(seed, cand):
    weights = {'key': 0.35, 'bpm': 0.35, 'energy': 0.15, 'tags': 0.15}
    explanations = []
    got = {}
    score, why = _key_compat(seed, cand)
    if score is not None:
        got['key'] = score
        explanations.append(why)
    score, why = _bpm_compat(seed, cand)
    if score is not None:
        got['bpm'] = score
        explanations.append(why)
    ea, eb = energy_estimate(seed), energy_estimate(cand)
    if ea is not None and eb is not None:
        got['energy'] = round(max(0.0, 1.0 - abs(ea - eb) * 1.5), 4)
        explanations.append(f"Energy {'close' if abs(ea - eb) < 0.15 else 'differs'} ({ea:.2f} to {eb:.2f} est.)")
    ta, tb = _tag_tokens(seed), _tag_tokens(cand)
    if ta or tb:
        overlap = ta & tb
        got['tags'] = round(len(overlap) / max(1, len(ta | tb)), 4)
        if overlap:
            explanations.append('Shares tags: ' + ', '.join(sorted(overlap)[:4]))
    if not got:
        return 0.0, got, explanations
    total_w = sum(weights[k] for k in got)
    total = sum(weights[k] * v for k, v in got.items()) / total_w
    return round(total, 4), got, explanations


_DJ_COLS = ('id', 'title', 'artist', 'album', 'format', 'duration_sec', 'bpm', 'key_sig',
            'camelot', 'genre', 'user_tags', 'loudness_lufs', 'dynamic_range_db')


def _dj_candidates(store):
    with store.lock:
        return _fetch(store, 'SELECT ' + ', '.join(_DJ_COLS) + ' FROM tracks', [])


def dj_recommend(store, track_id, limit=10):
    seed = store.track_get(track_id)
    if seed is None:
        raise ValueError('Unknown track')
    limit = max(1, min(int(limit), 50))
    scored = []
    for cand in _dj_candidates(store):
        if cand['id'] == track_id:
            continue
        score, factors, why = _score_pair(seed, cand)
        scored.append({'track': {k: cand.get(k) for k in _DJ_COLS[:9]},
                       'score': score, 'factors': factors, 'explanation': why})
    scored.sort(key=lambda r: (-r['score'], (r['track'].get('title') or '').lower(), r['track']['id']))
    summary = {k: seed.get(k) for k in ('id', 'title', 'artist', 'bpm', 'key_sig', 'camelot')}
    return {'seed': summary, 'recommendations': scored[:limit]}


def dj_playlist(store, seed_id, length=12):
    seed = store.track_get(seed_id)
    if seed is None:
        raise ValueError('Unknown track')
    length = max(1, min(int(length), 50))
    pool = _dj_candidates(store)
    used = {seed_id}
    ordered = [seed]
    transitions = []
    current = seed
    while len(ordered) < length:
        best, best_score, best_why = None, -1.0, []
        for cand in pool:
            if cand['id'] in used:
                continue
            score, _factors, why = _score_pair(current, cand)
            if score > best_score:
                best, best_score, best_why = cand, score, why
        if best is None:
            break
        transitions.append({'from_id': current['id'], 'to_id': best['id'],
                            'score': best_score, 'explanation': best_why})
        ordered.append(best)
        used.add(best['id'])
        current = best
    return {'seed_id': seed_id,
            'tracks': [{k: t.get(k) for k in _DJ_COLS[:9]} for t in ordered],
            'transitions': transitions}


# ---------------------------------------------------------------- analytics --
def stats_overview(store, days=0):
    """Local analytics computed from tracks/jobs only. Duplicate figures are
    cheap *candidate* counts (same-size groups, same title+artist groups) —
    proof requires library.duplicates (hashing), labelled as such by callers."""
    with store.lock:
        total, total_bytes = store.conn.execute(
            'SELECT COUNT(*), COALESCE(SUM(size),0) FROM tracks').fetchone()
        by_format = _fetch(store, "SELECT COALESCE(format,'unknown') AS format, COUNT(*) AS count, "
                                  "COALESCE(SUM(size),0) AS bytes FROM tracks GROUP BY 1 ORDER BY bytes DESC", [])
        top_artists = _fetch(store, "SELECT artist, COUNT(*) AS count FROM tracks "
                                    "WHERE artist IS NOT NULL AND artist != '' GROUP BY artist "
                                    "ORDER BY count DESC, artist LIMIT 10", [])
        analysed = store.conn.execute('SELECT COUNT(*) FROM tracks WHERE analysed_at IS NOT NULL').fetchone()[0]
        has_bpm = store.conn.execute('SELECT COUNT(*) FROM tracks WHERE bpm IS NOT NULL').fetchone()[0]
        has_key = store.conn.execute('SELECT COUNT(*) FROM tracks WHERE key_sig IS NOT NULL').fetchone()[0]
        complete = {}
        for col in ('title', 'artist', 'album'):
            complete[col] = store.conn.execute(
                f"SELECT COUNT(*) FROM tracks WHERE {col} IS NOT NULL AND {col} != ''").fetchone()[0]
        bpm_rows = store.conn.execute('SELECT bpm FROM tracks WHERE bpm IS NOT NULL').fetchall()
        key_rows = {r['camelot']: r['count'] for r in _fetch(
            store, "SELECT camelot, COUNT(*) AS count FROM tracks WHERE camelot IS NOT NULL GROUP BY camelot ORDER BY camelot", [])}
        kind_sql = "COALESCE(json_extract(payload, '$.kind'), 'download')"
        job_states = dict(store.conn.execute(
            f"SELECT state, COUNT(*) FROM jobs WHERE {kind_sql} = 'download' GROUP BY state").fetchall())
        size_groups = store.conn.execute(
            'SELECT COUNT(*) FROM (SELECT size FROM tracks WHERE size > 0 GROUP BY size HAVING COUNT(*) > 1)'
        ).fetchone()[0]
        title_groups = store.conn.execute(
            "SELECT COUNT(*) FROM (SELECT LOWER(title) t FROM tracks WHERE title IS NOT NULL AND title != '' "
            "GROUP BY t, LOWER(COALESCE(artist,'')) HAVING COUNT(*) > 1)").fetchone()[0]
        artists_n = store.conn.execute(
            "SELECT COUNT(DISTINCT artist) FROM tracks WHERE artist IS NOT NULL AND artist != ''").fetchone()[0]
        albums_n = store.conn.execute(
            "SELECT COUNT(*) FROM (SELECT 1 FROM tracks GROUP BY COALESCE(album_artist, artist,''), COALESCE(album,'') "
            "HAVING COALESCE(album,'') != '')").fetchone()[0]
        if days and int(days) > 0:
            since = '-' + str(int(days)) + ' days'
            downloads = _fetch(store, "SELECT date(created,'unixepoch','localtime') AS day, state, COUNT(*) AS count "
                                      "FROM jobs WHERE created >= strftime('%s','now',?) "
                                      "AND COALESCE(json_extract(payload, '$.kind'), 'download') = 'download' "
                                      "GROUP BY day, state ORDER BY day",
                               [since])
        else:
            downloads = _fetch(store, "SELECT date(created,'unixepoch','localtime') AS day, state, COUNT(*) AS count "
                                      "FROM jobs WHERE COALESCE(json_extract(payload, '$.kind'), 'download') = 'download' "
                                      "GROUP BY day, state ORDER BY day", [])
    bins = [(50, 70), (70, 90), (90, 110), (110, 130), (130, 150), (150, 175), (175, 200), (200, 999)]
    bpm_hist = [{'range': f'{lo}-{hi if hi < 999 else "+"}', 'count': 0} for lo, hi in bins]
    for (bpm,) in bpm_rows:
        for i, (lo, hi) in enumerate(bins):
            if lo <= bpm < hi or (i == len(bins) - 1 and bpm >= lo):
                bpm_hist[i]['count'] += 1
                break
    done = job_states.get('done', 0)
    errored = job_states.get('error', 0)

    def pct(n):
        return round(100.0 * n / total, 1) if total else 0.0

    return {
        'library': {'tracks': total, 'bytes': int(total_bytes), 'artists': artists_n, 'albums': albums_n,
                    'by_format': by_format},
        'downloads': {'by_state': job_states,
                      'success_rate': round(done / (done + errored), 4) if (done + errored) else None,
                      'by_day': downloads},
        'bpm_distribution': bpm_hist,
        'keys': key_rows,
        'top_artists': top_artists,
        'analysis': {'analysed_pct': pct(analysed), 'has_bpm_pct': pct(has_bpm), 'has_key_pct': pct(has_key)},
        'metadata_completeness': {'title_pct': pct(complete['title']), 'artist_pct': pct(complete['artist']),
                                  'album_pct': pct(complete['album'])},
        'duplicate_candidates': {'same_size_groups': size_groups, 'same_title_artist_groups': title_groups},
    }
