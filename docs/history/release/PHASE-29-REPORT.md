# BMD Phase 29 — Mimosa Vendor Escalation & Release Gate Decision

Date: 2026-12-12

## Verdict: WAITING FOR OWNER COMMIT-EXCEPTION APPROVAL

## State preservation (verified this phase)

- HEAD `9416491…` on `main`; staged set **309 files, identical** to the Phase-27
  snapshot (set-diff empty); `git diff --cached --check` clean.
- Artifact hashes unchanged: Setup.exe `2967562e…`, offline `922496f8…`,
  extension zip `325a47f8…`, Application.zip `ba06a454…`, Setup.ps1 `bf74236b…`.
- Untracked: only excluded local dirs (`.agents/`, `.mimosa/`) + Phase 26–28 reports.
  No reset/unstage/amend/history rewrite; no push/tag/release.

## Vendor capability findings

- Installed: `mimosa@zcode-plugins-official` **1.0.4** (sole version in the local
  plugin cache). Marketplace search returns only this plugin, `action: none` —
  **no newer official version is offered** through supported channels, and none
  was installed (per instructions).
- No repository-scoped baseline/allowlist mechanism exists in 1.0.4 for Git-gate
  findings (Phase 28 evidence stands: inline ignores not honored by the blocking
  gate; ledger never skips deny; policy schema is not suppression; hook-state
  baselines are harness internals).
- Whether a future version adds fingerprint baselines honored by pre-commit and
  pre-push gates is unknown until the vendor publishes one; acceptance criteria
  are written into the vendor issue below so any candidate update can be judged
  against them (exact rule/file/fingerprint, justification+expiry, new findings
  still blocking, visible-but-non-blocking reporting).

## Vendor escalation prepared (not submitted)

`MIMOSA-VENDOR-ISSUE.md` — concise report covering version
1.0.4, the nine reviewed false positives, why inline comments/ledger don't
resolve the gate, and the desired capability with acceptance criteria. Contains
no credentials or private configuration. Awaiting owner approval to submit.

## Outstanding security findings

- 9 high false positives (unchanged, inventoried in PHASE-27-REPORT.md §2);
  1 medium/low tail as previously reported by the hook. No confirmed
  vulnerabilities in shipped code. SSRF hardening (Phase 27) remains effective.
- Gate integrity: fully enforced throughout; no thresholds lowered, no hooks
  disabled, no signed payloads touched.

## Owner decision required (choose one)

**A — WAIT FOR SUPPORTED BASELINE.** Keep Mimosa fully enforced; submit the vendor
issue; preserve the staged 309-file set until a supported baseline mechanism
exists (vendor release or owner-side configuration), then retry the identical
commit with no re-audit.

**B — AUTHORIZE ONE-TIME COMMIT EXCEPTION.** Allow exactly one local commit of the
already-reviewed 309-file staged set with the nine findings documented as accepted
false positives. Strictly limited: single commit only; no global disable, no hook
removal, no threshold changes, no persistent bypass configuration; does **not**
authorize push, tag, or publication (a push would face the same gate and need its
own decision).

No option was executed this phase. Recommendation: **B for the local commit**
(the findings are demonstrably false positives, the exception is single-use and
documented here and in the vendor issue), while submitting the vendor issue in
parallel so future releases get the supported mechanism. If you prefer zero
exceptions on principle, A costs only time — the staged set is stable.

**Final verdict: WAITING FOR OWNER COMMIT-EXCEPTION APPROVAL**
