# BMD 3.0 — Remediation Report (Prompt 10)

Companion to `BMD_3_DEFECT_REGISTER.md` (full findings), `BMD_3_SECURITY_REPORT.md`, `BMD_3_INTEGRATION_REPORT.md`, `BMD_3_PERFORMANCE_BASELINE.md`.

## What was fixed, by theme

- **CRITICAL data-loss (C-1):** `audio.restore_backup` rewritten as a true copy-based swap; regression test proves byte-level toggle semantics (original → normalized → restored-original → normalized) with the backup slot correct at every step. No other operation used the broken path (retag/process commits called `replace_with_backup` correctly).
- **Release coupling (H-1):** tree versioned **3.0.0** everywhere the release gate checks (15 literals + setup numerics + README download URLs + CHANGELOG section); `hostAcceptable` requires protocol ≥ 2 so a mismatched 2.7.x host is reported incompatible with a repair path instead of failing per-method. The pre-existing forward-schema guard now has a meaningful version difference to detect.
- **Security mediums (M1/M2) + lows:** bounded AI provider reads; artwork-URL private/loopback refusal; Range digit caps + 416; unique artwork temps + capped cache reads; media token session-only storage; metadata control-character rejection; worker-side re-validation; conversation-id validated before any provider egress; singleflight idempotency + per-track analysis locks (from the Prompt 7 review cycle, retained).
- **Integration warnings:** dead RPC surface removed (51→49 methods, parity maintained); facets/suggest/conversation-delete wired into the UI; chat history windowing both sides; library-remove permanence (dedup-marker reconcile); convert mirror clearing; player owner heartbeat/stale normalization/volume-as-action/play-rejection honesty; intelligence mirror clear-on-failure; kind-filtered download analytics + kind-labelled queue cards; release stale-phrase list updated for the two sanctioned reintroductions; bitrot `UnicodeDecodeError` quarantine classification.

All fixes are minimal/targeted: no subsystem rewrites, no feature additions, no dependency changes, no protocol/schema breaks beyond the already-planned additive versions. Detector behaviour (`audio_core.py`), download pipeline, and installer engine are untouched by this milestone except version literals.

## Verification

- Python: combined suites **270 OK** (app/library/protocol/media/intelligence/studio/ai/hardening/quality/paths) + installer **97 OK**, incl. new failure-mode tests (DB lock ride-out, garbage-media analysis without fabrication, missing-tool cleanliness, cancel-mid-studio original-preservation, host-kill during streaming) and the restore-toggle regression.
- JS: **203/203** (incl. host-gate protocol tests, studio/assistant/analytics/DJ UI tests).
- Gates: `build_release --gate-only` passes at 3.0.0 · Ruff clean · `check_extension` clean · import cycles clean · doc links clean · existing `perf_baseline.py` within thresholds.
- Independent reviews: security-auditor (no critical/high; mediums fixed+tested) and integration code-reviewer (C-1/H-1/W-1…W-8 dispositioned above) — both re-verifiable against the defect register.

## Beta recommendations (in order)

1. Resolve the pre-existing local fast-tier golden failure in the **pinned** CI environment (unchanged since Prompt 1; environment-suspect but unproven).
2. Execute RC-01 clean-VM install/upgrade validation at 3.0.0 and record RC-05 FFmpeg particulars (or an explicit new owner decision) — both carried since 2.7.2.
3. Live-Brave smoke pass: Side-Panel absence is the known UX gap (player persistence needs the dashboard tab); schedule the panel as its own milestone with the SW sender-gate path added explicitly.
4. Rebuild `dist/` from a clean tree at tag time (in-tree artifacts are stale 2.7.1 and must never ship as 3.0.0).

## Exit-criteria verdict

**Met, with documented accepted risks:** no unresolved critical/high security or data-loss defects; every critical integration path (download, library, player, studios, intelligence, assistant, analytics, installer gates) passes its tests; remaining risks are itemized with owners in the defect register.
