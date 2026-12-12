# Stage 10 Annotation Execution Plan

*Operational plan for the 200-track human annotation programme. Guideline version:
`bmd-annotation-guidelines-v2` (`STAGE8_ANNOTATION_GUIDELINES.md`). This plan changes
nothing about track selection or criteria; it sequences the human work and the
commands that receive, back up, and analyse its output.*

## 1. Programme shape

| Phase | What | Who | Exit criterion |
|---|---|---|---|
| 0 | Coordinator setup (below) | Coordinator | UI + audio verified locally |
| 1 | Calibration | Each annotator separately | PASS via `stage10_calibration.py` |
| 2 | Main annotation, batch-1 (100 tracks) | Annotators A and B independently | 200 records exported |
| 3 | Main annotation, batch-2 (100 tracks) | A and B independently | 400 records total exported |
| 4 | Ingest + agreement report | Coordinator | `stage10_ingest.py`, `stage9_agreement.py` |
| 5 | Adjudication of disagreements | Adjudicator (not A/B for that track) | Valid adjudications or explicit unresolved |
| 6 | Detector-vs-human evaluation | Coordinator | `stage9_human_evaluation.py` (separate targets) |

- **Tracks:** the existing 200 (`stage8-sampling-manifest.json`: 104 dev + 96
  validation, batches of 100, genres 6–17 tracks each; confirmation excluded by
  construction). Do not substitute tracks; unusable audio is recorded as
  `unusable_audio`, not swapped.
- **Annotators:** two independent annotators (slots A/B) per track. The December
  programme needs **2 annotators + 1 adjudicator + 1 coordinator** (people may
  combine coordinator/adjudicator, but an adjudicator must not adjudicate a track
  they annotated).
- **Workload (estimate):** sampled audio totals ~19.9 hours. Judging from main
  sections rather than full play-throughs, plan ~3–6 effective minutes per track:
  ~10–20 h per annotator for the 200, plus ~30 min calibration. Schedule in
  sessions of ≤25 tracks; the tool persists per annotator in browser storage and
  resumes by annotator ID.

## 2. Coordinator setup (Phase 0, before any annotator sits down)

1. Put the corpus MP3s (`<track_id>.mp3`, all 780 verified naming-consistent) in one
   directory; copy `tests/stage8_annotate.html` and
   `evaluations/stage8-sampling-manifest.json` next to them — or serve the corpus
   directory and open the page from it. Audio then loads by filename; the fallback
   file picker is only for side copies.
2. Copy the 12 calibration WAVs (`s6-0000.wav` … `s6-0011.wav`, currently in
   `%TEMP%\bmd-stage6-corpus` on the dev machine) into the same directory.
   **Prerequisite:** if that temp directory is wiped, calibration cannot run —
   copy them into the programme's transfer folder first.
3. Give each annotator: the guidelines file, this plan's §3 rules, and their own
   session (separate browser profile/machine where possible). Annotator IDs are
   pseudonyms (`annotator-A`, `annotator-B`); no personal data in exports.
4. Blindness limits (honest): the tool loads no reference labels or detector
   predictions. Calibration known-answers ship inside the sampling manifest and
   are revealed by the UI only after saving — but they exist in the page's
   memory, so blindness against a determined annotator inspecting devtools rests
   on procedure, not cryptography. Annotators must not inspect page source/scripts.

## 3. Independence rules (binding)

- Annotators never see each other's records, detector output, or adjudications
  before submitting their own. Pooled imports go only to the adjudication pool.
- Original submissions are never edited. Corrections = new export from the owner
  with the discrepancy explained to the coordinator (ingest keeps every file).
- Missing/uncertain stays missing: empty BPM, `cannot_determine`, low confidence
  are valid, expected outputs — never fill from another field or from algorithm output.

## 4. Calibration gate (Phase 1)

Each annotator completes all 12 Tier-S tracks in calibration mode, exports JSON,
and the coordinator runs:

```
python tests/stage10_calibration.py --annotations <calib-export.json> --out calib-report.json
```

**PASS requires:** ≥11/12 completed; perceived BPM within 2% on ≥10; tonic
pitch-class correct ≥10; mode correct ≥9 (criteria in the scorer). Known Tier-S
answers carry perceived BPM + key only (all major/minor) — store-BPM judgement
cannot be calibrated there and is instead checked via main-batch agreement on
`store_convention_bpm`. A FAIL annotator re-reads the guidelines §1–§5/§12,
discusses *procedure* (not answers) with the coordinator, and re-calibrates;
their first calibration export is kept in the inbox either way.

## 5. Recording, backup, ingest (Phases 2–5)

- Annotators export after every session (`Export my JSON`); filenames
  `stage8-annotations-<annotator-id>.json`. Treat browser storage as scratch —
  the export is the record.
- Coordinator backs up **every** returned file on receipt, before any analysis:

```
python tests/stage10_ingest.py --files <export1.json> <export2.json> ...
```

  Ingest copies bytes to `evaluations/annotations-inbox/` under a SHA-256 name,
  appends to `ingest-manifest.json`, counts valid/invalid records, and never
  overwrites. Re-ingesting the same file is a reported no-op.
- Weekly (and at each phase gate) regenerate the closeout artifacts from the
  inbox files:

```
python tests/stage9_closeout.py --annotations <inbox files...> \
    --adjudications <adj exports...> --detector-rows <stage7 artifact>
python tests/stage9_agreement.py --annotations <...> \
    --corpus-manifest evaluations/stage7-corpus-manifest.json --out evaluations/stage9-agreement-report.json
```

  Progress (`stage9-annotation-progress.json`) reports separately: 0/1/2+
  annotator tracks, tracks requiring adjudication, tracks fully adjudicated.
  A track is never "complete" on one annotator.
- **Recovery:** browser refresh/crash loses nothing already saved (localStorage,
  keyed by annotator ID; re-enter the ID to resume — revisit restores saved
  values). A lost browser profile loses unsaved work: hence export-per-session.
  Partial/corrupt exports fail ingest parsing loudly and are kept as-is for the
  annotator to re-export; the coordinator never repairs label fields by hand.

## 6. Adjudication (Phase 5)

Coordinator pools disagreements (`tracks_requiring_adjudication` from closeout).
The adjudicator imports both annotators' exports (read-only pool), loads originals
per track, and records final perceived BPM / final key / consensus or unresolved /
confidence / reasoning in the UI panel. Validation (`stage9_adjudication.py`,
run inside closeout) rejects adjudications referencing non-existent originals,
missing reasoning, or unresolved-with-final-label. Genuinely ambiguous tracks end
`unresolved` — that is a result, not a failure.

## 7. Known limitations of this batch (do not over-claim)

- Genre cells are 6–17 tracks: **no genre-level generalisation** from this batch
  alone (Drum & Bass: 14; watch halftime interpretation there specifically).
- Modal-flavour tracks in the 200: **2** (corpus-wide only 11 vs a ≥40 target).
  This batch cannot evaluate modal key detection.
- Store-BPM targets exist only where annotators independently judged them
  (`store_convention_bpm`); coverage will be partial and must be reported as such.
- If stronger genre/modal evidence is later required, propose a **separate
  extension batch** sampled from the 339 unselected dev+validation tracks
  (confirmation stays excluded), as a new versioned manifest — never by editing
  this selection.
