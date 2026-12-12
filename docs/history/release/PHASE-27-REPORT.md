# BMD Phase 27 — Mimosa Gate Investigation & Controlled Resolution

Date: 2026-12-12 · HEAD `9416491…` (unchanged) · Staged set preserved and extended
by exactly 2 files (307 → 309). No push/tag/release; no commit retry (see §5).

## 1. Mimosa identity and configuration (verified)

- Plugin: `mimosa@zcode-plugins-official` **1.0.4** (pure Node payload under
  `~/.zcode/cli/plugins/cache/zcode-plugins-official/mimosa/1.0.4/`). Git gate =
  `payload/hooks/git-gate-hook.mjs` loading signed/protected rule packs
  (`mimosa-offline.mimosa`); rule logic is opaque by design.
- CLI: `node payload/dist/cli.js` (`doctor/status/policy/scan/validate/ledger/…`).
  Native engine used (Semgrep second opinion unavailable — `semgrep_not_found`);
  findings are deterministic across repeated scans (same 10 highs reproduced).
- Project state lives in `.mimosa/` (hook-state baselines are per-session harness
  dirs — **not** a repo-supported suppression file; editing them would be gaming
  the gate and was not done). No `.mimosa/security-policy.json` exists.
- `policy init` template (tested in %TEMP% only) is a threat-model/network/command
  constraint schema — it is **not** a finding-suppression or severity mechanism,
  and creating one in-repo would add checks, not remove the gate. Not created.
- Inline `mimosa-ignore` comments: CLI `--help` documents them for audit scans and
  states the blocking hook gate (`--no-ignore-comments`: “hook 阻断门/审计不可信代码时
  用”) does **not** respect them. Corroborated empirically: a candidate file carrying
  `# mimosa-ignore` above the sink was still flagged high by the PreToolUse hook.
  **Conclusion: no supported narrow suppression reaches the git gate.** The only
  remaining mechanisms (baseline edits, `--no-verify`, disabling the hook/plugin,
  lowering thresholds) are exactly what §1/§5 of this phase forbid without your
  explicit approval.

## 2. Finding inventory (deterministic, `scan --json`, rule = publicClass)

Hook totals were 10 high / 3 medium / 24 low; the 10 highs (CLI-reproduced):

| # | Class | Location | Disposition |
|---|---|---|---|
| 1–4 | code-injection | `tests/js/{background:61,content:96,dashboard:78,popup:81}.test.js` — `vm.runInContext(SOURCE, ctx)` | **False positive (by design).** Test-only sandbox; SOURCE is the in-tree extension file read by the harness; context is constructed in-test; no external input. Not code-fixable without replacing the harness. |
| 5 | ssrf | `scripts/sigstore_verify.py:59` `urlopen(fetch url)` | **Hardened this phase** (see §3). Dev-only tool, not shipped. Rescan: finding gone. |
| 6 | command-injection | `scripts/sigstore_verify.py:83` (now 96) `subprocess.run(argv list)` | **False positive.** List-form argv, no shell; identity/issuer from the static `SIGNERS` table; archive/bundle are operator CLI paths passed as single argv elements. |
| 7 | path-traversal | `app/installer/payload_container.py:220` `open(partial,'wb')` | **False positive.** `copy_entry` destinations are built by `installer_core` from its own install-layout paths (caller at installer_core.py:634), never from container entry names (those go through `safe_extract` validation); bytes SHA-256-verified before atomic rename. Invariant holds in code; no traversal input exists. |
| 8 | sql-injection | `app/helper/store.py:84` `PRAGMA user_version={SCHEMA_VERSION}` | **False positive.** `SCHEMA_VERSION = 1` (store.py:16), a module int constant; PRAGMA cannot take bound parameters; no external input. Retained unchanged (any “fix” would be cosmetic and would invalidate RC hashes). |
| 9 | command-injection | `app/bridge/NativeLauncher.cs:34` `Process.Start` | **False positive.** `UseShellExecute=false`; FileName/Arguments come from installer-written `host-paths.txt` inside the per-user install root, quote-stripped; browser frames are piped to stdin only and cannot influence argv. |
| 10 | path-traversal | `tests/test_launcher_wine.py:46` (+ `tests/support.py:44` in hook run) | **False positive.** Test helpers operating inside test-created temp directories. |

Medium/low findings were not individually enumerated by the CLI `--min low` runs
above beyond the highs the gate blocks on; none was reported as promoted to high.

## 3. Fix implemented (the one genuine hardening)

`scripts/sigstore_verify.py` (dev-only lock-refresh tool; **not in the shipped
payload**, RC artifacts unaffected): `fetch()` now validates every URL before any
request — HTTPS only, host allowlist `{www.python.org, python.org}`, no credentials,
port 443 or absent (`_check_fetch_url`). Operator workflow preserved (main() builds
the same python.org URL; refresh tests inject their own opener above `fetch`).
Regression test added: `tests/test_release.py::test_fetch_refuses_non_python_org_and_non_https_urls`
(http, foreign host, 127.0.0.1, localhost, userinfo, :8443 all refused pre-network).
Result: `test_release.py` **51 tests OK (9 skipped)**; Mimosa rescan of the file no
longer reports the SSRF high (command-injection FP #6 remains, as expected).

## 4. Staging preservation

- Before: 307 staged (Phase 26), snapshot saved to %TEMP%. After: **309 staged** —
  delta is exactly the two resolution files: `scripts/sigstore_verify.py` (tracked,
  newly modified) and `tests/test_release.py` (tracked, newly modified; it was
  correctly absent from the 307 because it was unchanged at Phase 26).
  `PHASE-26-STAGING-MANIFEST.md` counts (307) are superseded by this +2 delta.
- `git diff --cached --check`: clean. No other index changes; nothing unstaged/reset.
- Artifact hashes unchanged (verified): Setup.exe `2967562e…`, offline `922496f8…`,
  extension zip `325a47f8…` — sigstore change is dev-only, payload identical.

## 5. Why no commit retry

The git gate ignores inline suppressions (documented + corroborated), has no repo
suppression/baseline file a maintainer can legitimately edit in-tree, and the
remaining 9 highs are demonstrable false positives in test harness / audited
installer code that cannot be “fixed” without destroying the test design or
churning verified shipped code (which would also invalidate RC hashes). Clearing
the gate therefore requires one of: owner-approved Mimosa baseline/allowlist
configuration outside the repo, a plugin update, or explicit authorization to
proceed past the gate. All are §5 stop-conditions. The prior commit authorization
was **not** consumed by a retry this phase.

## 6. Final decision

**B. USER APPROVAL REQUIRED**

Proposed resolution for your approval (pick one):
1. Add the 9 remaining findings (table above) to Mimosa’s supported baseline/allowlist
   on the owner side, then I retry the identical commit — staged set needs no re-audit.
2. Accept the `sigstore_verify.py` hardening only, and defer the commit until a
   Mimosa/plugin update resolves the gate’s FP handling.
3. Direct a code-level alternative (e.g., harness redesign) — not recommended:
   high churn, no security gain, invalidates verified RC artifacts.

Remaining risks after approval: none technical identified; publication steps
(tag/push/release) still require their own authorization. The ZCode config token
(Phrase 25/26) likewise awaits owner action (env/secret-store migration).
