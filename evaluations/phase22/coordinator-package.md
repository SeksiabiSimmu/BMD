# Coordinator Package — BMD Human Annotation Campaign (self-contained)

*You can run the whole campaign from this file plus the linked guidelines.
No detector knowledge needed. Python remains authoritative; your job is
people + files + gates.*

## 1. Purpose & commitment

We are building a human-labelled reference set (200 music tracks, tempo +
musical key judged by ear) to measure how well BMD's automatic detectors
actually work. Two annotators label every track independently; disagreements
are adjudicated by a third person. Total annotator effort ≈10–20 h each,
at your volunteers' pace, in sessions of ≤25 tracks.

## 2. People

- **Coordinator = you.** You never edit anyone's labels.
- **Annotator A / Annotator B:** two different people, own browser/machine,
  pseudonymous IDs `annotator-A` / `annotator-B` (keep the name↔ID map
  outside the repo).
- **Adjudicator:** a third person; never adjudicates tracks they labelled.

## 3. Calibration (gate — nobody does main work before passing)

Each annotator submits the 12 calibration tracks **twice** (two separate
exports, ≥48 h apart recommended). You ingest each on arrival, then:

```
python tests/stage10_ingest.py --files <attempt1.json> <attempt2.json>
python tests/stage10_calibration.py --annotations <attempt1.json> <attempt2.json> \
  --require-passes 2 --out evaluations/annotation_campaign/reports/calibration-gate.json
```

Qualified = `qualified=True` (per attempt: ≥11/12 done, ≥10 tempo within 2%,
≥10 tonic, ≥9 mode). FAIL → one retest after ≥7 days + guideline re-read;
all attempts stay in the inbox; second FAIL = recruit a replacement —
never lower the gate.

## 4. Pilot (10 tracks, explicit approval gate)

First 10 batch-1 tracks (IDs in `../annotation_campaign/README.md`). Both
annotators label independently → you run agreement review
(`stage9_agreement.py`) and record an explicit approve/halt decision.
Problems → stop, document cause, new guideline version if needed, repeat.

## 5. Main campaign (200 tracks × 2)

Annotators export JSON **every session** and send it to you the same day.
You ingest same-day, regenerate progress weekly:

```
python tests/stage10_ingest.py --files <exports...>
python tests/stage9_closeout.py --annotations <inbox files...> --adjudications <adj files...>
```

Progress = tracks with 0 / 1 / 2+ annotators (never "complete" on one),
requiring adjudication, fully adjudicated, unresolved, unusable audio.

## 6. Adjudication

Queue = `tracks_requiring_adjudication` from closeout. Adjudicator imports
both originals (read-only pool), listens, records final perceived BPM,
final key, consensus **or unresolved**, confidence, one-line reason.
Originals are never overwritten; unresolved is a valid reported outcome.

## 7. Privacy & data handling

Pseudonyms only in exports; identity map stays outside the repo. Audio is
copyrighted: local use only, never upload or redistribute. Exports are
backed up by SHA-256 ingest (`evaluations/annotations-inbox/`, append-only);
never delete or hand-edit a backed-up file — corrections are fresh exports
from the owner with a note to you.

## 8. File delivery & integrity

Annotator → JSON export (same day) → you → ingest (SHA-256 backup + manifest)
→ closeout snapshot. Re-ingesting the same file is a safe no-op (duplicate
detected by hash). Invalid records are counted and reported, never edited.

## 9. Exact validation commands

```
python tests/stage10_ingest.py --files <exports...>
python tests/stage10_calibration.py --annotations <attempts...> --require-passes 2 --out <report>
python tests/stage9_agreement.py --annotations A.json B.json \
  --corpus-manifest evaluations/stage7-corpus-manifest.json --out evaluations/stage9-agreement-report.json
python tests/stage9_human_evaluation.py --detector-rows <artifact.json> \
  --annotations <inbox...> --adjudications <adj...> --out evaluations/stage9-detector-evaluation.json
```

Agreement refuses below 10 paired tracks; evaluation prints denominators and
keeps perceived BPM vs store BPM separate. Docs: `../annotation_campaign/HANDBOOK.md`
(full detail), `../STAGE8_ANNOTATION_GUIDELINES.md` (what to listen for).

## 10. Escalation (ambiguous/unplayable tracks)

Unplayable/corrupt audio → annotator marks `unusable_audio` with a note;
you log it in progress (never silently substitute another track).
Genuinely ambiguous tempo/key → record best judgement + alternative +
low confidence + ambiguity flag; adjudicator may leave it unresolved.
Disagreements about procedure → you decide and record it; label content is
never negotiated between annotators.
