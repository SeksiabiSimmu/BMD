# BMD Annotation Campaign — Recruitment & Onboarding Pack (Phase 16)

*Ready-to-send materials. The coding agent prepared these; it cannot recruit
or impersonate the humans. Campaign needs ≥3 distinct people in annotator/
adjudicator roles (coordinator may double as adjudicator only for tracks
neither A nor B annotated with that person — simplest: 4 people).*

## Coordinator brief (send to the coordinator)

You run the campaign; you never edit annotator labels. Setup follows
`README.md` (persistent audio dir + UI page). Your loop per returned export:
ingest same-day (`stage10_ingest.py`), verify manifest, regenerate progress
(`stage9_closeout.py`), report counts (0 / 1 / 2+ annotators; requiring /
fully adjudicated). You own: calibration gating, pilot review gate,
adjudication queue, and the final evaluation run. Backups live in
`evaluations/annotations-inbox/` (append-only, SHA-256 named) — never delete
or "fix" a backed-up file; corrections are new exports from the owner.

## Annotator brief — send verbatim to Annotator A and (separately) Annotator B

> Thank you for helping label a 200-track music dataset for detector validation.
> You will listen and judge tempo and musical key/key-centre by ear, in a blind
> tool that shows no existing labels or computer predictions. There are no wrong
> guesses to hide: "cannot determine", low confidence, and genuinely ambiguous
> are correct, expected answers — a forced guess corrupts the data.
>
> **Your ID is `annotator-A`** (yours: `annotator-B`). Use the same pseudonym in
> every session; never write your real name into the tool or exports.
> Sessions: your own browser profile/machine, alone. Do not discuss tracks or
> answers with the other annotator or look at anyone else's labels before you
> have submitted your own export. Do not inspect the page's source/scripts.
>
> Steps: (1) Read `STAGE8_ANNOTATION_GUIDELINES.md` (version
> `bmd-annotation-guidelines-v2` — the tool stamps it into your records).
> (2) Calibration: complete all 12 tracks in calibration mode, export JSON,
> send to the coordinator. You need **two passing calibration submissions**
> (each: ≥11/12 done, ≥10 tempo within 2%, ≥10 tonic, ≥9 mode) before main work.
> (3) Main work in sessions of ≤25 tracks: Export JSON after **every** session
> and send it to the coordinator the same day — your browser storage is scratch,
> the export is the record. (4) Judge perceived tempo first; fill the optional
> store-convention BPM only if you can judge catalogue convention independently.
> Never copy one field from another.
>
> Time: roughly 10–20 hours total across sessions, at your pace. Say so if audio
> won't play or a track is unusable — mark it, don't force it.

## Adjudicator brief

You resolve disagreements only. You receive both annotators' original exports
(coordinator pools them; originals are read-only in the tool). For each queued
track you listen, inspect both originals with their confidences, and record:
final perceived BPM, final key, consensus **or unresolved**, confidence 1–5,
and a one-line reason. Unresolved is a legitimate outcome for genuinely
ambiguous material — do not force a label. You must not adjudicate tracks you
annotated yourself. Your decisions are stored separately and never overwrite
the originals.

## Quality requirements (all roles)

- Independence: no cross-visibility before submission; no detector predictions
  or store/analyst labels in the annotation environment.
- Calibration: two PASS submissions per annotator (gate in
  `tests/stage10_calibration.py`: ≥11/12, ≥10 BPM≤2%, ≥10 tonic, ≥9 mode).
  FAIL → guideline re-read → one retest; all attempts preserved; second FAIL
  = not qualified (recruit a replacement; never lower the gate).
- Pilot gate: after both qualify, 10 paired pilot tracks are reviewed
  (agreement report) before the main campaign proceeds. Pilot problems stop
  the line: document cause, issue new guideline version if needed, decide
  re-annotation explicitly, repeat pilot.
- Honesty: uncertainty, ambiguity flags, and low confidence are data. Prior
  knowledge of a track must be declared in the tool.

## Privacy & data handling

- Pseudonymous annotator/adjudicator IDs only in `./*.json` exports; no names,
  emails, or personal data in project artifacts. Coordinator keeps the
  identity↔pseudonym map outside the repository (not committed, not ingested).
- Audio is copyrighted catalogue audio: work from the local persistent copy,
  never upload tracks or exports to third-party services, never redistribute.
- Exports are backed up by SHA-256 ingest into `evaluations/annotations-inbox/`
  (inside the working tree only). Do not commit audio; exports contain labels
  and pseudonyms only.

## Session completion checklist (annotators, every session)

- [ ] ≥1 track listened to completion (or marked unusable with reason)
- [ ] Prior-knowledge declared per track; confidence set honestly
- [ ] Export JSON downloaded (`stage8-annotations-<id>.json`)
- [ ] Export sent to coordinator the same day
- [ ] (Coordinator) ingest run; manifest entry checked; progress snapshot regenerated

## Progress reporting (coordinator, weekly)

Tracks with 0 / 1 / 2 annotators, requiring adjudication, fully adjudicated,
explicitly unresolved, invalid/unusable — from
`evaluations/stage9-annotation-progress.json` after each closeout. A track is
never reported "complete" on one annotator.
