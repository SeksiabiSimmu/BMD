# BMD Phase 31 — Mimosa Vendor Escalation & One-Time Commit Recovery

Date: 2026-12-12

## Repository integrity (verified, unchanged)

- HEAD `9416491…` on `main`; **309 staged files identical** to Phase-27 snapshot;
  0 unstaged tracked modifications; Phase-30 report + staging manifest present.
- Artifact hashes unchanged (Setup.exe `2967562e…`, extension zip `325a47f8…`).
- No source modifications, no rebuild, no staging changes, **no commit attempt**
  this phase. Untracked additions are reports only.

## Vendor escalation readiness

`MIMOSA-VENDOR-ISSUE.md` reviewed and updated with the
Phase-30 empirical result: `MIMOSA_GIT_GATE_MODE=ask` ran the audit, reported the
nine highs, and still force-denied instead of offering the documented
confirm/allow path. The issue covers: version 1.0.4; the nine false positives
with locations; absence of repo-scoped baselines; why inline comments and the
ledger don't reach the gate; desired fingerprint baseline (rule+file+fingerprint,
justification+expiry, visible-but-non-blocking, new findings still blocking,
pre-commit/pre-push parity) with acceptance criteria. **Not submitted** — awaits
your explicit approval to send.

## ZCode settings investigation

Documented settings surface is minimal: plugin `userConfig` exposes only `engine`
(native/semgrep/auto); env vars listed in payload README are the documented
control surface. **No repository-specific security exceptions, one-commit approval
workflow, or fingerprint-acceptance UI is documented** in the plugin README,
commands, or contracts inspected. I did not change any settings and did not read
credential-bearing config values. If your ZCode build exposes such an option in
Settings → Plugins → Mimosa beyond the documented `engine`, that's the preferred
route — please point to it or screenshot it and I'll use it verbatim.

## Warn-mode technical analysis (`MIMOSA_GIT_GATE_MODE=warn`)

From official payload README: gate modes are `graded` (default: high=deny,
medium=ask, low=notice), `ask`, `deny`, `warn`. Consequences of a one-invocation
`warn` prefix on the single git-commit process:

- **Audit still executes fully** — the L3 project scan runs unchanged; findings
  remain visible in output/hook records (verified at CLI level: `scan` under
  `warn` still executes the native engine and reports findings; the mode only
  changes verdict handling in the protected hook).
- **Scope is one process invocation**: the env var is set only in that shell
  command's environment, inherited by the hook subprocess it spawns, and gone
  afterwards. No files, configs, thresholds, or hooks are modified; Mimosa stays
  installed/enabled for all future operations at full `graded` strictness.
- **Risk:** during that one commit, *all* high findings (not just the nine known
  false positives) would be warnings — if a genuine new high existed in the
  staged tree it would not block. Mitigations already in place: the staged set is
  frozen and audited (Phases 25–30), hashes verified, and the pre-commit scan
  output from that same invocation must show **exactly** the nine known findings
  (any additional high = abort condition before confirming).
- **Not tested empirically** (per phase rules: no commit run). Behaviour inferred
  from documented semantics; `ask` already proved host behaviour can differ from
  docs, so a `warn` attempt could still deny — in which case we stop, staged set
  preserved, nothing weakened persistently.

## Exact owner decision required

Please explicitly authorize (or decline) this sentence:

> "I authorize one retry of the BMD 2.7.1 local commit using
> `MIMOSA_GIT_GATE_MODE=warn` scoped to that single git invocation only,
> accepting the nine documented false positives (PHASE-27-REPORT §2) for this
> commit. If the gate output lists any high finding beyond those nine, stop.
> This does not authorize push, tag, or publication."

Alternatives: (A) submit vendor issue and wait for supported baseline;
(B) owner-side settings route if you identify one in your ZCode UI.

**Status: WAITING FOR EXPLICIT `warn`-MODE AUTHORIZATION (or vendor/settings route).**
