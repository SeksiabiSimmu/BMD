# BMD 3.0 — Technical Debt Register

Severity: **H** blocks 3.0 claims/release · **M** should fix in 3.0 · **L** opportunistic. "Evidence" = audit-verified location.

| ID | Sev | Debt | Evidence | 3.0 action |
|---|---|---|---|---|
| TD-01 | H | Job-Object kill semantics untested at runtime (only source-text flush asserts + compile/hostcheck) | `NativeLauncher.cs:25-46`; `test_release.py:769-776` | Runtime test: kill launcher with live child tree, assert reaped. Gate for any bridge change |
| TD-02 | H | Browser-preview flow (`popup.js:331-392`) has zero JS-suite coverage; harness stubs omit Worker/OfflineAudioContext IDs so popup tests prove nothing about it | Extension audit §10.1; static pin only (`test_phase21.py:62-65`) | Add DOM-shim + fake Worker/decode tests, or formally keep preview untested-labelled until G-04 |
| TD-03 | M | `status` NM method whitelisted both sides, never called — dead surface kept alive only by parity test | `background.js:16`, `native_host.py:31` | Wire it (panel single-job view) or delete from both lists in one change |
| TD-04 | M | Sequential NM dispatch → cancel latency RC-07 (accepted risk at 2.7.2) | `native_host.run()` loop; register RC-07 | Threaded/priority dispatch (G-03) with ordering tests |
| TD-05 | M | Audio modules tested via `tests/js/` copies, not shipped paths; portable file not hardlinked — silent divergence possible | Extension audit §3/§10.3; guard = Python hash test only | Single-source: tests import shipped files (G-05) |
| TD-06 | M | `MAX_HISTORY=5000` cap has no boundary test; `status/preview/clear/retry-while-stopping` dispatch paths covered only indirectly | Host audit §11 | Boundary + dispatch tests in 3.0 test plan |
| TD-07 | M | `check_extension.py` blind spots: JS syntax, `importScripts`, Worker target, commands semantics, audio files unchecked despite docstring claims | `check_extension.py:13` vs `:126-127` | Extend checker (G-14); fix docstring to match checks |
| TD-08 | M | Checker/manifest pinning is exact-set but brittle by design — any 3.0 permission (e.g. `sidePanel`) requires coordinated checker+manifest+release-gate change | `check_extension.py:31-38`, `build_release.py:69` | Plan G-01 as one atomic change across all three |
| TD-09 | L | Content-script URL validity duplicates `common.js videoUrl()` logic (narrower `/watch`+`v` or `/shorts/` check) | `content.js:32-38` vs `common.js:74-78` | Acceptable isolation; add cross-ref comment + shared test vectors |
| TD-10 | L | Per-request SW keep-alive intervals (N concurrent ⇒ N intervals) | `background.js:148` | Single shared intervalref-counted in 3.0 SW rewrite |
| TD-11 | L | `helper.py:3` / `requirements-dev.txt` comments claim stdlib-only shipped helper, but NumPy 2.5.5 wheel *is* shipped pinned (~42 MB installed) | `tools.lock.json:17` vs comments | Fix comments; make NumPy-drop an explicit measured decision (halves key accuracy) |
| TD-12 | L | Version literals coupled across 10+ files (enforced, but every bump is manual) | `build_release.check_versions` | Keep enforcement; generate, don't hand-edit, at bump time |
| TD-13 | M | pip dev-deps pinned by version only, no hashes; transitives + Playwright browser unhashed in CI; pip-audit advisory | `requirements-dev.txt`, `ci.yml:44,96,165,210` | Hash-pin (`--hash` or lockfile tool) for CI; keep advisory audit visible |
| TD-14 | M | In-tree `dist/` holds stale 2.7.1 artifacts beside 2.7.2 sources — footgun if shipped | `dist/release.json:2`; register warning `:210` | Clean/rebuild policy: release gate already rejects dirty trees; purge stale dist from tree or `.gitignore` + document |
| TD-15 | L | `installer_busy` 4 h pid window: pid-reuse false-positive risk, only indirectly tested | `native_host.py:328-345` | Direct unit tests with fake pid/mtime (with TD-06 batch) |
| TD-16 | L | WAV ID3 covers many DAWs' blind spot (accepted format limit, documented) | `ARCHITECTURE.md:70-71` | UX: recommend FLAC in format picker helper text; no code fix possible |

**Not debt (verified strengths, don't churn):** bmdfs boundary + test depth; store migration/quarantine design; NM framing/error taxonomy; payload container Python↔C symmetry; whitelist parity test; deterministic release build.
