# BMD Phase 22 Report — Human Evaluation Activation, Cross-Browser Evidence & Release Gate

*Activation package complete and dry-run-proven; recruitment itself remains
externally blocked at 0/200 (no messages sent, none claimed). No production
policy changed; no commits. Parity ≠ accuracy throughout.*

## Initial state

HEAD `9416491`; Stage 6–21 tree intact. Verified: cap fix + regression tests,
preview default-off, worker v1/v2/v3, 64 golden fixtures, drift byte-equality,
Phase 20/21 artifacts reproducible. Recorded in
`evaluations/phase22/initial-state.md`. Serena (facade/decode references) and
Context7 (Phase 19/20 web-audio docs) used; Playwright Chromium/Firefox/WebKit
builds exercised; no messaging/recruitment tool exists in this environment.

## WP1 — Coordinator handoff & recruitment materials

- `coordinator-package.md`: self-contained purpose, roles, calibration/pilot/
  main gates, privacy, delivery/integrity, exact commands, escalation.
- `recruitment-messages.md`: copy-ready texts for Annotator A, Annotator B,
  and the adjudicator (+ follow-up template). **Nothing has been sent** —
  no authorized external messaging route is available to the agent.
- `recruitment-status.md`: honest funnel — Prepared ✅ / Sent 0 / Responses 0 /
  Interested 0 / Confirmed 0 / Active 0 / Qualified 0.

## WP2 — Annotation workflow dry run (synthetic, isolated)

`scripts/phase22_dryrun.py` in `%TEMP%/bmd-phase22-dryrun/` with `dryrun-*`
pseudonyms, results in `annotation-workflow-validation.json`:

- Calibration: A PASS×2 → qualified; B FAIL→PASS→PASS → qualified
  (retest preserved, attempts never merged — two half-attempts cannot pass).
- Pilot records (10×2) schema-validate; ingest + re-ingest dedupe
  (`duplicate_backup`); agreement `ok` (9 exact + 1 double band);
  adjudication 1 resolved + 1 unresolved handled with originals preserved;
  synthetic evaluation computes (labelled synthetic).
- **Contamination guard verified:** real progress file byte-identical after
  the run; repo inbox still absent; synthetic marker required throughout.
  Synthetic data cannot appear as campaign progress.

## WP3 — Browser availability (no Safari claim)

`browser-availability.md` + `browser-test-instructions.md` + `browser-results.json`:
Chromium ✅ (159.0.8154.6, decode/E2E/bench), Firefox ✅ (162.0, decode
harness 28/30 downstream), Playwright WebKit ⚠️ installed but blocked —
no `OfflineAudioContext` (probe-verified; engine limitation, not a Safari
finding), Safari ❌ untested (no macOS host). Instructions reproduce the
harness on external hardware with per-environment recording requirements.

## WP4 — Span-accuracy evaluation preparation

`span-accuracy-evaluation-plan.md` + `span-paired-results.json` (200 tracks:
audio hash, span definitions, historical vs corrected detector fields,
browser arm, human arm null-pending). Pre-registered scoring: perceived vs
store separate, refusals as coverage, ambiguous-split excluded-but-counted,
paired McNemar-style span comparison. No accuracy conclusion generated.

## WP5 — Release gate

`evaluations/phase22/release-gate.md` — five separate verdicts:
internal development ✅ ready · internal experimental preview ✅ ready
(off-by-default, labelled, rollback verified) · controlled external testing
⚠️ conditional (Safari/Firefox-key-path evidence + span release note done) ·
broader distribution ❌ not ready (needs human-labelled accuracy) ·
human evaluation ❌ blocked (external recruitment). Preview safety checklist
all verified (default-off pinned, labelled, no tag-write path exists,
cancel/errors honest, uncheck restores).

## WP6 — Performance & resource reliability

Chromium probe on a 120 s track: heap 3.7→80.7 MB across decode+preprocess+
analysis in-page (upper bound; preview path transfers buffers out).
Stage means from bench200: decode ~477 ms, preprocess ~249–454 ms,
BPM ~44 ms, key ~83 ms (JS) vs decode 196 ms, BPM 537 ms, key 429 ms (Py).
Repeated/sequential jobs and cancellation are lifecycle-tested; background
tab throttling and >10 min files remain unmeasured (headless limits) —
recorded in `resource-reliability.md`, no speculative optimization made.

## WP7 — Architecture preservation

Python authoritative; preview isolated behind flag; worker v1/v2/v3
coexist with typed errors; hardlink drift check active and green;
no new analysis authority, no unrelated refactoring, no new dependencies.

## Tests (WP8)

- `test_phase22.py` 4 OK (dry-run artifact + contamination guard, real
  progress still zero, span-paired shape, WebKit honesty pin).
- Full Python suite: **573 OK (15 skipped)** (569 + 4). Full JS suite:
  **159/159 pass**. Extension gate clean. Skips are pre-existing
  environment-tooling skips, unchanged in character.
- Extension gate clean; popup/worker/golden suites green inside totals.

## Remaining blockers & Phase 23 recommendation

1. **Human coordinator sends the briefs** (external; materials ready).
2. Safari (actual macOS) harness run per instructions — WebKit ≠ Safari.
3. Firefox full-pipeline (key) parity run.
4. With labels: span-accuracy scoring + Policy A/B/C evaluation on
   adjudicated data before any distribution decision.

Readiness stays split: internal development ✅ · preview ✅ (off by default) ·
controlled external testing ⚠️ conditional · broader distribution ❌ ·
human evaluation ❌ blocked. Phase 22 does not claim scientific validation.
