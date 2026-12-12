# BMD 2.7.0 RC — Readiness Report (Phase 23)

**Verdict: NOT READY — BLOCKERS REMAIN** (one publication blocker, user-owned; see §6.
All technical gates below pass or are explicitly blocked per the gate table.)

## 1. Source identity

- Source commit (HEAD): `9416491011813db336d66622e8e155b00b4cca99` on `main`
  (`feat(key): integrate HPCP+EDMA key detection with KK fallback`).
- Working-tree state: **dirty by design** — all uncommitted Phase 12–22 work
  (18 tracked modifications + ~141 untracked entries at audit start) plus Phase 23's
  single shipped-code change (`tools.lock.json` FFmpeg license pick) and this
  `evaluations/release/` evidence folder (incl. `rcvenv/` scaffolding to exclude
  from any commit). Nothing was committed, tagged, pushed, or published.
- Version in tree: **2.7.0 everywhere, consistently** (VERSION, extension manifest,
  helper, installer_core, Setup.ps1, setup_version.h/manifest, music_metadata UA,
  CHANGELOG top release, README — builder `check_versions` green at build time).
- **But v2.7.0 is already published** (GitHub 2026-12-09, tag `7f2fcac…`). HEAD is
  10 commits past the 2.7.0 prep commit. This candidate therefore needs a **new
  version number** before publication; see §6.

## 2. Build environment & reproducibility

- Python 3.12.16 (uv-managed CPython) for tooling; RC venv pins numpy 2.5.5 +
  Playwright + Chromium for tests (dev-only).
- Zig 0.14.1 downloaded from ziglang.org; zip SHA-256
  `554f5378…feed2c` verified against the official index before use (`ZIG=` env).
- Build: `python scripts/build_release.py --out evaluations/release/dist-rc --require-pinned` → exit 0.
- **Reproducibility:** a second full build produced a byte-identical `SHA256SUMS.txt`
  (verified pre-license-fix; the post-fix candidate was then rebuilt once and hashed
  in `artifact-manifest.json`).

## 3. Test results (exact commands, this machine)

| Suite | Command (essence) | Result |
|---|---|---|
| Python (full) | `BMD_TEST_BROWSER=1 <venv python> -m unittest discover -s tests -t tests` | **589 tests OK, 14 skipped** (300 s). Earlier system-python run without numpy/Playwright: 573 ran, 1 fail (Phase-14 golden, KK-fallback path without numpy — regenerated diff analysis showed 5 key cases differ only absent numpy; with numpy: 0 differing) + 1 error (Playwright missing, demanded). Both are environment facts, not code failures; golden fixtures were **not** regenerated. |
| JavaScript (full, CI list) | `node --test tests/js/{poller,background,popup,dashboard,content,shared,audio_core_portable,audio_core_worker,audio_preprocess}.test.js` | **159/159 pass** |
| Extension static gate | `python scripts/check_extension.py app/extension` | **No findings** |
| Installer + release (post-license-fix) | discover `test_installer.py`, `test_release.py` | **77 OK; 50 OK (9 skipped)** |
| Installer package | `Setup.exe //SELFTEST`, `//EXTRACT=` | Pass (2 files hash-verified; extract = 2 files) |
| Brave (isolated profile) | Playwright + installed Brave, RC extension zip | SW registers, popup loads, preview checkbox present & unchecked |
| Golden fixtures | Phase-14 regeneration diff (venv) | 64 cases, **0 differing** |

## 4. Release gate

| Category | Required | Phase 23 result |
|---|---|---|
| Repository integrity | Pass | **Pass** — audit recorded; only debris + own scaffolding removed; user work preserved |
| Version consistency | Pass | **Pass internally** (all 2.7.0); **blocked externally** — 2.7.0 already tagged/published (§6) |
| Documentation | Pass | **Pass** — README/CHANGELOG/DEVELOPMENT cover install, build, test, uninstall, limitations, binary-cap correction; RC docs added under `evaluations/release/` |
| Python tests | Pass | **Pass** (589 OK in correct env) |
| JavaScript tests | Pass | **Pass** (159/159) |
| Extension validation | Pass | **Pass** (static gate + Brave/Chromium loads) |
| CI/build reproducibility | Pass | **Pass locally** (pinned build, byte-identical rebuild); CI workflow itself not re-run remotely (no push authorized) — noted |
| Security audit | Pass | **Pass** (`security-audit.md`; one non-blocking observation) |
| Licensing audit | Pass | **Pass after fix** (FFmpeg GPL texts now shipped; in working tree — must be committed) |
| Packaging | Pass | **Pass** (34 payload files, research excluded, dist-rc verified) |
| Installer lifecycle | Pass | **Pass** at suite/temp-root level; clean-VM remains a disclosed manual step |
| Brave/native integration | Pass or explicitly blocked | **Explicitly blocked** — isolated Brave/Chromium verified; global native-host E2E awaits user authorization (`brave-integration-report.md`) |
| Release notes | Pass | **Pass** (`RELEASE_NOTES.md` in `evaluations/release/`; root `RELEASE_NOTES.md` is the old 2.7.0 one — supersede at publish time) |
| Artifact checksums | Pass | **Pass** (`SHA256SUMS.txt` + `artifact-manifest.json`) |

## 5. Generated artifacts (`evaluations/release/dist-rc/`)

| File | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 316,901 | `7906aba76cfa9af331c78f7b78615dd9542973fa4e1c2d5c17595f108485bd67` |
| `BraveMusicDownloader-Setup-offline.exe` | 210,043,885 | `f343c791ab1dd263d0cf72f154493cadfca18adfb5b5be5e79d90b1d63738be4` |
| `BraveMusicDownloader-extension-2.7.0.zip` | 64,281 | `f0410ed427c3d394351ff21673a2f8dfc212724bdf1cecec40ffd08bd66deafd` |
| `Application.zip` | 177,405 | `b0556c5a77b3053223a498978348d3159b87816e09cdf1e3e37e368b299ea08b` |
| `Setup.ps1` | 84,392 | `9ccbfea124c0b9f1e9edcc80c29bcfcd8343d2c98352e621988fc51253d3d9f6` |

Unsigned (`signed: false`). Machine-readable copy: `artifact-manifest.json`.
Note: `dist-check/` (pre-existing) still holds the *old* build — do not publish from it.

## 6. Blockers & exact steps remaining before publication (user-authorized, in order)

1. **Choose the new version** (2.7.1 recommended if framed as "2.7.0 + fixes/preview";
   2.8.0 if framed as a feature release). Update every literal the builder checks
   (`VERSION`, manifest, helper, installer_core, Setup.ps1, setup_version.h,
   setup.manifest, CHANGELOG, README, app/README, music_metadata UA — see
   `build_release.py:check_versions`), move CHANGELOG "Unreleased" under the new
   version, and replace root `RELEASE_NOTES.md` with `../../docs/history/release-2.7.0-rc/RELEASE_NOTES.md`
   (version-adjusted).
2. **Commit** the Phase 20–23 tree **excluding** `evaluations/release/rcvenv/`,
   `_gdiff.py`, `_brave_test.py` if not wanted as evidence, `.release-cache/`,
   `.zig-cache/`, `.mimosa/`, `.agents/` residue. (No commit was made in Phase 23.)
3. Re-run the two suites + `--require-pinned` build at the new version; confirm new hashes.
4. Manual: clean-VM (or throwaway-account) install/upgrade/uninstall; authorized
   Brave + native-host end-to-end pass per `brave-integration-report.md` §manual.
5. Optional but recommended: pin Playwright in CI; glob JS tests in CI; bundle
   permissive tool license texts.
6. Only then, with explicit authorization: tag, push, create the GitHub release with
   the fresh artifacts + `SHA256SUMS.txt`. Do not reuse v2.7.0 links or `dist-check/`.

## 7. Science boundary (unchanged)

Human annotations remain at 0; no accuracy claim is made anywhere in the RC docs.
Detector thresholds/policies were not touched in Phase 23. The Phase 20 span fix and
its expected tag churn (BPM 49/200, key 93/200) are documented in CHANGELOG +
`RELEASE_NOTES.md`. Browser preview stays experimental and off by default; the
Python implementation remains authoritative.
