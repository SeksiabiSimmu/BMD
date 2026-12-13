# BMD 3.0 — Performance Baseline (Prompt 10)

Measured on the dev machine (Windows, uv CPython 3.12.16, loopback/disk locales vary — treat as baseline orders of magnitude, re-measure on target hardware before quoting). Existing gate script: `scripts/perf_baseline.py` (gross-regression thresholds retained).

## Existing pipeline (script-verified, 3.0 tree)

| Metric | Baseline (~2.7.x) | Measured now |
|---|---|---|
| Host spawn → health | ~100 ms | **177 ms** (threshold 2000 ms) |
| Host idle CPU | ~0% | **0.0%** of one core |
| `store.page(50)` @500 jobs | 0.3 ms | **0.37 ms** |
| `store.update` (WAL commit) | 0.9 ms | **0.84 ms** |
| Installer diagnose / hostcheck (scratch) | — | **2 ms / 1 ms** |
| ffmpeg loudnorm measure (180 s song) | — | 5,164 ms (pinned-cache ffmpeg; dominated by decode pass) |
| ffmpeg FLAC encode 180 s | — | 159 ms |

## 3.0 surfaces (new measurements)

| Metric | Measured | Notes |
|---|---|---|
| Seed 10,000 tracks (one txn) | 657 ms | bulk insert path |
| Library FTS search @10k | **0.31 ms** median | prefix tokens |
| Library filtered list @10k | **4.0 ms** median | artist filter, first page |
| Library first page (no filter) @10k | **0.60 ms** | indexed `added` order |
| Facets @10k | ~15 ms | group-by scans; UI on-demand only |
| `stats.overview` @10k | ~31 ms | aggregates only, no hashing |
| Media full GET 5 MB (loopback) | 15 ms | ≈350 MB/s local; chunked streaming |
| Media Range (4 KB) latency | sub-ms median | seek responsiveness fine |
| NM dispatch health/jobs (in-process) | <0.01 ms median | queue ops dominated by WAL commits (above) |
| Intelligence benchmark case (30 s synthetic) | median 0.53 s, max 0.94 s | detector-only; peak traced memory ≈8.7 MB |
| Consistency report @2,000 stats | 16 ms | stat sweep scales ~linearly; threaded lane |

## Bottleneck disposition

None identified that block beta. Known costs by design: loudnorm measurement is a full decode pass (~5 s per 3 min track — download-time only, cached result reused by intelligence when fresh); duplicate hashing and consistency stat-sweeps are O(library) but budget-capped (256 files/64 MiB) and threaded; dashboard/library refetches on navigation are uncached (fine at observed scales, revisit if 50k+ libraries are targeted). Extension startup is dominated by host spawn→health (177 ms); SW script load itself is sub-frame in the vm harness (suites instantiate in ms).
