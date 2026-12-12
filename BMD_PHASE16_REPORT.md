# BMD Phase 16 Report — Human Annotation Campaign & Evidence-Based Optimization

*Campaign activation attempted; **no annotators are available in this
environment, so human validation remains BLOCKED at 0/200** — recruitment
materials are ready to send, calibration now supports the WP2 two-pass rule,
and WP5 investigations on existing real-audio data are complete. No human
data fabricated; no detector thresholds changed; no commits.*

## Verification (fresh audit)

HEAD `9416491`; Stage 6–15 tree intact. Annotation progress re-read from
artifacts: 0 annotated, 0 calibration, 0 adjudications; no inbox directory;
no exports in repo/Downloads/%TEMP% (only old synthetic smoke fixtures).
Persistent audio + Phase 15 parity artifacts present and reused as-is.

## WP1 — Recruitment & onboarding (delivered)

`evaluations/annotation_campaign/RECRUITMENT.md`: coordinator brief,
verbatim-sendable Annotator A/B briefs, adjudicator brief, quality
requirements (independence, honesty, declaration rules), privacy/data
handling (pseudonyms, identity map kept outside the repo, local-only audio,
no redistribution, SHA-256 ingest backups), per-session completion checklists
for annotators and coordinator, weekly progress-reporting format.
**Recruitment status: materials ready; zero people recruited (external
dependency — a human coordinator must send them).**

## WP2 — Calibration (tooling updated to the WP2 two-pass rule)

Discrepancy handled openly: Stage 11 policy was one PASS + one retest;
Phase 16 WP2 requires **two successful passes**. Implemented
`score_attempts()` in `tests/stage10_calibration.py`: each submitted file is
scored as an independent attempt (never merged — two half-attempts cannot
compose a pass), `qualified` iff ≥2 PASS attempts (`--require-passes 2`
default in the CLI; `--require-passes 1` reproduces the old behaviour).
Per-attempt thresholds unchanged (≥11/12, ≥10 BPM≤2%, ≥10 tonic, ≥9 mode);
retest policy preserved (one retest after ≥7 days + re-read, all attempts
kept, retest weakness documented). Handbook + campaign README updated.
**Calibration results: none — 0 attempts by real annotators.**

## WP3/WP4 — Pilot & main campaign (blocked, defined)

Pilot remains the first 10 batch-1 tracks after both annotators qualify;
stop/rollback procedure documented. Main target unchanged (400 records).
**Progress: 0 pilot, 0 main, 0 adjudicated.** Progress reporting itself
(closeout categories) is verified working from Phase 15 artifacts.

## WP5 — Evidence-based investigations (existing data, no tuning)

From `evaluations/real-audio-parity-report.json` (30 real tracks) +
first-segment E1 recount (`scripts/phase16_investigations.py` →
`evaluations/phase16-investigations.json`):

- **Key HPCP vs Goertzel:** both refuse 4/30; production-only answers 9/30;
  fallback-only answers 9/30; both answer 8/30, agreeing on 5/8. Refusal
  sets are largely disjoint — HPCP refusal is currently final by Stage 3
  design, so 9/30 tracks get no key in production despite a fallback answer.
- **BPM/E1:** production == window-aggregate on 29/30 (1 both-refuse).
  E1 recount on first segments: 2 swaps (997069: 260→130; 297608: 258→128) —
  E1's store-convention behaviour operating as designed on real audio;
  perceived-tempo effect remains unevaluable without labels.
- **Cross-runtime:** Phase 15 numbers stand (JS window-level faithful;
  divergences traced to aggregation/E1/HPCP-policy, not port error).
- Swing/subdivision and modal material: no new evidence available without
  labels; modal remains 2 tracks in-sample — no modal claims supportable.

### Ranked improvement candidates (WP7 gate — none implemented)

1. **HPCP-refusal fallback policy** — largest measured coverage gap (9/30
   tracks fallback-only). Impact high, risk medium: fallback precision is
   lower (Stage 2/3 measurements); promote only if adjudicated labels show
   fallback answers on HPCP-refused tracks beat refusing.
2. **E1 perceived-tempo validation** — DnB/halftime subset first (14 tracks);
   needs perceived labels specifically, not store labels.
3. **Key confidence calibration** — needs labels; synthetic calibration was
   rejected in Phase 12 and stays rejected.

## WP6 — Evaluation readiness

Framework unchanged and pending correctly: perceived/store BPM separate,
key independent, ambiguous-split counted not folded, denominators printed,
<10-paired guard. All human-facing results remain `pending_human_annotations`.

## Tests

- `test_phase16.py` 7 OK (two-pass qualification incl. non-merging attempts
  and backward-compatible single-pass mode; investigation aggregations).
- `test_stage10.py` 11 OK (calibration scorer changes backward-compatible).
- Full Python suite: **549 OK (15 skipped)** (542 + 7). JS suite:
  **141/141 pass** (unchanged — no JS changes this phase).

## Remaining blockers (exact)

Everything human: recruitment (send RECRUITMENT.md briefs), calibration
×2 annotators ×2 passes, pilot, 400 main records, adjudication, then
evaluation and only then WP7 promotion experiments.

## Phase 17 recommendation

A human coordinator sends the briefs this week; Phase 17's first milestone
is still calibration qualifications, then the 10-track pilot with reviewed
agreement. Detector work stays frozen until adjudicated labels exist —
candidate #1 (HPCP-refusal fallback) is the first experiment to run then,
against those labels, with regression tests.
