# Coordinator Handoff — External Execution Package (Phase 17)

*Everything a human coordinator needs to start the campaign without reading
the full history. The coding agent is blocked on exactly one thing: people.
Nothing below requires new code.*

## You need (before anything else)

- **Annotator A** and **Annotator B**: two different people, each with their
  own browser profile/machine. They must never see each other's answers.
- **Adjudicator**: a third person (not A or B for tracks they annotated).
- **You (coordinator)**: may be a fourth person; you never edit labels.

## Send these (ready-made texts: `RECRUITMENT.md`)

1. The verbatim brief in RECRUITMENT.md to A and to B **separately**
   (change only the pseudonymous ID). Include the guidelines file
   (`../STAGE8_ANNOTATION_GUIDELINES.md`, version `bmd-annotation-guidelines-v2`).
2. The adjudicator brief to your adjudicator.

## Setup (30 minutes)

1. Persistent audio already staged + hash-verified:
   `../../annotation_campaign/audio/` (200 MP3s) and `calibration/` (12 WAVs)
   in this repo. Integrity evidence: `reports/integrity-report.json`.
2. Copy `tests/stage8_annotate.html` into the audio dir; serve it:
   `python -m http.server 8734` there. Annotators load the manifest snapshot
   from `manifests/stage8-sampling-manifest.json` via the file picker.
3. Keep the identity↔pseudonym map **outside** this repository.

## Sequence (gates — do not skip)

1. **Calibration:** each annotator submits **two** calibration exports
   (separate files, ≥48 h apart recommended). Ingest each on arrival, then:
   `python tests/stage10_calibration.py --annotations attempt1.json attempt2.json --require-passes 2 --out reports/calibration-gate.json`
   Both annotators must show `qualified=True`. FAIL → retest policy in
   README (one retest ≥7 days; all attempts preserved).
2. **Pilot (10 tracks):** track IDs are listed in `README.md`. Both annotate
   independently → agreement review (`stage9_agreement.py`). Serious problems
   → stop, fix guidelines (new version), repeat. **You explicitly approve
   before main work.**
3. **Main (200 tracks × 2):** export-per-session →
   `python tests/stage10_ingest.py --files <exports>` same day →
   `python tests/stage9_closeout.py --annotations <inbox files> --adjudications <adj files>`
   weekly. Progress counts are in `stage9-annotation-progress.json`.
4. **Adjudication:** every track in `tracks_requiring_adjudication` gets an
   adjudication or an explicit unresolved (see HANDBOOK.md).
5. **Evaluation:** `stage9_human_evaluation.py` per HANDBOOK.md — perceived vs
   store BPM always separate; denominators always printed.

## What "done" looks like

400 ingested records + adjudications in `../annotations-inbox/`, closeout
artifacts regenerated, agreement report computed (≥10 paired tracks or it
correctly refuses), evaluation JSON with real denominators. Until step 1
finishes, every report correctly says `pending_human_annotations` / 0/200 —
that is the system working as designed, not a failure to hide.

## Blockers this handoff cannot remove

Only people. No code, threshold, or document change substitutes for
independent human listening judgement.
