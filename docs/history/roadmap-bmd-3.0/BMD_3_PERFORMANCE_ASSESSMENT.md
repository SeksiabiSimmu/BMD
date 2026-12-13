# BMD 3.0 — Performance Assessment (Prompt 5 library)

Measured locally (uv CPython 3.12.16, Windows, tmpfs-less disk under `%TEMP%`-style tmp dir) with seeded stores; CI runs the same assertions with generous bounds. Numbers are single-run indications, not guarantees.

## Library queries at 2,000 tracks

| Operation | Measured | Budget (MASTER §9.2) |
|---|---|---|
| Seed 2,000 tracks (`tracks_put_many`, one txn) | 0.125 s | — |
| FTS search `track 1999` | <0.001 s | p95 ≤150 ms @10k |
| Filtered search (artist) | <0.001 s | ≤150 ms |
| `facets` (group-bys, capped 500) | <0.001–0.01 s | — |
| `library_stats` (incl. per-path stat sweep) | ~0.005 s (no files) | on-demand only |
| `consistency_report` (2,000 stats) | 0.016 s | threaded lane host-side |

Extrapolation: indexed FTS/filter paths stay O(matches); the stat sweeps in stats/consistency are O(library size) — at 10k files ≈ 80–150 ms local-disk, which is why both run in the threaded lane and stats is UI-on-demand, never per-poll. Duplicate hashing is budget-capped (≤256 files, ≤64 MiB read per call) and threaded.

## Download-path costs added

- `commit_done` tracks upsert: one extra indexed insert inside the existing transaction — negligible vs encode; FTS trigger adds one index update.
- Reconcile: one `track_paths` read + inserts only for *new* files (steady state writes nothing, like the v1 index); `size+mtime` short-circuit keeps rescans cheap.
- Priority: partial index lookup in `next_queued`; payload column kept in sync by `_write_locked` (single-row update already happening).
- Rate limit: no host cost (yt-dlp-side throttle).

## Regression evidence

`test_app` (155) + `test_library_v2` (19) + `test_protocol_v2` (17) + quality gates: **201 tests OK in 63 s** locally (includes the ffmpeg-backed download pipeline). JS: **188/188** (60 s; background suite's real-timer sleeps dominate). Large-library timing is also asserted in-suite (`test_large_library_search_is_fast_enough`, <2 s bound at 2,000 rows).
