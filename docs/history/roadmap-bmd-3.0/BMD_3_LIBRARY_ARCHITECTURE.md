# BMD 3.0 — Library & Download Manager Architecture (Prompt 5, as implemented)

Supersedes MASTER/DB-spec sections where they differ. One download engine (`helper.py` single worker) — untouched in structure; the library is a new *index + query service* over its outputs.

## 1. Data model (schema v2, additive)

`user_version 1 → 2`, verified-backup migration (`.pre-3.0.bak` for v1→v2; v0 keeps `.pre-2.3.bak`), single `BEGIN IMMEDIATE` txn, rollback on crash (existing tests extended, still green). **Deviation from DB spec §3, deliberate:** the v1 `library(video_id,path,size,added)` table is **retained** as the per-video download-dedup authority (`find_existing` semantics unchanged); `tracks` is a parallel per-file index (upsert key = `path`, `video_id` non-unique so multi-format files coexist). Old code opening a v2 DB ignores new tables; new code refuses v3+ (existing downgrade guard).

New objects: `jobs.priority` (denormalised from payload, partial index for queued), `tracks` (36 cols: identity/tags/BPM/key/quality/file stats) with indexes (video, artist/album, added, camelot, bpm) + `tracks_fts` FTS5 external-content with insert/update/delete triggers (LIKE fallback if FTS5 unavailable), `playlists` + `playlist_tracks` (manual ordered membership, or smart = saved search JSON resolved at read).

Population paths (all host-side, no second writer): `commit_done(track=…)` in the *same transaction* as done-state + v1 library index (tags/BPM/key/loudness/format captured in `run_download`); `_finish_recovered_commit` (minimal row); `_mark_done_existing` (minimal row, try/except so it can never fail a completed download); `reconcile_library()` hourly/startup sync (minimal rows for untracked BMD files, preserves tag-rich rows, forgets vanished paths — files never deleted).

## 2. Download manager deltas

- **Priority:** enqueue accepts `priority` 0/1/2 (payload + column); `next_queued` orders `priority DESC, ord, id`; `priority` NM method reprioritizes queued/running jobs (`set_priority`, validated, finished jobs rejected); UI Boost button (queued, <high) in popup+dashboard job cards; priority persists across restart/retry (payload is truth, column is its index).
- **Bandwidth:** `rate_limit` enqueue param, host-validated (`_validate_rate_limit`: rebuilt from regex parts, `''`=unlimited) → yt-dlp `--limit-rate` via `_rate_args`. UI preset stored (`rate_limit` key: '',250K,500K,1M,2M,5M), applied by SW for every enqueue path (dashboard select, popup via SW merge, content/menu via `enqueueTrack`).
- **Concurrency:** remains **1 worker by design** — second-guessed and rejected for this prompt: `WORKER_STATE['current']`, watchdog single-current semantics, and cancel heartbeats are single-job invariants; downloads are subprocess/network-bound, so a second worker buys little and risks the proven cancel/watchdog paths. Recorded as a deliberate constraint, revisit only with a dedicated refactor.
- Everything else preserved verbatim: dedup, caps, retry policy, crash resume, validation (`validate_wav`), progress throttling, atomic commit, cache replay.

## 3. Library service (`app/helper/library_service.py`, read-only)

- `search_tracks`: FTS5 MATCH (tokenised `"token"*`, AND) with LIKE-escape fallback on syntax edges; exact filters (artist/album/format/key/camelot), BPM range; sorts added/title/bpm/duration; keyset cursor `(sortkey,id)`; per-row `file_present` stat. Hostile queries are literal (test-pinned).
- `facets`: artists/albums (derived grouping)/formats/camelots with counts.
- `library_stats`: totals/bytes/by-format + missing-file stat sweep.
- `find_duplicates`: **exact_file_duplicate** (same size + SHA-256 proof, hash-budgeted 256 files/64 MiB), **same_isrc**, **possible_same_recording** (normalised title+artist + duration ≤2 s — explicitly heuristic; no acoustic fingerprinting exists or is claimed). Report-only, never deletes.
- `consistency_report`: missing files, size drift, untagged tracks.
- `library.remove`: track row (+playlist entries, +v1 dedup row iff it points at that path) — **file untouched**, two-step confirm in UI.

## 4. Playlists & collections

Manual: create/add/remove/set-order (validated-before-write: unknown track ⇒ no change)/delete. Smart: saved search (`kind='smart'`, query JSON validated at creation), resolved live via search at ≤200. Host methods `playlists.*` (SW whitelist parity updated both sides). UI: dashboard Library page hosts playlists panel + track-detail add-to-playlist.

## 5. UI (dashboard primary; popup gains Boost only)

New **Music library** nav/page: stats line, search + format filter + sort, keyset list, track detail (tags, BPM/key/camelot/confidence-as-score, loudness, file state, source), add-to-playlist, remove-from-library (confirm, file-safe copy), playlists panel, health panel (consistency + duplicates report). Downloads page gains bulk actions over the loaded list (cancel queued / retry failed) and Boost on queued cards (shared `jobCard`, so popup matches). Settings gains the bandwidth preset. Empty states distinguish loading / disconnected / no-tracks / no-matches.

## 6. Security notes

No path inputs in any new method (track/playlist ids are 32-hex); all SQL parameterised (FTS expression built from escaped tokens); hashing reads only DB-listed local files, skips links; `library.remove` cannot reach the filesystem; rate-limit string rebuilt from regex captures (no argv injection into yt-dlp); schema migration never drops user tables (v1 library retained; incompatible-leftover repair unchanged).
