# BMD 3.0.1 — Publication Report

**Status: PUBLISHED AND VERIFIED (risks R-1/R-2/R-6 carried and disclosed, as for 3.0.0)**
**Date:** 2026-12-13. Documentation-only follow-up; tag `v3.0.1` unchanged.

| Item | Value |
|---|---|
| Release | https://github.com/SeksiabiSimmu/BMD/releases/tag/v3.0.1 (public, non-draft) |
| Tagged commit | `3edddd917462fc095523003433359388563ae303` (main merge of PR #7; tree identical to bump commit `966e72b`) |
| PR CI | run 49086647599 (fast/standard/security/CodeQL pass @ `966e72b`) |
| Main CI | run 49087357097: fast/standard/security/full all success on `3edddd9` (first attempt) |
| Build | clean checkout, pinned Zig 0.14.1, SOURCE_DATE_EPOCH=1577836800; two builds byte-identical; `release_gate.py` RELEASE READY (1 unsigned warning); `/SELFTEST` pass |

Assets (re-downloaded and hash-verified after publication):

| Asset | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 424,879 | `82e5b64ce11315872368741db391549cbc1b8f205c30e8332f56d4ce4ce27f70` |
| `BraveMusicDownloader-extension-3.0.1.zip` | 95,478 | `f8ef31d073a5c10f44b8d3988303dfe43eb73c3316f8ace433a98fddea17a044` |
| `SHA256SUMS.txt` / `release.json` / `sbom.spdx.json` / `provenance.json` | 206 / 1,882 / 5,054 / 8,319 | `release.json` binds `source_commit 3edddd9…`, `signed:false`; SBOM namespace bound to `3edddd9…`; provenance regenerated for this commit (copies in `evaluations/release-3.0.1/`) |

Contents: post-3.0.0 hardening fixes on `main` (PR #6 consolidation) plus the
capability-based helper-compatibility fix and the 3.0.1 version bump (PR #7).
The earlier concurrent-session compatibility fix was reviewed, mutation-tested
and regression-tested in this session before inclusion (see commit `e936355`).

Accepted risks unchanged: R-1 clean-Windows install not executed (owner
override, not claimed); R-2 FFmpeg formal legal confirmation not recorded
(verbatim-download + source-offer posture, no clearance claimed); R-6 unsigned.
`v3.0.0` tag and assets are untouched and remain the 3.0.0 record.
