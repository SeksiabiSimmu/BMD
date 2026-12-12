# BMD Phase 25 — Independent Final Release Audit & Commit Preparation

Date: 2026-12-12 · HEAD `9416491011813db336d66622e8e155b00b4cca99` · branch `main`
Target: **2.7.1**. No `git add`, commit, push, tag, release, or global native-host
installation was performed. One minimal corrective change: `.gitignore` (+2 lines).

## A. Executive summary

Independently re-verified (not taken on trust from Phases 23–24): **2.7.1 is
consistent everywhere, all suites pass in the pinned environment, artifacts hash-match
the manifest and rebuild byte-identically, FFmpeg GPL texts ship, and the working tree
contains no secrets, local paths, conflict markers, or unexplained files.** Serena is
restored and functional (see §C). The exact proposed commit boundary is in §L with a
ready-to-approve commit message in §M. Remaining items are authorization steps and
long-standing disclosed limitations only.

## B. Repository baseline

- HEAD `9416491…` (`feat(key): integrate HPCP+EDMA key detection with KK fallback`), branch `main`.
- Initial status: **171 porcelain entries** = 30 tracked-modified + 141 untracked lines
  (collapsed dirs). Tracked diff: 30 files, +1,869/−191 before the §D gitignore fix.
- Untracked inventory (127 files under `evaluations/`, 66 under `tests/fixtures/`,
  plus reports/scripts/tests below). Total files inspected this phase: full tracked
  diff (30 files), all 141 untracked entries classified, shipped source (~11k lines),
  all release docs, `dist-rc/` contents.

## C. Serena MCP

- Initial state: ZCode session reported negotiation failure (server tools not exposed).
- Diagnosis: Serena 2.1.0 process **is running**; `POST /mcp` initialize succeeds
  (session id issued, protocol 2025-03-26); logs under `~/.serena/logs/` present;
  project config at `.serena/project.yml` intact. No reinstall/reset performed.
- Restoration: driven directly over MCP (`initial_instructions`, `serena_repl`).
  Verified working: project auto-activated, `lsp.get_symbols_overview` on
  `scripts/build_release.py` returned correct symbols, and
  `lsp.find_referencing_symbols("check_versions", …)` returned the real call site
  (`main`, line 429). Language servers (Python etc.) respond.
- Final status: **functional via direct MCP session**; the ZCode harness session still
  does not surface Serena tools (harness-side, not a Serena fault). Nothing to fix in-repo.

## D. Git forensic audit

- `git diff --check`: **clean**. Conflict-marker sweep: **none**. Line endings governed
  by `.gitattributes` (`eol=lf`, png/ico binary) — consistent with the builder's LF gate.
- **Secret sweep** (repo files: app/scripts/tests/docs/configs): **no credentials found**
  (no PATs/AWS keys/private keys/bearer tokens in any candidate file). *Hygiene note
  (outside repo, not reproduced here):* the local ZCode MCP config stores a GitHub token
  in plaintext — recommend the maintainer move it to an env var/credential store and
  consider rotation; it is not part of this repository and was not modified.
- **Local paths:** no `C:\Users\Simon` strings in the tracked diff. Tracked binaries are
  only the 3 extension icons + `setup.ico`. Only untracked file >2 MB is the offline
  installer inside `dist-rc/` (210 MB, release attachment — never commit).
- **Scaffolding check:** `rcvenv/`, `_gdiff.py`, `_brave_test.py` confirmed absent and
  not reintroduced (test venv lived in `%TEMP%` this phase). `.agents/`, `.mimosa/`,
  `.serena/` are local tooling dirs — exclude (`.serena/` already ignored).
- **Corrective change (only one):** `.gitignore` += `evaluations/release/dist-rc/` and
  `evaluations/release/dist-verify/` so release binaries can never be staged accidentally.
- Per-file tracked-change review (30 files): all belong to Phase 20–23 work or the
  2.7.1 transition (version literals, Phase-20 cap fix, preview popup, HPCP key path,
  metadata/filename work, installer updates, CI pin+glob, tests, docs). Every shipped
  change is covered by the green suites (§J). No unexpected renames.

## E. Version audit (independent re-check)

Verified 2.7.1 in: `VERSION`, `app/extension/manifest.json`, `helper.py` (docstring +
`VERSION`), `native_host.py`, `music_metadata.py` UA, `installer_core.py` (docstring +
`VERSION`), `Setup.ps1` (`$script:Version`), `app/Uninstall.ps1`, `setup.manifest`
(2.7.1.0), `setup_version.h` (**text + `SETUP_VER_PATCH 1`** — the Phase-24 gate catch
confirmed correct now), `app/README.md`, root README tree-version line, CHANGELOG
(`## 2.7.1` first), RELEASE_NOTES. PE version verified by the builder on rebuild
(`release.json` version 2.7.1, file/product tuples pass `test_release.py`).
Historical `## 2.7.0` changelog and live v2.7.0 download links intact. Upgrade
2.7.0→2.7.1 exercised by installer suites; version-mismatch rejection logic covered.

## F. Code review

Shipped surface re-read: Python helper/installer/store/audio_core, extension
(background SW, popup incl. preview gating, content, dashboard, poller), native host,
launcher C. Findings: **no new defects**; prior Phase-23 conclusions hold (MV3 minimal
permissions, allowlisted HTTPS fetching, pinned `allowed_origins`, transactional
per-user install, owned-paths-only uninstall, preview default-off + labelled + no write
path). Deferred (documented, non-blocking): `check_url` loopback carve-out (test-only,
hash pins dominate), permissive-tool license texts not bundled as files, CI Zig
download unpinned-by-hash (version-pinned URL; build-tool only).

## G. Scientific validation

Human annotations: **0**. Golden/synthetic parity (Phase-14 fixtures reproduced
byte-for-byte in venv) is **not** accuracy evidence and is not claimed as such anywhere
in user docs. Phase-20 span fix churn (BPM 49/200, key 93/200) documented in
CHANGELOG/release notes. NumPy-absent fallback (KK) path diverges from HPCP path —
documented Phase 23; production always ships numpy. Future plan (unchanged, on record
in `evaluations/phase22/`): human-annotated diverse-genre dataset across BPM ranges,
half/double-time and key-ambiguity cases, confidence calibration, pre-registered scoring.

## H. Security and licensing

Re-verified §E/§F of Phase 24 against code: HTTPS-only + hash-pinned downloads,
allowlisted metadata hosts, subprocess args never spliced with URLs (env-carried),
zip-slip-safe extraction, per-user install, no admin. FFmpeg GPLv3:
`tools.lock.json` pick installs `tools/licenses/FFmpeg-LICENSE.txt` +
`FFmpeg-README.txt` in both flows (confirmed inside RC `Application.zip`'s lock copy;
installer suites assert `provides` exist post-install); refresh preserves picks.
Other tools: Python PSF, numpy BSD-3, yt-dlp Unlicense, Deno MIT — permissive;
bundling their texts is a low-priority completeness improvement, not a distribution
barrier. BMD remains MIT; installers remain honestly unsigned.

## I. Build and artifact verification (independent)

Recomputed SHA-256 of all five `dist-rc/` artifacts — **all match
`artifact-manifest.json` exactly**. `release.json`: version 2.7.1, signed=false,
34 payload files, 19 extension files, Zig 0.14.1. Fresh rebuild to a separate folder
(`dist-verify`, since removed) → **byte-identical `SHA256SUMS.txt`**.
`Setup.exe //SELFTEST` passes on 2.7.1. Payload: research modules excluded, LICENSE
present, no tests/evaluations/dev files.

## J. Test results (pinned env in %TEMP%: numpy 2.5.5, playwright 1.66.0)

| Suite | Result |
|---|---|
| Python full discover (`BMD_TEST_BROWSER=1`) | **589 ran, OK (14 skipped)** |
| JavaScript `node --test "tests/js/*.test.js"` | **159/159 pass** |
| Extension static gate | **No findings** |
| Installer/release (inside Python suite) | OK (incl. FFmpeg license `provides`) |
| Fresh rebuild + SELFTEST | Identical hashes; self-test pass |

Skips = the standing 14 conditional skips. No failures. (Bare system Python lacks
numpy/Playwright — known environmental divergence, not used as evidence.)

## K. Clean VM and Brave integration

- **Brave (isolated profile, real Brave, RC zip):** popup loads ("Brave Music
  Downloader"), service worker registered, preview checkbox present + **unchecked**.
  Mimosa's path-traversal note on the throwaway test script is a false positive
  (fixed repo path, own RC zip → fresh temp dir); script lives in %TEMP%, not the repo.
- **Not performed:** global native-host E2E (not authorized), clean-VM
  install/upgrade/uninstall (no disposable VM available this session — standing
  disclosed caveat since 2.6.1; temp-root suite installs substitute). Firefox
  full-pipeline key parity and Safari remain open (Phase-22 gate-3 items).

## L. Proposed Git staging manifest

**Production source** (include): all 30 tracked-modified files (`.github/workflows/ci.yml`,
`.gitignore` incl. Phase-25 lines, `ARCHITECTURE.md`, `BPM_KEY_AUDIT.md`, `CHANGELOG.md`,
`DEVELOPMENT.md`, `README.md`, `RELEASE_NOTES.md`, `Setup.ps1`, `VERSION`,
`app/README.md`, `app/Uninstall.ps1`, `app/extension/manifest.json`, `app/extension/popup.html`,
`app/extension/popup.js`, `app/extension/audio/` (4 modules), `app/helper/audio_core.py`,
`app/helper/helper.py`, `app/helper/key_experiment.py`, `app/helper/music_metadata.py`,
`app/helper/native_host.py`, `app/helper/bpm_experiment.py` (research-only but tracked
source-tree module, builder-excluded from payload), `app/installer/installer_core.py`,
`app/installer/launcher/setup.manifest`, `app/installer/launcher/setup_version.h`,
`scripts/build_release.py`, `tools.lock.json` ) — the shipped 2.7.1 product.

**Tests** (include): `tests/test_app.py`, `tests/test_browser.py`, `tests/test_installer.py`,
`tests/test_manage.py` (unchanged), `tests/test_release.py` (unchanged),
`tests/ps/Test-Setup.ps1`, `tests/js/background.test.js` + untracked
`tests/test_phase12…22.py`, `test_stage8…11.py`, `test_agreement_pins.py`,
`test_bpm_e1_candidate.py`, `test_music_metadata_pure.py`, `test_paths_overrides.py`,
`tests/stage5…11_*.py`, `tests/js/{audio_core_portable,audio_core_worker,audio_preprocess}.test.js`
+ their support modules, `tests/fixtures/` (golden parity fixtures — required by tests).

**Documentation** (include): tracked docs above + untracked `BMD_PHASE12…22_REPORT.md`,
`BMD_STAGE5…11_REPORT.md`, `BMD_STAGE9-10_COMBINED_REPORT.md`, `BMD_DETECTION_ERROR_ANALYSIS.md`,
`DETECTION-STAGE-6.md`, `DETECTION-STAGE-7.md`, `ENGINEERING-INTELLIGENCE-*.md`, `ruff.toml`,
`.gitleaks.toml`, `evaluations/release/` reports+manifests (this file included).

**Build and CI** (include): in tracked list above (`ci.yml`, `build_release.py`,
`tools.lock.json`) + untracked `scripts/phase15…22_*.py`, `scripts/*parity*.{py,js}`,
`scripts/make_phase14_golden.py` (research tooling, keeps history reproducible), `DEVELOPMENT.md`.

**Licensing** (include): `LICENSE` (unchanged), `tools.lock.json` FFmpeg picks,
`SECURITY.md`/`CONTRIBUTING.md` (unchanged).

**Research/evaluation** (include — legitimate evidence base; ~127 files, largest
single files well under 1 MB except none): `evaluations/stage5…9/*.json|csv`,
`evaluations/phase16/…phase22/`, `evaluations/*parity*.json`, `evaluations/annotation_campaign/`,
`evaluations/STAGE*_*.md`. Builder excludes all of it from the payload; committing it
preserves the audit trail prior releases kept (cf. tracked GiantSteps results).

**Release artifacts** (EXCLUDE from Git): `evaluations/release/dist-rc/` (210 MB offline
exe etc. — GitHub release attachments; now gitignored), `dist-check/` (stale, ignored),
`.release-cache/` binaries (ignored), any `*.exe`/`*.zip` at root (ignored).

**Exclusions** (local only): `.agents/`, `.mimosa/`, `.serena/`, `.zig-cache/`,
`__pycache__/`, `*.pyc`, `.ruff_cache/`, scratch `%TEMP%` venv/scripts (outside repo).

## M. Proposed commit message

```
release: BMD 2.7.1 — Phase 20 span fix, browser preview, hardening

Ship the post-2.7.0 work as 2.7.1: derived binary-capture cap so analysis
hears the documented opening span, opt-in browser tempo/key preview
(off by default, never writes tags), HPCP+EDMA key detection with KK
fallback, clean filenames and wider embedded metadata. Bump every version
literal to 2.7.1 (incl. SETUP_VER_PATCH), ship FFmpeg GPLv3 license texts
with the tools, pin Playwright and glob JS suites in CI, ignore release
artifact folders. Detector thresholds unchanged; BPM/key accuracy remains
not human-validated (0 labels) — see RELEASE_NOTES.md. Tests: Python 589
OK (14 skipped), JS 159/159, reproducible pinned build (Phase 25 audit).
```

## N. Outstanding blockers

- **Critical/High:** none.
- **Medium:** clean-VM install/upgrade unperformed (disclosed); global Brave+native
  E2E unperformed (needs authorization).
- **Low:** permissive-tool license texts not bundled; `check_url` loopback carve-out;
  ZCode local config stores GitHub token in plaintext (outside repo — maintainer hygiene).
- **User authorization required:** commit with §L boundary, tag `v2.7.1`, push, GitHub
  release with `dist-rc` attachments; optional code signing.

## O. Final readiness verdict

**READY FOR FINAL USER APPROVAL**

Technical integrity is independently established. The next action is yours: approve the
§L staging boundary and §M message, and the commit/tag/publish steps can proceed.
