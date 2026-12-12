# BMD Phase 26 — Controlled Git Commit & Repository Finalization

Date: 2026-12-12

## Verdict: COMMIT BLOCKED — TECHNICAL ISSUE

The single authorized local commit was **attempted once and force-blocked by the
Mimosa pre-commit hook** (10 high / 3 medium / 24 low findings, highest = high).
HEAD is unchanged (`9416491…`), nothing was committed/pushed/tagged, and the fully
verified staged set (307 files) remains intact in the index, ready to commit
immediately once the scanner gate is resolved by the repository owner.

## Starting state → final state

- Starting HEAD: `9416491011813db336d66622e8e155b00b4cca99` on `main` — verified
  identical to Phase 25 (171 porcelain entries, 30 tracked-modified, 0 staged).
- Final HEAD: **unchanged** `9416491…`. No commit hash exists for 2.7.1 yet.
- Tags unchanged (latest `v2.7.0`); official remote release remains v2.7.0 (not
  modified, not re-queried for changes this phase — no remote writes of any kind).
- `../../../evaluations/release/dist-rc/` artifacts present and unchanged (Setup.exe SHA-256 still
  `2967562e…10b1db3`, matching the manifest).

## Staging (completed and verified before the blocked commit)

307 files staged via explicit pathspecs (never `git add -A`): 30 tracked-modified +
277 additions (incl. `../../../evaluations/release/PHASE-26-STAGING-MANIFEST.md` itself). Full classified list:
`../../../evaluations/release/PHASE-26-STAGING-MANIFEST.md` (this report is not staged — it
records the commit hash, which does not yet exist). `git diff --cached --check`
clean; forbidden-path sweep (dist-rc, dist-verify, *.exe, *.pyc, rcvenv,
__pycache__, .agents, .mimosa) over staged names: **none**. Remaining unstaged:
only untracked `.agents/` and `.mimosa/` (local tooling, excluded by design).
CRLF→LF normalization warnings on `git add` for evaluation JSON/CSV are the
`.gitattributes eol=lf` policy working as intended.

Pre-commit checks re-run: `test_release.py` 50 OK (9 skipped), extension static
gate clean, version/`SETUP_VER_PATCH`/FFmpeg-pick confirmed in staged diff.
No shipped code changed after the Phase-25 full runs (589 OK / 159 JS), so per §5
the expensive suites were not repeated.

## Why the commit was blocked — per-finding triage (all inspected in code)

| # | Location | Scanner claim | Triage |
|---|---|---|---|
| 1–4 | `tests/js/{background,content,dashboard,popup}.test.js` — `vm.runInContext(SOURCE, context)` | code injection | **By design, test-only.** Node vm sandbox loads the in-tree extension sources under a fake `chrome` — this is the harness mechanism, not shipped code. |
| 5 | `scripts/sigstore_verify.py:59` `fetch(url=open)` | SSRF | **Dev-only lock-refresh tool** (not shipped). URL comes from the pinned `tools.lock.json` python.org entry. Legit hardening candidate (https+host allowlist), zero artifact impact — recommend as follow-up, not a release defect. |
| 6 | `app/installer/payload_container.py:220` `copy_entry` open of `.partial` | path traversal | **False positive.** Destination is caller-built under the installer's staging root; bytes are SHA-256-verified before rename into place. |
| 7 | `app/helper/store.py:84` `PRAGMA user_version={SCHEMA_VERSION}` | SQL injection | **False positive.** `SCHEMA_VERSION = 1` module int constant (store.py:16); no user input reaches it. (PRAGMAs cannot take bound params.) |
| 8 | `app/bridge/NativeLauncher.cs:34` `Process.Start` | command injection | **False positive.** StartInfo paths are computed from the install root in code; no browser/input-controlled command line. This is the native-messaging launcher's purpose. |
| 9–10 | `tests/support.py:44`, `tests/test_launcher_wine.py:46` `open(...)` | path traversal | **Test-only** helpers operating on temp dirs created by the tests themselves. |

No finding describes an exploitable path in shipped code. "Fixing" #1 would mean
rewriting the JS test harness; "fixing" #6/#8 would mean cosmetic churn in audited
installer/launcher code (and invalidating the verified RC hashes) — churn the phase
rules explicitly forbid without a reproducible defect. I therefore did **not**
modify shipped code to appease the scanner, and did not seek a hook bypass.

## Token security (§9)

Token value not printed, not staged, config not modified (no authorization to).
Recommendation (unchanged from Phase 25): move the GitHub MCP token from plaintext
config to an environment variable / credential store and assess rotation. Note the
session constraint for any future config work: credentials only via env/secret
service, never literals in source/tests/examples.

## Confirmations

- Push: **none**. Tag: **none created**. GitHub release: **none**. Global
  native-host installation: **none**. 2.7.0 release: untouched.
- Working tree: 307 files staged and ready; only excluded local dirs remain untracked.

## Recommended next step (Phase 27, user decision)

1. Resolve the Mimosa gate on the owner side (baseline/allowlist the reviewed
   false positives above, or explicitly authorize proceeding past them), then run
   the identical `git commit` — the staged set needs no re-audit.
2. Optionally land the `sigstore_verify.py` host-allowlist hardening first
   (dev-only, no artifact impact).
3. Then the previously planned sequence: tag `v2.7.1`, push, GitHub release with
   `../../../evaluations/release/dist-rc/` attachments.

**Verdict: COMMIT BLOCKED — TECHNICAL ISSUE** (scanner-gate false positives; repo
state itself is exactly as audited and commit-ready).
