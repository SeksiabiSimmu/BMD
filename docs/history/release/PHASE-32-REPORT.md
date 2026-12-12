# BMD Phase 32 — One-Time Warn-Mode Commit Execution

Date: 2026-12-12

## Verdict: COMMIT FAILED — STAGED SET PRESERVED

The single authorized warn-mode attempt was executed exactly once and the Mimosa
gate force-blocked it identically to graded mode. No retry was made. HEAD, staged
set, artifacts, and all configuration are unchanged.

## Authorization & pre-flight (all verified before the attempt)

- Owner authorization (Phase 32 prompt): exactly one retry with
  `MIMOSA_GIT_GATE_MODE=warn`, scoped to that single git invocation.
- HEAD `9416491…` on `main` ✓ · staged **309 files, identical** to Phase-27/29
  snapshot ✓ · `git diff --cached --check` clean ✓ · unstaged tracked mods: 0 ✓
- Artifact hashes match manifest (Setup `2967562e…`, offline `922496f8…`,
  extension zip `325a47f8…`, Application.zip `ba06a454…`, Setup.ps1 `bf74236b…`) ✓

## Pre-commit scan inspection (abort condition check)

Fresh CLI scan of all nine finding locations **before** the commit invocation
returned exactly the nine accepted high findings (4× JS test vm, payload_container,
store PRAGMA, NativeLauncher.cs, test_launcher_wine path, sigstore subprocess FP)
and **no SSRF finding** (Phase-27 fix holds), **no additional high locations**.
Abort condition not triggered; the single attempt proceeded.

## The one attempt

Exact command (env-scoped to this process only; approved Phase-26 message verbatim):

```
MIMOSA_GIT_GATE_MODE=warn git commit -m "release: BMD 2.7.1 — Phase 20 span fix, browser preview, hardening" -m "<approved body>"
```

Gate output: **9 high / 3 medium / 24 low — force-blocked** (“高危已强制拦截”),
listing exactly the nine accepted false positives (support.py in place of the
CLI scanner's sigstore entry; no new locations, no SSRF). **`warn` mode did not
downgrade the verdict in this host** — same behavior as `ask` in Phase 30: the
documented env modes do not produce a prompt/warning allow path through the
ZCode PreToolUse harness execution path used here.

Attempts this phase: **1**. Retries: **0** (per instructions).

## Post-attempt verification

- HEAD unchanged `9416491…`; staged set **309 files preserved identically** ✓
- Tags unchanged (latest `v2.7.0`); no push/release/native-host actions ✓
- Artifact hashes unchanged ✓
- Mimosa remains installed/enabled; no config, threshold, hook, or payload
  modifications; no persistent env changes (variable existed only in the one
  git process environment) ✓

## Conclusion & next step

Both documented one-shot modes (`ask`, `warn`) deny identically in this host.
The remaining documented switches (`deny` is stricter; disabling the gate,
`--fail-on none`, `--no-verify`) are exactly the prohibited bypasses. Realistic
paths forward, in order: (1) vendor baseline support (issue prepared, awaiting
submit approval), (2) owner-side Mimosa/ZCode settings change in your UI if your
build exposes one, (3) a future Mimosa version. The staged 309-file set remains
commit-ready under any of them.

**Final verdict: COMMIT FAILED — STAGED SET PRESERVED**
