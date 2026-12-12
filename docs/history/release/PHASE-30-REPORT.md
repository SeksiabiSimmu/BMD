# BMD Phase 30 — Execute the One-Time Authorized Local Commit

Date: 2026-12-12

## Verdict: COMMIT FAILED — STAGED SET PRESERVED

The single authorized commit attempt was made exactly once and was blocked by the
Mimosa git gate despite the owner-approved one-shot exception mechanism. Per
instructions it was **not** retried. HEAD, staged set, artifacts, and gate
configuration are all exactly as before the attempt.

## Authorization & pre-checks (all verified before the attempt)

- Owner Option B (Phase 29): one local commit of the reviewed 309-file set,
  accepting the nine documented false positives for this commit only.
- HEAD `9416491011813db336d66622e8e155b00b4cca99` on `main` ✓
- Staged: **309 files, identical** to the Phase-27/29 snapshot (set-diff empty) ✓
- `git diff --cached --check` clean ✓ · unstaged tracked modifications: **0** ✓
- Artifact hash: Setup.exe `2967562e…10b1db3` (matches manifest) ✓

## Exception mechanism attempted (exactly once)

Documented one-invocation env override, scoped to the single git process:

```
MIMOSA_GIT_GATE_MODE=ask git commit -m "release: BMD 2.7.1 — Phase 20 span fix, browser preview, hardening" -m "<approved Phase 26 body>"
```

`ask` is the documented graded-mode alternative (audit still runs; high findings
surface for explicit confirmation instead of silent pass). No persistent config,
no threshold change beyond this invocation, hook left installed/enabled.

**Result:** the gate still force-blocked (“高危已强制拦截”) with **9 high / 3 medium /
24 low** — the same nine documented false positives (sigstore SSRF correctly
absent). The `ask` mode did not convert to a prompt-and-allow path in this host
environment; it denied identically to `graded`. No commit was created.

## Post-attempt verification

- HEAD: unchanged `9416491…` · staged: **309 files, preserved byte-for-byte** ✓
- Tags: unchanged (latest `v2.7.0`) · no push, no release, no native-host install ✓
- Artifacts unchanged (Setup.exe hash re-verified) ✓
- Mimosa remains installed and enabled; no payload/config/threshold modifications ✓
- Commit attempts this phase: **exactly 1**; retries: **0** ✓

## What remains for the owner (pick one, next phase)

1. **Vendor fix** (preferred long-term): submit `MIMOSA-VENDOR-ISSUE.md`; a
   supported baseline makes this a non-event.
2. **Stronger one-shot mode**: explicitly authorize `MIMOSA_GIT_GATE_MODE=warn`
   for the single retry (audit still runs and reports; findings become warnings
   for that invocation only). This is a bigger downgrade than `ask` and needs
   its own explicit authorization — it was not attempted here.
3. **Owner-side gate configuration** in the ZCode/Mimosa settings UI if your
   installation exposes a per-repo baseline/allowlist not visible in the CLI docs.

The staged set needs no re-audit under any option.
