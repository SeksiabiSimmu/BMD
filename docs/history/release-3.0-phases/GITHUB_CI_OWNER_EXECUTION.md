# GitHub CI Owner Execution — RC-02

Status: **EXTERNAL ACTION REQUIRED**. This package specifies exactly what
the owner must do; nothing here authorizes the agent to commit or push.

## Current state

- Branch `main` @ `c98543593330ee6c10c07af0f5d873c685034cc9` (committed),
  plus the uncommitted Phase 2–5 tree (51 modified + untracked files
  including `docs/release/*`, `requirements-dev.txt`, `.github/dependabot.yml`,
  `THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`). **There is no commit
  containing the candidate yet** — CI cannot run on it until the owner
  commits and pushes.
- Last CI run on GitHub: run **48948447982** at `c985435` (2026-12-12) —
  `fast` success, `standard` failure at the FFmpeg step (the since-fixed
  same-step PATH bug), `full` skipped. That run is **not** evidence for or
  against the candidate tree. CodeQL ("Push on main") and the AI security
  scan succeeded at the same sha, confirming default-setup CodeQL exists.

## Required workflows and checks (`.github/workflows/ci.yml`)

Triggers: push to `main`, pull requests, manual dispatch. Jobs:

| Job | Runs when | Content |
|---|---|---|
| `fast` | every trigger | 26 pure/synthetic Python modules (strict), doc-link + import-cycle gates, **Ruff blocking** |
| `standard` | every trigger | locked FFmpeg acquisition, release gates `--gate-only --require-pinned`, `test_app/test_installer/test_setup_flow/test_manage/test_metadata_embed`, JS glob suites, extension gate |
| `full` | push/dispatch only (`needs: [fast, standard]`, never on PRs) | Playwright Chromium, `test_browser/test_setup_ps/test_launcher_native/test_launcher_wine/test_release`, full online build to `dist-check` |
| `security` | every trigger | hash-pinned gitleaks 8.30.1 full-history scan (blocking), pip-audit advisory (`continue-on-error`) |

Toolchain pins: Python 3.12.10 exact, Node 24.24.0 exact, Zig 0.14.1
hash-verified, actions SHA-pinned, `permissions: contents: read`.
Dev dependencies come from `requirements-dev.txt` (Dependabot proposes bumps
as PRs; merge is a human decision).

## Owner steps

1. Review/commit the Phase 2–5 tree on `main` (or a release branch if
   preferred — note `full` only runs on push to main/dispatch, so a PR-only
   flow would never exercise it; push to `main` or use workflow_dispatch).
2. Push. Watch the `CI` workflow for the new sha: require **fast, standard,
   full, security all green** (pip-audit step is advisory by design;
   everything else must pass).
3. Confirm CodeQL default-setup run ("Push on main") also completes for the
   new sha.
4. Preserve evidence: run URLs, conclusions per job, and any failure logs;
   attach to the release record. If a job fails, do not re-run blindly —
   read the failed step log first (historical lesson: the FFmpeg step
   failure was a script bug, not infrastructure).
5. Only then may RC-02 be marked closed (with the run links + date).

## What green CI will and will not prove

Green proves the candidate commit passes the same suites/gates locally
verified in Phases 2–5 on a clean `windows-latest` runner. It does not prove
clean-VM installer behavior (RC-01), legal sufficiency (RC-05), or signing
(RC-06). A local pass was never claimed as CI success in either direction.
