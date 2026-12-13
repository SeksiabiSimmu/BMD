# BMD 3.0 — Prompt 5 Implementation Report: Download Manager & Intelligent Music Library

Delivered on the existing single download engine (no second engine, yt-dlp/FFmpeg behaviour preserved). Details: `BMD_3_LIBRARY_ARCHITECTURE.md`; performance: `BMD_3_PERFORMANCE_ASSESSMENT.md`.

## Implemented

**Database (schema v2)** — `store.py`: additive migration (verified backup, one txn, rollback-preserved) adding `jobs.priority`, `tracks` (+FTS5 +triggers +5 indexes), `playlists`/`playlist_tracks`. v1 `library` retained as dedup authority (deliberate deviation from the DB spec's replace-plan; safer and reversible). Jobs/settings/history preserved (migration tests + full suite green).

**Library population** — tag-rich rows at `commit_done` (same txn), minimal rows on recovered/existing commits and reconcile sync; FTS triggers keep search current on every upsert.

**Library service + host methods** — `library.search/get/list/facets/stats/duplicates/consistency/remove`, `playlists.list/get/create/delete/add/remove/set`, `priority`; duplicates distinguish SHA-256-proven exact files from ISRC links and title/artist/duration heuristics (labelled heuristic, no fingerprint claim, delete-nothing). `library.duplicates`/`consistency` run in the threaded lane.

**Download manager** — queue priority end-to-end (enqueue param → payload+column → `next_queued` order → `priority` method → Boost UI, persisted across restart/retry); bandwidth preset end-to-end (dashboard select → storage → SW merge on every enqueue path → host validation → yt-dlp `--limit-rate`); concurrency deliberately remains 1 (documented invariant, see LIBRARY_ARCHITECTURE §2). Resume/retry/cancel/dedup/validation/progress machinery untouched.

**UI** — dashboard Music Library page (search/filter/sort, keyset list, track detail with intelligence+quality fields, add-to-playlist, file-safe remove, playlists panel, health checks), Downloads bulk actions over the loaded list, Boost in shared job cards (popup+dashboard), bandwidth select in settings.

## Tests (new `tests/test_library_v2.py`, 19 tests, CI fast tier)

v1→v2 migration (history/library preserved, backup exists, reopen no-op, v99 refusal) · commit-txn track write · FTS search/filters/sort/cursor integrity · hostile-query literal safety · FTS trigger updates · facets/stats · 2,000-track search bound · exact-duplicate proof (files intact) · similar-recording labelling · consistency (missing/drift/untagged) · playlist lifecycle/order-rejection-atomicity/smart collections · priority ordering/validation/persistence · rate-limit validation + dispatch carriage · track-delete keeps file.

**Regressions:** Python `test_app + test_library_v2 + test_protocol_v2 + test_quality_gates + test_paths_overrides` = **201 OK**; JS full suite **188/188**; Ruff clean. Three existing tests were updated for intentional contract changes (schema version 1→2 ×4 assertions, jobs INSERT column count ×2, cancel-during-finalize stub signature +`track=`).

## Residuals / deferred

Tag-rich backfill for pre-3.0 files is reconcile-minimal (title from filename; full tag read-back is Metadata Studio territory, Prompt 6). Player/play-counts not in this prompt (no `play_events` yet). Concurrency >1 deferred with rationale. Serena MCP still unavailable (navigation by direct read + tests). Full CI standard/full tiers not run locally.
