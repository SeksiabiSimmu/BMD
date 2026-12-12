# BMD Phase 23 — Initial Repository Audit (preservation record)

Date: 2026-12-12 · Repository: `BMD-main-final` · Auditor: Phase 23 RC engineering (no commits/pushes/tagging performed)

## HEAD and branch

- HEAD: `9416491011813db336d66622e8e155b00b4cca99` (`feat(key): integrate HPCP+EDMA key detection with KK fallback`)
- Branch: `main` · Remote: `https://github.com/SeksiabiSimmu/BMD.git` (read-only inspection via GitHub MCP; no remote changes)

## Published release history (verified, GitHub MCP + local tags)

| Version | Tag | Published |
|---|---|---|
| v2.5.0 | local tag present | — |
| v2.6.0 | local tag present | — |
| v2.6.1 | local tag present (`55834ad…`) | previously published release |
| **v2.7.0** | local tag `7f2fcac…` | **2026-12-09T08:47:13Z, non-prerelease, assets attached** (GitHub release id 474894580) |

**Critical scoping fact:** BMD 2.7.0 is already published. HEAD is 5 commits past the
2.7.0 release-prep commit `d67ce4c` (`94…` is 10 commits past `d67ce4c`, 5 past `e6d19c8`),
and the working tree carries all uncommitted Stage 6–22 / Phase 12–22 work on top.
A new publication therefore **cannot reuse version 2.7.0 or tag `v2.7.0`**; the user must
choose the next version (recommendation: 2.7.1, or 2.8.0 given the binary-cap behaviour
change + new browser preview surface) before any commit/tag/publish step. No version
literals were changed during this phase (see version verification).

## Working-tree state at audit start (preserved, not cleaned)

- 18 tracked files modified (1,760 insertions / 64 deletions): `.github/workflows/ci.yml`,
  `.gitignore`, `ARCHITECTURE.md`, `BPM_KEY_AUDIT.md`, `CHANGELOG.md`, `DEVELOPMENT.md`,
  `Setup.ps1`, `app/extension/popup.{html,js}`, `app/helper/{audio_core,helper,key_experiment,native_host}.py`,
  `app/installer/installer_core.py`, `scripts/build_release.py`, `tests/ps/Test-Setup.ps1`,
  `tests/test_{app,installer}.py`.
- ~141 untracked entries (159 total `git status --porcelain` lines): Stage 5–11 and
  Phase 12–22 reports, `evaluations/phase16–22/` + stage datasets, research scripts
  (`scripts/phase15_*`, `phase16_*`, …, `phase22_*`), new JS audio modules
  (`app/extension/audio/`, `tests/js/audio_core_*`, `audio_preprocess*`, `ffmpeg_resample_kernel*`),
  stage/phase tests (`tests/test_phase12…22.py`, `test_stage8…11.py`, …), `tests/fixtures/`,
  `ruff.toml`, `.gitleaks.toml`, `.agents/`, `.mimosa/`.
- Nothing was deleted except regenerable build debris that the release builder itself
  refuses (`app/helper/__pycache__`, `app/installer/__pycache__`,
  `app/installer/launcher/.cache`) and this phase's own scratch files. No research
  artifacts were removed.

## Phase 23 changes made (complete list)

1. `tools.lock.json` — FFmpeg `pick`/`provides` now also install
   `tools/licenses/FFmpeg-LICENSE.txt` and `tools/licenses/FFmpeg-README.txt`
   (GPLv3 compliance; see `licensing-audit.md`). Installer/release tests re-run green.
2. Everything under `evaluations/release/` (these audit/RC documents + `dist-rc/` artifacts).
3. Temporary RC venv at `evaluations/release/rcvenv/` and Zig download outside the repo
   (`%TEMP%/bmdrc`, SHA-256 verified against ziglang.org index). Remove before commit.

No commits, pushes, tags, GitHub releases, global native-host installs, or registry
changes were made.

## Differences: published v2.7.0 → current tree (what an RC would ship beyond 2.7.0)

Committed (HEAD vs tag `v2.7.0`, 18 files, +1,720/−99): HPCP+EDMA key detection with KK
fallback (`key_experiment.py` promoted into the production key path), wider embedded
metadata + artwork hardening, clean download filenames, GiantSteps key benchmark artifacts.

Uncommitted (the RC delta): Phase 20 binary-capture-cap correction (analysis now hears the
intended opening span — the single largest user-visible behaviour change), opt-in
browser-native tempo/key preview in the popup (off by default, never writes tags),
Phase 14–22 golden/parity/browser test suites, installer-core and popup updates,
CHANGELOG "Unreleased" entries. Full detail in `RELEASE_NOTES.md`.

## Existing release machinery inspected

- `scripts/build_release.py` — builds online + offline installers (Zig launcher +
  payload container), extension zip, `SHA256SUMS.txt`, `release.json`; refuses research
  modules (`beat_tracker.py`, `timbre.py`, `key_experiment.py`, `bpm_experiment.py` —
  note: `key_experiment.py` is now also the production HPCP implementation source;
  it is excluded from the payload and its production copy rides inside `audio_core.py`),
  binaries, `__pycache__`, CRLF payloads, stale phrases; `--require-pinned` gate.
- `.github/workflows/ci.yml` — windows-latest, Python 3.12, Node 24, FFmpeg via choco,
  Zig 0.14.1 download, binary-icon restore, Playwright Chromium, Python suite,
  explicit JS suite list, extension static gate, `--online-only --require-pinned` build.
  **Gap:** the JS step enumerates test files explicitly and does not name
  `tests/js/ffmpeg_resample_kernel.js` coverage beyond transitive import, and CI installs
  `playwright` unpinned (dev-only; production deps remain pinned in `tools.lock.json`).
- `tools.lock.json` — all 5 tools SHA-256 pinned with cross-check evidence (2026-11-27).
- `scripts/check_extension.py` — static extension gate (passes, see readiness report).

## Component classification

- **Production:** `app/extension/` (incl. `audio/` preview modules), `app/helper/`
  (`helper`, `audio_core`, `music_metadata`, `native_host`, `paths`, `store`, `bmdfs`),
  `app/installer/`, `app/bridge/NativeLauncher.cs`, `Setup.ps1`, `app/Uninstall.ps1`.
- **Experimental:** browser preview (`popup.js` §Phase 20; checkbox unchecked by default,
  labelled, no tag writes — test-pinned).
- **Research/evaluation (not shipped):** `evaluations/`, `BMD_*_REPORT.md`,
  `DETECTION-STAGE-*.md`, `scripts/phase*`, `scripts/*parity*`, stage tests,
  `app/helper/{beat_tracker,timbre,bpm_experiment}.py` (builder-excluded).

## Audit conclusion

The tree is a coherent post-2.7.0 snapshot whose only publication blocker at audit
start was version identity (2.7.0 already tagged/published) plus the FFmpeg license-text
omission found in §5 (fixed during this phase). All user work is preserved.
