# BMD Stage 10 Report — Human Annotation Execution & Ground Truth Collection

*Operational outcome: **the annotation programme is fully prepared and
tool-verified end-to-end, with zero human annotations collected** (no
annotators are available in this environment, and none were simulated).
Software completed ≠ human work completed. No production detection code
changed; no commits/tags/pushes.*

## Executive summary

Stage 10 turned the Stage 9 tooling into an executable programme: a written
execution plan with roles/workload/backup procedure, an objective calibration
gate, guideline-version stamping, a non-overwriting ingest/backup path for
returned exports, and adjudication progress categories in closeout. A
synthetic end-to-end dry run (ingest → agreement → adjudication → separated
detector-vs-human evaluation) proves the machinery. **Every human-dependent
step — calibration by real annotators, the 400 main-batch records (2 × 200),
adjudications, agreement statistics, and detector-vs-human numbers — remains
pending by exactly the missing humans.**

## Starting state (verified)

- HEAD `9416491` on `main`; uncommitted Stage 6–9 tree preserved untouched
  except for this stage's additions; no resets/cleans.
- Searched repo, Downloads, and `%TEMP%` for annotation exports: the only
  candidates are synthetic smoke fixtures (`smoke-annotator`, `smoke-B`,
  `adj-1` in `%TEMP%`) from earlier tooling tests — explicitly **not human
  data**, never imported into any evaluation artifact.
  `evaluations/stage9-annotation-progress.json`: 0/200 at stage start.
- E1 intact (`_apply_e1_swap` ×3 references; recompute 129→153, 24/0, CI
  [15,33] on the frozen confirmation artifact). Key detector untouched.
- Calibration audio `s6-0000…0011.wav` exists only in
  `%TEMP%\bmd-stage6-corpus` (outside the repo) — flagged as a coordinator
  prerequisite in the plan; if that directory is wiped, calibration cannot run.

## MCP usage (actual)

- **Serena:** in-app connector unavailable; server verified over HTTP MCP
  protocol (initialize → initial_instructions → serena_repl session): project
  `BMD-main-final` active, symbol lookup returned `detect_bpm_detailed`
  (`audio_core.py:788`), `_apply_e1_swap` (`:352`), memories listed/read.
  No restart. A bare HTTP response was not treated as proof — tool calls were.
- **Playwright:** used for the annotation-UI smoke test below.
- **Context7 / Sentry / GitHub MCP:** not needed/used this stage.

## Annotation infrastructure verified

Blind UI (no detector predictions or reference labels in page/export;
forbidden-literal tests), calibration mode with reveal-after-save, session
persistence/resume by annotator ID, revisit-restore, conflict-aware import
(own records never silently overwritten; others' go to the read-only
adjudication pool), adjudication panel with originals preserved, record and
adjudication validation, agreement analytics with <10-paired guard,
closeout artifact regeneration, separated-target human evaluation.

Browser smoke (Playwright, local server): page loads blind; store-BPM (§12)
and adjudication fields render; start-session, calibration toggle, and
resume-after-reload (same annotator ID) all work; no new console errors
(1 pre-existing favicon 404).

Honest blindness limit (unchanged): calibration known-answers ship in the
sampling manifest and are in page memory before reveal; protection against a
devtools-inspecting annotator is procedural. Documented in the plan §2.

## Calibration

- **Completed by humans: 0.** Prepared: 12 Tier-S tracks (perceived BPM +
  key known answers; all major/minor, BPM 126–128, tonics C–F).
- New gate `tests/stage10_calibration.py`: PASS requires ≥11/12 completed,
  ≥10 perceived BPM within 2%, ≥10 tonic pitch-class, ≥9 mode. Unit-tested
  (perfect fixture PASS; wrong-tempo FAIL; main-batch rows ignored).
- Limitation: Tier-S answers carry no store-convention BPM and no modal keys,
  so store-BPM judgement and modal identification **cannot** be gated by
  calibration; they are assessed via main-batch agreement.

## Collection progress (actuals)

| Metric | Count |
|---|---|
| Tracks selected | 200 (104 dev + 96 validation) |
| Human annotation records | **0** |
| Tracks with ≥1 / ≥2 annotators | 0 / 0 |
| Calibration completions (human) | 0 |
| Adjudications | 0 |
| Tracks requiring adjudication | 0 (none paired yet) |
| Tracks fully adjudicated | 0 |

## Agreement / adjudication / evaluation

All correctly **pending**: agreement refuses below 10 paired tracks;
`stage9-detector-evaluation.json` stays `pending_human_annotations` with 0
labelled tracks. No detector number vs. human labels is claimed, for either
target. The full pipeline was exercised only on synthetic in-memory/tmp
fixtures (12-track dry run: half/double splits detected → adjudication
resolves → perceived and store exact-rates computed separately), which count
as zero human data.

## Data integrity additions (this stage)

- `guideline_version` stamped by the UI (`bmd-annotation-guidelines-v2`),
  schema + validation support, backward-compatible with pre-Stage-10 records.
- `tests/stage10_ingest.py`: SHA-256-named, never-overwrite backups into
  `evaluations/annotations-inbox/` with an append-only ingest manifest;
  invalid records counted/reported, never edited; re-ingest is idempotent.
  Unit-tested for backup preservation, dedupe, and invalid counting.
- Closeout progress now reports `tracks_requiring_adjudication` and
  `tracks_fully_adjudicated` alongside the 0/1/2+ annotator counts.
- Recovery model (tested where machine-checkable): browser refresh/resume
  (Playwright-verified), duplicate submissions (hash dedupe + agreement
  duplicate detection), invalid records (validation at ingest and closeout),
  partial exports (fail loudly, kept as-is). Missing-audio handling is a
  coordinator setup prerequisite (plan §2), not machine-verifiable here.

## Representativeness (Phase 8)

- Genres: 15 cells of 6–17 tracks → **no genre-level claims** supportable
  (Drum & Bass/halftime: 14 tracks — the population to watch first).
- Modal-flavour tracks in the 200: **2** (corpus-wide 11 vs ≥40 target) —
  this batch cannot evaluate modal key detection.
- 219-track parallel-tier (analyst-minor vs store-major) convention split
  remains a human-adjudication question.
- Extension path (documented, not executed): new versioned manifest from the
  339 unselected dev+validation tracks, confirmation excluded, original 200
  preserved.

## Execution plan

`evaluations/STAGE10_ANNOTATION_PLAN.md`: roles (2 annotators + adjudicator +
coordinator), workload estimate (~10–20 h per annotator + calibration),
launch/setup steps, independence rules, calibration gate commands,
export-per-session/backup/ingest cadence, recovery model, adjudication flow.

## Tests

- New `test_stage10.py`: 11 units OK (calibration gate, guideline version,
  ingest backup/dedupe/invalid, progress categories, synthetic E2E).
- Full Python suite: **509 OK (15 skipped)** (Stage 9's 498 + 11 new).
  JS suite: **135/135 pass**.
- Playwright UI smoke: pass (above).

## Outstanding human work (exact remaining list)

1. Coordinator setup (plan §2): assemble corpus+calibration audio, recruit
   annotator A/B + adjudicator.
2. Calibration ×2 annotators (12 tracks each) → gate PASS/FAIL per annotator.
3. Main batch: 400 records (200 tracks × 2 independent annotators), exported
   per session and ingested on receipt.
4. Agreement report → adjudication of every disagreement (or explicit
   unresolved) with originals preserved.
5. Detector-vs-human evaluation vs. perceived **and** store targets, reported
   separately with coverage (store coverage will be partial by design).

## Stage 11 recommendation

Do not start algorithm work. Staff the human pass exactly as planned; the
first Stage 11 milestones are calibration PASSes and batch-1 paired counts —
not new metrics. Only with adjudicated human labels in hand should anyone
ask whether E1 helps perceived tempo, how the 219-track tier split resolves
per track, or whether a modal/genre extension batch is worth sampling.
