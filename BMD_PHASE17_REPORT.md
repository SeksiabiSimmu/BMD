# BMD Phase 17 Report — Human Validation Completion & Key Detection Recovery

*Campaign activation and the HPCP-refusal experiment are done; the human
campaign itself remains **BLOCKED at 0/200** (no annotators available, none
simulated). No production policy changed. No accuracy claim is made anywhere
in this report without human labels.*

## Recruitment status (WP1)

Materials verified current (`RECRUITMENT.md`, `HANDBOOK.md`, campaign
`README.md`): coordinator brief, send-ready Annotator A/B briefs, adjudicator
brief, quality requirements, privacy/data-handling, session checklists,
progress reporting. Added a one-page coordinator handoff package
(`evaluations/annotation_campaign/HANDOFF.md`): exact external steps,
setup, gate sequence, commands. **Recruited: 0.** No messages were sent
(no external communication tooling was authorized/used); the blocker is
named explicitly: a human coordinator must send the briefs.

## Calibration / pilot / main / adjudication (WP2–WP4)

All exactly 0 (verified from artifacts): annotators 0, passes 0, pilot 0/10,
records 0/400, adjudications 0. Tooling ready: two-pass scorer (Phase 16),
ingest, closeout progress categories, adjudication validation. Criteria are
met only in the engineering sense (items 1, 4-blocker, 6, 7, 10 of the
completion list); scientific validation (2, 3, 5, 8) remains blocked on humans.

## WP6 — HPCP refusal recovery experiment (200 tracks, reproducible)

`scripts/phase17_hpcp_experiment.py` → `evaluations/phase17-hpcp-experiment.json`.
All 200 persistent tracks decoded via the production path; HPCP refusal
reasons attributed by replicating `_score_key`'s gates with production
`_correlate`/profiles (production code untouched; Serena-verified consumers).

**Coverage (no accuracy implied):**

| Policy | Answers | Coverage |
|---|---|---|
| A — current (HPCP authoritative) | 143/200 | 71.5% |
| B — unconditional Goertzel fallback | 170/200 | 85.0% |
| C — confidence-gated fallback (pre-registered: tonic≥0.10, mode≥0.03, fit≥0.55) | 158/200 | 79.0% |

**Why HPCP refuses (of 57 refusals):** tonic margin 35, mode margin 15,
min fit 7. Of the 57 refused, Goertzel answers 27 (fallback_only), refuses
30. Policy C recovers 15 of those 27 under stricter-than-production margins;
B recovers all 27 at unknown precision. Both-answer agreement is not
measurable in this run by design (fallback computed only on refusals);
Phase 16's independent 30-track computation remains the both-answer evidence
(agree 5/8). False-positive risk and major/minor vs modal accuracy per policy
**cannot** be quantified until adjudicated labels exist — Policy C's constants
were pre-registered in the script before any label existed and were not fitted.
Reproduction of the Phase 16 30-track findings is superseded by this 200-track
run on identical persistent audio (30-track subset consistent: 9/30
fallback-only there vs 27/200 here).

## WP7 — E1 behaviour (no labels, descriptive)

Production detail over the same 200 tracks: E1 swapped 8 tracks
(997069 260→130, 297608 258→128, 1342043, 4855328, 5831818, 299452,
1740984, 6227783); **0 of the 8 are Drum & Bass** in this recount.
E1-vs-perceived-tempo evaluation still requires perceived labels specifically;
store-convention behaviour matches its Stage 8 validation design.

## Human-validated accuracy (WP5)

**None available.** BPM (perceived/half-double/genre), key (exact/mode/modal/
confidence/refusal-coverage-vs-truth): all pending 0 labels, denominators zero.
Store metadata was never used as ground truth anywhere in this phase.

## Tests

- `test_phase17.py` 5 OK (refusal attribution vs production `_score_key`
  semantics, Policy C constants, policy summarisation, committed-artifact
  schema/coverage ordering A ≤ C ≤ B).
- Full Python suite: **554 OK (15 skipped)** (549 + 5). JS suite:
  **141/141 pass** (no JS changes this phase).

## Remaining blockers & Phase 18 recommendation

1. Send RECRUITMENT.md briefs (external, human coordinator) — the only blocker.
2. Calibration ×2 annotators ×2 passes → pilot → 400 records → adjudication.
3. Then, and only then: score Policies A/B/C against adjudicated key labels
   (coverage-vs-accuracy, per-mode breakdowns, false-positive analysis) and
   E1 against perceived labels (DnB subset first). First production candidate
   remains the gated fallback (Policy C shape) **iff** it beats refusal on
   adjudicated accuracy — coverage alone must never promote it.

*Regression status (this run): Python 554 OK (15 skipped); JS 141/141 pass —
see also the Phase 17 addendum in BPM_KEY_AUDIT.md.*
