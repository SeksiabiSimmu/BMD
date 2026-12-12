# Coordinator Execution Checklist (Phase 21 WP4)

*Tick off in order. Commands assume repo root = BMD-main-final.*

## Setup (once)

- [ ] Confirm persistent audio: `python tests/stage11_workspace.py` →
      integrity report shows 212 verified (do not copy audio into git)
- [ ] Serve audio dir with UI page copied in (`README.md` launch steps)
- [ ] Send RECRUITMENT.md briefs to Annotator A and B **separately**
- [ ] Record identity↔pseudonym map **outside** the repository
- [ ] Confirm adjudicator identity (≠ A, ≠ B for their tracks)

## Per export received (same day)

- [ ] `python tests/stage10_ingest.py --files <export.json>` — backup + manifest entry
- [ ] Check invalid-record count in ingest output (never edit the file to fix)
- [ ] `python tests/stage9_closeout.py --annotations <inbox files...>` — progress snapshot

## Calibration gate

- [ ] Attempt 1 exports ingested for A and B
- [ ] `python tests/stage10_calibration.py --annotations <a1> <a2...> --require-passes 2 --out evaluations/annotation_campaign/reports/calibration-gate.json`
- [ ] Both show `qualified=True` (2 PASS each); FAILs follow retest policy (≥7 days, preserved)

## Pilot gate

- [ ] Both annotators submit pilot 10 independently (no cross-visibility)
- [ ] Agreement review recorded (perceived/store BPM, half/double, key/mode, confidence)
- [ ] Explicit approve/halt decision recorded; problems → guideline version bump + repeat

## Main campaign (weekly cadence)

- [ ] Ingest every session export same-day
- [ ] Regenerate closeout progress; report 0/1/2+ · requiring · fully adjudicated · unresolved
- [ ] Adjudication queue processed (originals preserved, unresolved allowed)

## Evaluation (only after adjudication)

- [ ] Agreement report (`stage9_agreement.py`) — refuses below 10 paired, by design
- [ ] Human evaluation (`stage9_human_evaluation.py`) — perceived/store separate, denominators printed
- [ ] Report published with pending items labelled pending, never interpolated
