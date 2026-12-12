# BMD Human Annotation Handbook (consolidated, Phase 15)

*Single entry point. Normative text lives in the linked files; this handbook
sequences them and states the exact commands. Guideline version stamped into
every record: `bmd-annotation-guidelines-v2`.*

## Documents (in authority order)

1. **Guidelines** — `../STAGE8_ANNOTATION_GUIDELINES.md` (what to listen for:
   perceived tempo, half/double-time, store-convention BPM §12, tonic/mode,
   ambiguity, modulation, confidence honesty).
2. **Execution plan** — `../STAGE10_ANNOTATION_PLAN.md` (roles, workload,
   backup cadence).
3. **Campaign onboarding** — `README.md` in this directory (launch steps,
   calibration gate + retest policy, pilot track list, stop/rollback rules).
4. **Schema** — `../stage8-annotation-schema.json` (record + adjudication shapes).

## Dataset (current, Phase 15 verified)

- 200 tracks (104 dev + 96 validation, batches of 100), persistent audio in
  `../../annotation_campaign/audio/` (sibling of the repo — copyrighted audio is
  **never committed**; manifests in this repo carry hashes, not audio).
- Characterization (strata only — **not** ground truth):
  `reports/dataset-characterization.json` via `scripts/phase15_dataset.py`.
  Regenerate after any manifest change; review the diff.
- Integrity: `reports/integrity-report.json` via `tests/stage11_workspace.py`
  (212/212 hash-verified at Phase 15 re-check).

## Workflow

1. **Setup:** serve the persistent audio dir with
   `tests/stage8_annotate.html` copied in (see README launch steps).
2. **Calibration:** each annotator independently, 12 Tier-S tracks, **two
   successful passes** (two separate exports; ≥48 h apart recommended since
   answers reveal after attempt 1) → coordinator ingests, then gates
   (`tests/stage10_calibration.py --require-passes 2`): per attempt
   ≥11/12, ≥10 BPM≤2%, ≥10 tonic, ≥9 mode. Both annotators qualified before
   main work. Recruitment texts: `RECRUITMENT.md`.
3. **Pilot:** first 10 batch-1 tracks, both annotators independently →
   agreement review (below). Problems → stop, new guideline version,
   documented re-annotation decision, repeat pilot. Originals preserved.
4. **Main:** remaining 190 tracks × 2 annotators. Export JSON **every session**;
   coordinator ingests the same day:

   ```
   python tests/stage10_ingest.py --files <exports...>
   python tests/stage9_closeout.py --annotations <inbox...> --adjudications <adj...>
   ```

   Progress is reported as 0 / 1 / 2+ annotator tracks plus
   requiring-adjudication / fully-adjudicated — never "complete" on one annotator.
   Adding tracks later requires a *new versioned manifest* (339 unselected
   dev+validation tracks available; confirmation stays excluded) — never edit
   this selection.

## Adjudication

Triggered by `tracks_requiring_adjudication > 0` in closeout progress.
Adjudicator (never an annotator of that track) imports both exports into the
UI's read-only pool, inspects originals + confidences + guideline version,
and records final/perceived BPM, final key, consensus **or unresolved**,
confidence, and reasoning. Validation (`tests/stage9_adjudication.py`, run
inside closeout) rejects missing-original references, missing reasoning, and
unresolved-with-final-label. Originals are never overwritten; unresolved is a
reported outcome, not a failure to hide.

## Agreement & evaluation (only when labels exist)

```
python tests/stage9_agreement.py --annotations A.json B.json \
    --corpus-manifest evaluations/stage7-corpus-manifest.json --out evaluations/stage9-agreement-report.json
python tests/stage9_human_evaluation.py --detector-rows <stage7-artifact.json> \
    --annotations <inbox...> --adjudications <adj...> --out evaluations/stage9-detector-evaluation.json
```

Agreement refuses below 10 paired tracks. Evaluation reports perceived BPM
and store-convention BPM **separately** (exact/±2%/±5%/half/double/MAE/CI/
coverage/by-genre) and key independently (exact/pitch-class/mode/coverage);
ambiguous-split tracks are excluded from denominators and counted, never
silently folded. Denominators are always printed. With no labels the output
is `pending_human_annotations` — that is the correct result, not an error.

## Cross-runtime parity (no labels needed)

```
python scripts/phase15_real_parity.py --n 30
node scripts/phase15_real_parity.js
```

Python production vs portable JS on the persistent corpus →
`evaluations/real-audio-parity-report.json`. Synthetic golden parity:
`node scripts/audio_core_parity.js`. JS is experimental; the native host
remains authoritative for tags.
