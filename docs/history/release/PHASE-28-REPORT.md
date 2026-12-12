# BMD Phase 28 — Owner-Approved Mimosa Baseline & Commit Retry

Date: 2026-12-12 · HEAD `9416491…` (unchanged) · Staged: **309 files, byte-identical
set to Phase 27 end-state** (diffed against saved snapshot). No commit attempted.

## Verdict: BLOCKED — OWNER CONFIGURATION UNSUPPORTED

Mimosa 1.0.4 has **no supported owner-side baseline/allowlist mechanism** that the
git gate honors. Per instructions (§1: do not invent formats, do not edit signed
payloads or hook-state baselines), no configuration was changed and no commit was
retried. The gate remains fully armed; nothing was weakened.

## What was inspected

- Plugin: `mimosa@zcode-plugins-official` 1.0.4; `mimosa doctor`: CLI Node v24.24.0
  OK, native engine OK, Semgrep unavailable (native results authoritative here).
- `payload/README.md` (config/env section, ledger & gate semantics), `commands/`,
  `contracts/scan-profiles.json`, `skills/`, `hooks/git-gate-hook.mjs` (loader only;
  rule packs are signed/protected and were not modified or reverse-engineered).
- `git-gate status`: pre-commit + pre-push audit hooks installed for this repo.

## Mechanisms evaluated — none reaches the git gate

| Candidate | Evidence | Gate effect |
|---|---|---|
| Inline `mimosa-ignore` | CLI `--help`: blocking gate uses `--no-ignore-comments`; Phase 27 empirical test: comment present, still flagged high | **None** |
| Finding ledger (`ledger record/list/show`) | Docs: ledger history “只减少重复唤醒，不会跳过本轮扫描或写入前 deny”; ledger findings are PreToolUse/Stop records (ruleId `security`), while gate findings come from the L3 project audit and carry no ledger ID | **None** (tracking only) |
| `validate` oracle | Allowlist limited to one CommonJS `readDoc` path-traversal contract | Not applicable |
| `policy init/check` | Threat-model schema (network/command/path constraints) — generates *additional* constraints, no finding suppression | None |
| Hook-state baselines | Per-session harness internals under `.mimosa/hook-state/` | Editing = gate gaming; forbidden |
| `MIMOSA_GIT_GATE_MODE=ask` env | Documented gate-mode downgrade (prompt instead of deny) | Rejected: policy weakening, outside Option 1’s premise |
| `--fail-on none`, `MIMOSA_NO_GIT_GATE=1`, `--no-verify` | Disable/downgrade switches | Forbidden (not used) |

## Scanner state (before = after; no config changed)

- The 9 documented highs remain exactly as inventoried in PHASE-27-REPORT.md
  (4× JS test vm, sigstore subprocess FP, payload_container, store PRAGMA,
  NativeLauncher.cs, 1× test path) — verified against current scanner output in
  Phase 27 and unchanged since (no shipped/test code changed in Phase 28).
- SSRF fix from Phase 27 confirmed still effective (rescan: finding gone).
- New-finding detection: intact by construction — no suppression exists to leak.

## Staging & artifact integrity

- Staged set: 309 files, **identical** to Phase-27 snapshot (set diff empty);
  `git diff --cached --check` clean; Phase-27 sigstore/test changes still staged.
- Artifact hashes unchanged: Setup.exe `2967562e…10b1db3`, extension zip
  `325a47f8…af990de5`. No shipped file changed → no rebuild (none needed).
- HEAD `9416491…`, branch `main`; no push/tag/release/native-host changes.
- Untracked now also includes PHASE-26/27 reports (evidence, by design).

## What is missing (for the vendor / owner decision)

A supported, auditable, repo-scoped false-positive baseline for git-gate findings:
exact rule + file + fingerprint entries with justification/expiry, consulted by
the L3 gate while leaving all other findings blocking. Until Mimosa provides it
(or the owner explicitly authorizes a gate-mode/disable exception — a policy
decision only the owner can make), the commit cannot proceed through the gate.

**Final verdict: BLOCKED — OWNER CONFIGURATION UNSUPPORTED**
