# BMD 3.0 — Database Specification (SQLite schema v2)

Normative storage design behind API_CONTRACTS. Foundation: schema v1 (`SCHEMA_VERSION=1`, `store.py`) — WAL, `synchronous=FULL`, `busy_timeout=10000`, single connection behind `RLock`, corruption→quarantine-by-rename (never delete), per-row payload placeholders. All of that is **preserved**; v2 is additive inside those rules.

## 1. Ownership & principles

- **Sole writer:** the Python host process. Extension storage never mirrors library/jobs data (MASTER §2.2).
- **Additive evolution:** new columns nullable/defaulted; new tables; `user_version 1→2` migration with verified backup (§7). Downgrade (open v2 DB with v1 code) refuses with the existing `RuntimeError` pattern — installer upgrade replaces app+extension atomically, so this only bites manual rollbacks (documented).
- **No path inputs:** every row references files by host-resolved `path` under OUTPUT (or CACHE for temps); extension sends ids only.
- **Rebuildability:** `tracks` is an index over (a) job history and (b) files on disk (embedded tags + Source comment) — reconcile can rebuild it; losing it is recoverable, losing `jobs` history is not (hence backup-migration care).

## 2. Browser storage responsibilities (not SQLite)

| Store | Keys (existing + new) | Owner |
|---|---|---|
| `storage.local` | `metadata, normalize, musicbrainz, artwork, organize, trim_start, notifications, format` (existing catalog, verbatim) · `advanced_open` · `checkForUpdates` · `browserPreview` | SettingsService; read by SW at enqueue |
| `storage.local` | `bmdBackoff {failures,blockedUntil}`, `bmdWatchedStates` (existing SW resilience) | SW only |
| `storage.local` | `bmd.player` mirror `{track_id, playing, position_sec, queue_track_ids, context_label, updated_at}` (position throttled ≥5s writes) | PlayerService (cross-surface sync bus) |
| `storage.local` | `bmd.recent_searches[≤8]`, `bmd.ui {density, theme}` | UI |
| `storage.session` | media `{base_url, token, boot_id}` (never persisted across browser restart) | PlayerService |
| Host file (not DB, not browser) | `assistant-config.json` in DATA_DIR: `{enabled, provider, endpoint, model, api_key}` — user-ACL, write-only via NM, scrubbed from logs; deleted by factory-reset in Settings | `ai_service` only |

## 3. `tracks` (supersedes v1 `library`)

> **Implementation deviation (Prompt 5, recorded):** as built, `tracks` is a parallel per-file index and v1 `library` is **retained** as the per-video dedup authority (`find_existing` unchanged); migration is purely additive — nothing is dropped. See `BMD_3_LIBRARY_ARCHITECTURE.md` §1. The schema below is otherwise as implemented (minus `rating`, deferred).

v1 `library(video_id PK, path, size, added)` migrates → `tracks` (copy, §7); v1 `library` then dropped *after* verification (kept until migration commits).

```sql
CREATE TABLE tracks (
  id TEXT PRIMARY KEY,                    -- 32-hex uuid (JOB_ID discipline)
  video_id TEXT,                          -- nullable (non-YouTube/process outputs); partial-unique below
  path TEXT NOT NULL UNIQUE, size INTEGER NOT NULL, added REAL NOT NULL, updated REAL NOT NULL,
  title TEXT, artist TEXT, album TEXT, album_artist TEXT, genre TEXT, year INTEGER,
  track_no INTEGER, disc_no INTEGER, composer TEXT, publisher TEXT, isrc TEXT,
  bpm REAL, bpm_alt REAL, bpm_ambiguity TEXT, bpm_confidence REAL,  -- score, never probability
  key_sig TEXT, camelot TEXT, key_confidence REAL,
  source_url TEXT, artwork_source TEXT,
  format TEXT, duration_sec REAL, sample_rate INTEGER, channels INTEGER,
  codec TEXT, bit_rate_kbps INTEGER,      -- quality block (§5)
  loudness_lufs REAL, true_peak_dbtp REAL, clipping TEXT,
  play_count INTEGER NOT NULL DEFAULT 0, last_played_at REAL,
  rating INTEGER NOT NULL DEFAULT 0       -- 0=unrated, 1–5 (may stay 0-only in 3.0 UI)
);
CREATE UNIQUE INDEX tracks_video ON tracks(video_id) WHERE video_id IS NOT NULL;
CREATE INDEX tracks_artist ON tracks(artist, album, track_no);
CREATE INDEX tracks_added ON tracks(added DESC, id);
CREATE INDEX tracks_bpm ON tracks(bpm); CREATE INDEX tracks_key ON tracks(camelot);
```

Populated at download-commit (from the same tag dict that gets embedded — single source, existing `metadata_from_info` result) and by reconcile (ffprobe + embedded-tag read-back for pre-existing/DB-loss files, existing Source-comment recovery). `format` ∈ {wav,flac,mp3} by extension. Tags may be NULL (never the `"Unknown artist"` display fallback — existing rule).

## 4. Albums & artists (derived, no tables in 3.0)

Album identity = normalised `(COALESCE(album_artist, artist), album)`; `library.list?album_key` and facets group by it (SQL `GROUP BY` + `MIN(year)`), generating `album_key = urlsafe(b64)` in the API layer. Materialised album/artist tables are deferred until profiling demands them (same discipline as v1's denormalised `rank/ord` only where paging needed them).

## 5. Quality & analysis retention

Current report lives on `tracks` columns (§3 quality block) — one row per track, overwritten by re-analyse. **History:** `quality_reports(id, track_id FK→tracks.id ON DELETE CASCADE-ish (host-enforced), at REAL, source_json TEXT, result_json TEXT)` appended at every analyse (download-time + reanalyse), capped 20/track (prune oldest on insert), enabling the intelligence "last analysis" vs history view. Job payloads also keep `analysis_error` (existing). Confidence stored as-is from detectors (score semantics unchanged).

## 6. Jobs, plays, assistant, metadata history

- **`jobs`** — unchanged v1 shape (`id, video_id, state, created, updated, payload, rank, ord` + 3 indexes). Payload gains: `kind` (default `"download"`), `track_id?` (retag/process/reanalyse), `op?`, plus existing completion keys. `MAX_HISTORY=5000`, dedup rules, keyset paging unchanged. Kind-specific payload validation in `helper` (host-side), mirroring enqueue validation.
- **`play_events`** `(id INTEGER PK AUTOINCREMENT, track_id TEXT NOT NULL, at REAL NOT NULL, played_seconds INTEGER NOT NULL)` — written by `library.played` (≥30s or ended only); retention: prune >365d on maintenance; `play_count/last_played_at` are the denormalised read path.
- **`metadata_history`** `(id, track_id, at, before_json, after_json, job_id)` — written by successful retag jobs; powers one-click revert (issues a new retag job with `before_json` fields). Cap 20/track.
- **`assistant_conversations`** `(id, created, updated, title)` + **`assistant_messages`** `(id, conversation_id, at, role, content)` — local chat log; delete-conversation cascades (host-enforced); **never** syncs anywhere; excluded from diagnostics bundles by default.
- **`stats_daily`** — *not* a table in 3.0: `stats.overview` aggregates `jobs`+`play_events` on indexed ranges (≤5000 jobs makes this ≤300ms honest; revisit with a rollup table if caps change).

FTS: `CREATE VIRTUAL TABLE tracks_fts USING fts5(title, artist, album, content='tracks', content_rowid='rowid')` with update triggers (or host-maintained sync inside the same transactions — implementer's choice, same tests either way); queries parameterised, tokens escaped, literal-fallback per API §3.

## 7. Migration v1 → v2 (`user_version` 1 → 2)

Mirrors the verified v0→v1 pattern exactly: (1) `conn.backup()` to `queue.sqlite3.pre-3.0.bak.tmp`, `quick_check` must be `ok`, atomic rename to `.bak` — refuse to migrate without a verified backup; (2) single `BEGIN IMMEDIATE`: create `tracks`+indexes+FTS, copy `library` rows (`added→added/updated`, `size`), drop `library` *inside the same transaction after copy-count verification*; add `mood/assistant/play/metadata_history/quality_reports` tables; `PRAGMA user_version=2`; COMMIT; any exception → ROLLBACK (DB untouched, `user_version` stays 1). Idempotent re-open (existing v1-repair pattern). Crash-mid-migration → next open re-runs from v1 (existing test shape). Corruption quarantine unchanged (pre-migration `quick_check` gate already exists).

## 8. Reconcile & integrity

Host startup/maintenance (existing hourly loop): stat `tracks` paths (missing → `file_present=false` at read time, row kept), scan OUTPUT for untracked files (tag-read-back → insert rows; Source-comment video_id recovery, existing), refresh `size/mtime` drift. Full-tag re-read only when `size`/`mtime` changed (cheap steady state). `Store.info()` extended: `schema, tracks, play_events, db_bytes` (existing keys preserved).

## 9. Retention & privacy

Jobs 5000 cap (existing); history tables capped per §5–6; play_events 365d rolling; assistant history user-deletable, excluded from exports; **no row ever contains API keys** (config file only, §2); error strings URL-scrubbed at write (existing); diagnostics bundle includes schema version + counts, never conversation content or source URLs beyond the existing scrubbed log tail.
