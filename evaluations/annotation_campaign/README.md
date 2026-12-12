# BMD Annotation Campaign — Onboarding (Stage 11)

*Persistent campaign workspace. Guidelines: `../STAGE8_ANNOTATION_GUIDELINES.md`
(version `bmd-annotation-guidelines-v2`). Execution plan: `../STAGE10_ANNOTATION_PLAN.md`.
Integrity of staged audio: `reports/integrity-report.json`.*

## Layout

| Path | Contents |
|---|---|
| `calibration/` (in repo) | 12 Tier-S WAVs staged from `%TEMP%\bmd-stage6-corpus`, SHA-256 verified |
| `manifests/` (in repo) | Snapshots: sampling, corpus, partition manifests |
| `reports/` (in repo) | `integrity-report.json`; campaign reports go here |
| `../../annotation_campaign/audio/` (sibling of repo, **not in git**) | The 200 main-batch MP3s, hash-verified copies; `%TEMP%` originals untouched |
| `../annotations-inbox/` (in repo) | Ingested export backups + ingest manifest (Stage 10) |

To run the UI: serve the audio directory (sibling `annotation_campaign/audio/`
plus this repo's `tests/` page copied in, or serve both) — simplest: copy
`tests/stage8_annotate.html` into the audio dir, run
`python -m http.server 8734` there, and load the sampling manifest snapshot
from `manifests/` via the file picker. Calibration WAVs live in `calibration/`;
either serve that dir too or use the UI's audio file picker for the 12 WAVs.
Filenames are bare (`<track_id>.mp3`, `s6-XXXX.wav`) — do not rename.

## Roles & independence (binding)

- **Annotator A** and **Annotator B** are different people. Neither is the
  adjudicator for tracks they annotated. The **coordinator** manages files and
  runs ingest/closeout; the coordinator **never edits submitted labels**.
- Separate sessions: each annotator uses their own browser profile/machine and
  pseudonymous ID (`annotator-A` / `annotator-B`). No annotator sees the other's
  records, detector predictions, reference labels, or adjudications before
  submitting their own. Pooled imports go only to the adjudication pool in the UI.
- If fewer than 3 distinct people (A, B, adjudicator) are available, say so before
  starting — independence claims cannot be made and the campaign must be labelled
  single-annotator/pilot-only until staffing is fixed.

## Calibration (before any main-batch work)

1. Each annotator independently completes all 12 calibration tracks in the UI's
   calibration mode (answers reveal only after each save; do not inspect page
   source/scripts — known-answers ship in the manifest and blindness there is
   procedural).
2. Export JSON after finishing (`stage8-annotations-<id>.json`) and hand it to
   the coordinator. Exports are also the backup — browser storage is scratch.
3. Coordinator backs up via ingest, then runs the gate per annotator.
   **Phase 16 rule: two successful passes required** — submit the calibration
   twice as two separate exports (second pass after the first is scored;
   coordinator records dates; recommend ≥48 h spacing since answers reveal
   after attempt 1, which weakens the second pass as evidence — recorded
   honestly, gate unchanged):

   ```
   python tests/stage10_ingest.py --files <attempt1.json> <attempt2.json>
   python tests/stage10_calibration.py --annotations <attempt1.json> <attempt2.json> \
       --require-passes 2 --out evaluations/annotation_campaign/reports/calibration-gate.json
   ```

   **Per-attempt PASS:** ≥11/12 completed, ≥10 perceived BPM within 2%, ≥10 tonic pitch
   class, ≥9 mode. **Qualified:** ≥2 PASS attempts (scorer prints `qualified=`).
   Both annotators must be qualified before the main batch.
4. **Retest policy:** after a FAIL attempt, at most one retest, after ≥7 days
   and a full guideline re-read. All attempts are preserved in the inbox;
   retest reports are flagged (same-track answers were revealed during
   attempt 1, so a retest pass is weaker evidence — recorded honestly).
   A second FAIL means not qualified; the coordinator recruits a replacement
   annotator rather than lowering the gate.
5. If calibration audio is unplayable/meaningless on the annotator's setup,
   stop and tell the coordinator — document it; never force a label.

## Pilot batch (first quality checkpoint)

The first 10 batch-1 tracks in sampling-manifest order:
`103857, 997069, 6235742, 4299047, 868240, 2047805, 3139360, 5622199, 4510650, 4805277`
(Breaks ×3, Deep House ×2, Drum & Bass ×3, Dubstep ×2).

Both annotators label these 10 independently (after passing calibration),
export, coordinator ingests + runs agreement review (perceived/store BPM,
half/double, key/mode, confidence, ambiguity). Pilot problems → stop, fix
guidelines (new version), decide + document whether pilot records need
re-annotation, repeat pilot if needed. Pilot results are never used for tuning.

## Main campaign cadence

Per session: annotate ≤25 tracks → export JSON → coordinator ingests the same
day (`stage10_ingest.py`), checks the ingest manifest, and regenerates progress
(`stage9_closeout.py` over inbox files). Progress is reported as 0 / 1 / 2+
annotator tracks and requiring/fully adjudicated — one annotator never counts
as a completed track. Target: 400 records, then adjudication, then evaluation.

## Data handling

Pseudonymous IDs only; no personal data in exports. Originals are immutable:
corrections come only from the record's owner as a fresh export. Coordinator
scripts (`stage10_ingest`, `stage9_closeout`) never modify backed-up files.
