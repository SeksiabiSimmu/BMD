# BMD Phase 24 — Release Hardening & 2.7.1 Preparation Report

Date: 2026-12-12 · HEAD unchanged: `9416491011813db336d66622e8e155b00b4cca99` (no commits/pushes/tags/releases; no global native-host install). Serena MCP was unavailable this session (negotiation failure, noted Phase 23); exploration used ruff + grep + the test suites. Context7/Playwright-MCP/Sentry added nothing beyond the Playwright-driven Brave test below.

## A. Executive summary

BMD is now consistently versioned **2.7.1** and rebuilt as a verified RC in
`evaluations/release/dist-rc/`. All suites green (Python 589 OK, JS 159/159), build
byte-identical on rebuild, Brave isolated-profile test passes. One genuine build-gate
catch during the transition (launcher PE `SETUP_VER_PATCH`) was fixed. No speculative
optimizations were made: measured hot paths are already fast, and minification was
rejected on evidence (see §C/§D). Outstanding items are all either user-authorization
steps (commit/tag/publish, global Brave+native E2E) or long-standing disclosed
limitations (clean-VM pass, human accuracy validation = 0 labels).

## B. Codebase cleanup

- **Version transition (owned, complete):** `VERSION`, extension manifest,
  `helper.py` (×2), `native_host.py`, `music_metadata.py` UA, `installer_core.py` (×2),
  `Setup.ps1` (×3), `app/Uninstall.ps1`, `setup_version.h` (text **and**
  `SETUP_VER_PATCH 0→1` — caught by the builder's PE-version gate on first build),
  `setup.manifest` (`2.7.1.0`), `app/README.md`, root `README.md` tree-version line,
  `CHANGELOG.md` (`## Unreleased` → `## 2.7.1`; historical `## 2.7.0` untouched),
  root `RELEASE_NOTES.md` rewritten for 2.7.1, tests (`test_installer.py` ×6,
  `test_app.py`, `test_browser.py` comment, `background.test.js`, PS fixtures ×all
  current-version strings). Deliberately preserved: published-2.7.0 download links in
  README (live until 2.7.1 is published), historical changelog, `updated 2.7.0 -> 2.7.1`
  from-side references.
- **Dead-code audit (shipped code):** ruff (F401/F811/F841) over all shipped Python =
  **clean**; no `console.log`/TODO/debugger/FIXME in shipped JS/Python/PS1; all four
  `extension/audio/*.js` modules verified referenced (worker, popup, importScripts).
  Nothing shipped was removed — there was nothing verified-dead to remove.
- **Removed (scaffolding only):** Phase 23/24 scratch scripts (`_gdiff.py`,
  `_bump271.py`, `_bench.py`, `_brave_test.py`), the RC venv (`rcvenv/`, recreate:
  `python -m venv` + `pip install numpy==2.5.5 playwright==1.66.0 ruff` +
  `python -m playwright install chromium`), scratch rebuild folder, `__pycache__` debris.
- **Retained deliberately:** research modules/tests/evaluations (evidence, builder-excluded
  from payload), Phase 23 reports (historical; superseded where noted), `dist-check/`
  old build (untracked, documented do-not-use).

## C. Performance (measured, no speculative changes)

Baseline bench (rcvenv, numpy path): `analyse_segments` on a 12 s synthetic track
≈ **0.066–0.069 s/track**; store insert 5,000 jobs ≈ **0.12 s**; keyset page-walk over
5,000 rows ≈ **0.03 s**. SQLite already uses WAL + `synchronous=FULL` + composite
indexes + keyset pagination. No bottleneck with evidence was found, so **no hot-path
code was changed** — per instructions, activity was not invented. JS poller/listeners
are covered by the 159-test suite (no duplicate-listener findings in audit).

## D. Minification and packaging

Phase 23 payload (unchanged in structure): `Application.zip` raw 488,735 B → 177,405 B
(36.3%); extension zip raw 169,421 B → 64,281 B (37.9%) — already deflated.
JS/CSS minification would save roughly 20–30 KB of a 64 KB zip while (a) forcing
build-time transform of sources the tests import directly, (b) harming field
debuggability, and (c) risking behavioural drift for no user-visible benefit.
**Decision: no minification.** 2.7.1 sizes vs Phase 23 2.7.0-RC: Setup.exe
316,901 → 316,905 B; offline 210,043,885 → 210,043,901 B; extension zip
64,281 → 64,282 B (version-string bytes only).

## E. Security

Re-audited in Phase 23 (`security-audit.md`), still accurate. Phase 24 changes:
CI Playwright pinned (`playwright==1.66.0`, dev-only) and JS suites globbed
(`node --test "tests/js/*.test.js"`, verified 159 locally — the bare-directory form
fails on Node 24 here, hence the quoted glob). Unresolved observations (unchanged,
non-blocking): installer's loopback-HTTP carve-out in `check_url` (test servers only;
all production URLs HTTPS + SHA-256-pinned), unsigned installers (disclosed).

## F. Dependencies and licensing

All 5 production tools SHA-256-pinned (`--require-pinned` green); Zig 0.14.1 verified
against ziglang index (`554f5378…`). FFmpeg GPLv3: `tools/licenses/FFmpeg-LICENSE.txt`
+ `FFmpeg-README.txt` installed by both flows (Phase 23 fix retained; lock refresh
preserves `pick`). Permissive-tool license texts (PSF/BSD/MIT) still not bundled as
files — low-risk improvement noted, not a barrier.

## G. Testing (2.7.1 tree, pinned venv)

| Suite | Result |
|---|---|
| Python full (`BMD_TEST_BROWSER=1`, discover) | **589 tests OK, 14 skipped** (324 s) |
| JavaScript (`node --test "tests/js/*.test.js"`) | **159/159 pass** |
| Extension static gate | **No findings** |
| Setup.exe `//SELFTEST` | Pass ("2.7.1 … all 2 files match") |
| Brave isolated profile + RC zip | SW registers; popup loads; preview **unchecked** |

No golden fixtures were regenerated. Skips are the suite's standing conditional skips
(14). Environment note: bare system Python without numpy/Playwright diverges (Phase 23
analysis) — the pinned venv is authoritative, as instructed.

## H. Build reproducibility

Two consecutive `--require-pinned` builds → **identical `SHA256SUMS.txt`**. Toolchain:
Zig 0.14.1 (index-verified), Python 3.12 (builder), Node 24 (tests only).

## I. Release artifacts (`evaluations/release/dist-rc/`)

| File | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 316,905 | `2967562eb212bb1f65b9cbde06667b902693866f77030937bfaab903b10b1db3` |
| `BraveMusicDownloader-Setup-offline.exe` | 210,043,901 | `922496f8a759ba21adf1f8931c80800b061e4d029534cdcf0819914f605a359b` |
| `BraveMusicDownloader-extension-2.7.1.zip` | 64,282 | `325a47f8f304c67790b1895c1b603a8c779525b17e4494ac9db55f46af990de5` |
| `Application.zip` | 177,409 | `ba06a454c10fddb56b59a4968b85735bf6578a45d0b5d3ac2603f4cae7c4e385` |
| `Setup.ps1` | 84,392 | `bf74236b481e7b0f2b65ee0dc28ab183f964dda1085d995e340577308222149f` |

Manifest: `evaluations/release/artifact-manifest.json` (updated for 2.7.1).

## J. Git status

HEAD still `9416491…`, branch `main`. Working tree: **171 porcelain entries** —
30 tracked files modified (Phase 20–24 source/tests/docs/CI + version bump +
`tools.lock.json` license pick), rest untracked Phase 12–24 work, research,
`evaluations/release/` evidence + `dist-rc/`. **No commits, pushes, tags, releases,
resets, or cleans were performed.** Excluded-from-commit scaffolding (`rcvenv`,
scratch scripts) has been deleted rather than merely ignored.

## K. Outstanding blockers

- **Critical:** none technical.
- **High:** none.
- **Medium:** clean-VM install/upgrade not re-run (temp-root suites substitute;
  standing disclosed caveat). Global Brave + native-host E2E not run (see below).
- **Low:** permissive-tool license texts not bundled; `check_url` loopback carve-out
  (documented); Phase 23 `../../docs/history/release-2.7.0-rc/RELEASE_NOTES.md`/`../../docs/history/release-2.7.0-rc/KNOWN_ISSUES.md`
  superseded by root docs + this report.
- **User authorization required:** commit, tag `v2.7.1`, push, GitHub release;
  global native-host installation for a final real-Brave E2E; code signing if desired.
- **Scientific (not a software blocker):** 0 human labels; BPM/key accuracy unvalidated;
  Phase 20 span-fix tag churn (BPM 49/200, key 93/200) documented.

## L. Final readiness verdict

**NOT READY — USER AUTHORIZATION REQUIRED**

(Technically ready: 2.7.1 is consistently versioned, all suites pass, artifacts are
reproducible and verified. The only remaining steps — commit, tag, publish, and the
optional global-install E2E — are actions this phase was explicitly not authorized to take.)
