# BMD 3.0 — Test Coverage Assessment

## Estate (counted this audit)

- **Python:** 642 `def test` methods across 36 `tests/test_*.py` modules (+ harnesses `stage5–11`, `audit_bpm_key.py` generators). Golden corpus: 64 cases, ~18.4 MB wav fixtures (`tests/fixtures/golden/`).
- **JavaScript:** 181 `test(` across 9 suites (`tests/js/`): background 35, popup 38, dashboard 35, content 27, shared 16, poller 6, audio portable 10, worker 7, preprocess 7. DOM-shim + `vm` contexts load real sources.
- **Native/PowerShell:** `tests/test_launcher_native.py` (+Wine lane), `tests/ps/Test-Setup.ps1`, `tests/native/test_launcher_core.c`.
- **Static gates:** Ruff, `check_doc_links.py`, `check_import_cycles.py`, `check_extension.py`, version/identity/lock checks in `build_release.py`, `release_gate.py` artifact allowlist.

## CI tiers (`.github/workflows/ci.yml`)

| Tier | When | Contents |
|---|---|---|
| fast | every push/PR, 15 min | 26 pure/synthetic modules + doc-link/import-cycle checks + blocking Ruff |
| standard | every push/PR (parallel), 30 min | hash-verified FFmpeg, `--gate-only --require-pinned`, `test_app/test_installer/test_setup_flow/test_manage/test_metadata_embed`, JS suites, extension gate |
| full | push-to-main/dispatch only (`needs` fast+standard), 45 min | + Zig hash-check, Playwright Chromium, browser E2E, PS harness, launcher tests, full online build |
| security | every push/PR (independent), 10 min | blocking Gitleaks (full history, no persisted creds); pip-audit advisory |

Module lists are explicit — a new suite must join exactly one tier or it silently never runs in CI (documented in the workflow header; enforce in 3.0 PR template).

## Coverage by subsystem (strong → weak)

- **Strong:** store migrations/corruption/paging (`test_app.py` ~20 tests on this alone); NM framing/dispatch errors; bmdfs boundary (direct suite in `test_installer.py:38-115`); SW retry/backoff/sender gates; installer journal/rollback at engine level (temp-root + FakeRegistry); metadata embed read-back; BPM/key synthetic + golden parity (Python↔JS decision-identical on identical PCM, 200/200 lab benchmark).
- **Known gaps (debt IDs):** TD-01 Job-Object runtime kill; TD-02 browser-preview flow + real Worker entry; TD-05 tests exercise `tests/js/` audio copies, not shipped paths (portable file not hardlinked; sole guard a Python hash test); kernel file only indirectly covered; TD-06 `MAX_HISTORY` boundary + several dispatch paths only indirect; TD-15 `installer_busy` pid window.
- **Evidence gaps (not code tests):** real-Brave SW-idle path, clean-VM install (RC-01), human BPM/key labels (0), Safari/Firefox preview parity partial (Chromium 24/30, Firefox 28/30 downstream agreement on harness subset; Safari untested).

## Local verification performed for this audit (honest results)

- `test_quality_gates + test_paths_overrides`: **10/10 OK** (0.9 s).
- Full fast tier (26 modules, local uv Python 3.12.16 — *not* the pinned 3.12.10 CI interpreter): **226 tests ran in 152 s — FAILED (failures=1, skipped=6)**. The single failure is a golden-document assertion (`assertEqual(doc, committed)`) differing on case `key-ext-ambiguous-C-Am` (expected `key: None`, got a keyed result) — consistent with an environment-sensitive golden (local NumPy/interpreter ≠ pinned CI stack) rather than a shipped-code change, but **not proven** by this audit. Action: re-run the fast tier in the pinned environment before trusting either result; if it reproduces there, file as a golden-drift bug against the HPCP gate. (The command's shell exit code was masked by a pipe to `tail`; the unittest verdict above is from its own output.)

## 3.0 test plan requirements

1. Every new module joins exactly one CI tier (fast by default); Tier 0 = fast + JS must stay < ~5 min.
2. Audio tests import shipped paths only (TD-05); preview flow gets fake-Worker/decode coverage (TD-02) before G-04 promotion.
3. Runtime Job-Object reaping test (TD-01); real-Brave SW-kill contract test (G-02); clean-VM execution is a release gate, not a test (G-08).
4. No accuracy claim without frozen fixture-set version + human-label status cited (existing discipline in `BPM_KEY_AUDIT.md` — keep).
