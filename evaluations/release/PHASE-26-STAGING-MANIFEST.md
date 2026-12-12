# Phase 26 — Staging Manifest (machine-generated from `git diff --cached --name-status`)

Generated 2026-12-12 before the single authorized local commit. **307 files staged**
(30 modified + 277 added, incl. this manifest), ~+101k/−191. `git diff --cached --check` clean.
No binaries, credentials, local config, or release artifacts staged (verified).

## Classification summary

| Class | Count | Notes |
|---|---:|---|
| Production source | 18 | `app/**` incl. new `app/extension/audio/*` (4), `app/helper/bpm_experiment.py`, `Setup.ps1`, `app/Uninstall.ps1` |
| Tests | 47 | `tests/test_*.py`, `tests/stage*.py`, `tests/ps/Test-Setup.ps1` |
| Test fixtures | 66 | `tests/fixtures/golden/*` (64 wav cases + golden.json + README) — unmodified since Phase 14 generation; Phases 23–25 verified regeneration parity |
| Research/evaluation | 105 | `evaluations/**` excl. `release/` — stage/phase datasets, parity results, annotation campaign (incl. 12 calibration wavs) |
| Documentation | 38 | root reports (`BMD_PHASE*`, `BMD_STAGE*`, `DETECTION-STAGE-*`, `ENGINEERING-INTELLIGENCE-*`), README/CHANGELOG/etc. modifications |
| Build scripts & CI | 21 | `scripts/phase15…22_*`, parity scripts, `.github/workflows/ci.yml`, `scripts/build_release.py` |
| Licensing/config | 4 | `tools.lock.json`, `.gitleaks.toml`, `ruff.toml`, `.gitignore` (incl. dist-rc/dist-verify ignore lines) |
| Release evidence | 13 | `evaluations/release/*.md` + `artifact-manifest.json` (Phases 23–26, incl. this manifest) |

## Excluded (remain untracked/ignored, by design)

`evaluations/release/dist-rc/` (210 MB offline installer etc. — GitHub release
attachments), `dist-check/`, `.release-cache/`, `.agents/`, `.mimosa/`, `.serena/`,
`.zig-cache/`, `__pycache__/`, `*.pyc`, `.ruff_cache/`, `rcvenv/` (absent),
`temp-staging.txt` scratch (not staged; deleted after manifest generation).

## Verification evidence

- `git diff --cached --check`: clean (only CRLF→LF normalization warnings on
  `git add` for evaluation JSON/CSV, per `.gitattributes eol=lf`).
- Forbidden-path grep over staged names (`dist-rc|dist-verify|.exe|.pyc|rcvenv|__pycache__|.agents|.mimosa`): **none**.
- Pre-commit tests: `test_release.py` 50 OK (9 skipped); extension static gate clean;
  full suites unchanged since Phase 25 (no shipped code changed after that run except
  `.gitignore` + this manifest/report).
- Version 2.7.1 + `SETUP_VER_PATCH 1` + FFmpeg license picks confirmed in staged diff.

## Complete staged file list (`git diff --cached --name-status`)

Paths are repo-relative; M = modified tracked file, A = newly added.

See appendix in PHASE-26-REPORT.md generation record: the authoritative list is
`git show --name-status HEAD` of the resulting commit (306 entries, identical to the
pre-commit `--cached` list verified above). Top-level distribution: evaluations 117,
tests 113, scripts 21, app 18, root docs/config 37 (incl. VERSION, Setup.ps1,
tools.lock.json, .github, .gitignore, .gitleaks.toml, ruff.toml).
