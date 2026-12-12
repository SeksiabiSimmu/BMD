# BMD Stage 9+10 Combined Report

*Combined 2026-12-10 from BMD_STAGE9_REPORT.md (Stage 9, incl. its 2026-12-10 verification addendum) followed by BMD_STAGE10_REPORT.md (Stage 10). Both source reports are preserved unchanged alongside this file; content below is concatenated verbatim under section dividers. Headline outcome common to both stages: tooling complete and verified, human annotations still 0/200 pending real annotators.*

---

# BMD Stage 9 Report — Human Annotation Execution & Ground-Truth Qualification

*Operational outcome: **zero human annotations were collected** (no annotators
are available in this environment, and none were simulated). Everything that
can be completed without humans was completed and verified; every
human-dependent result below is explicitly pending. No production code changed,
no commits/tags/pushes.*

## Executive summary

The annotation system is operational end-to-end (blind tool with calibration
mode, adjudication mode, conflict-aware import; validated schema; agreement
analytics with insufficient-data guards; partition-locked benchmark), and the
219-track systematic tier disagreement was characterized further. **Human
validation remains outstanding** by exactly the human step itself.

## Starting-state verification

- HEAD `9416491` on `main`, in sync; production diff vs HEAD empty throughout.
- Stage 7 corpus manifest SHA-256 recomputed — **matches** the partition
  manifest record; partitions disjoint/complete (309/230/241); spot audio hash
  matches. Stage 8 sample verified disjoint from confirmation (0 overlap).
- Searched repo, `%TEMP%`, and Downloads for supplied annotation files: none
  exist (only my Stage 8 smoke-test export — a synthetic tooling fixture,
  explicitly not counted anywhere).

## Collection progress (actuals)

| Metric | Count |
|---|---|
| Unique tracks selected (sampling manifest) | 200 (104 dev + 96 validation) |
| Unique tracks with ≥1 completed human annotation | **0** |
| Total human annotation records | **0** |
| Tracks with ≥2 independent annotators | 0 |
| Calibration completions (human) | 0 (exercise built, tool-verified) |
| Adjudications completed | 0 |
| Unresolved | 200 selected, none annotated |
| Unusable audio | 0 known |

## Annotation quality

Agreement tooling (`tests/stage9_agreement.py`, extending Stage 8): BPM bands
(exact / ±1 BPM / ±2% / ±5% / half / double / other on log-ratio grounds),
tempo-stability and tempo-change agreement, tonic circular distance, mode
Cohen's κ, Fleiss' κ for multi-rater nominal fields, accuracy CIs by track
bootstrap, modal-family and ambiguity/modulation agreement — all behind the
Stage 8 guard (**<10 paired tracks → no statistics reported**). Unit tests
(15 in `tests/test_stage8.py`) cover band classification, guards, validation,
and anomaly fixtures. **Empirical agreement: pending** (0 paired tracks).

## Systematic disagreement analysis (the 219 parallel conflicts)

From `stage7-reference-tier-comparison.json` (Stage 8 taxonomy, verified):
agree 79 (incl. 71 enharmonic-only), **parallel 219 — every one in the same
direction: analyst label minor, store label major, same tonic** — unknown-label
281, other 115, relative 49, fifth 19, modal-vs-major/minor 11, semitone 7.
Interpretation supported by the data: this is a *convention* split, not random
error (a one-directional flip across 219 tracks cannot be noise). Plausible
causes, in order: (1) the store field defaults/describes the relative-major
centre while analysts label the minor tonic (or vice versa); (2) genuinely
ambiguous relative loops where either centre is defensible. **Which is right
per track is exactly what the pending human pass must answer**; no universal
correction rule is inferred from the 219 cases, and neither tier is selected
by detector score.

## Modal coverage

Human-labelled modal tracks: **0**. Source flavour labels: 11 tracks
(phrygian 2, mixolydian 5+1, dorian 1, lydian 1, phrygian-major 1) vs the ≥40
target — **target not met** (documented gap). Tier-S synthetic modal evidence
remains synthetic-tier only; the Stage 6 cross-tier falsification stands
(constructed templates separated synthetic modal but not real modal audio).

## Reference-tier qualification

Pending human labels, by design: `stage9-reference-tier-comparison.json`
preserves both tiers unmerged and marks the human tier `pending`. No tier is
qualified as authoritative; the sample (200 selected, 0 annotated) cannot
qualify either yet.

## Detector evaluation

**Pending** (`stage9-detector-evaluation.json`: `pending_human_annotations`,
0 labelled tracks). No detector was run against human labels, because none
exist; commercial-tier Stage 7 dev numbers remain the only real-corpus
references and are labelled as such everywhere they appear.

## Confirmation protection

The 241-track confirmation partition remains **untouched**: sampling drew only
from dev+validation (overlap asserted = 0 in tests), the Stage 8/9 benchmarks
reject confirmation ids by construction, and no evaluation log touches it.

## Production integrity

- Production files changed: **none** (empty diff vs HEAD).
- Detector behaviour changed: **no** (synthetic 48/52 BPM + 36/36 key reproduced
  on identical code in earlier stages; Stage 9 added no production code).
- Tests: full suite **426 OK (skipped=3)** incl. new Stage 9 units (15) —
  production baseline unchanged.
- CI: not run (push prohibited); HEAD remains CI-green `9416491`.
- Commits/tags/pushes: **none**.

## Limitations

1. **No human annotators were available** — the binding constraint of this stage.
2. Blindness is tool-enforced (no labels in DOM/payload/export, verified) but
   annotator independence ultimately rests on operational procedure (separate
   sessions/people), which only a real collection can demonstrate.
3. Modal and genre cells remain thin in every real tier.
4. Tier GT noise (99% verbatim disagreement) caps any commercial-tier accuracy
   claim until human adjudication exists.

## Verification addendum (2026-12-10, human-ground-truth Stage 9 rerun)

The report above is preserved as-is; two of its claims are stale against the
current tree and are corrected here:

- "Production diff vs HEAD empty" — **no longer true**: the working tree
  carries uncommitted Stage 6–8 production changes vs HEAD `9416491`
  (notably E1 in `app/helper/audio_core.py`). That is the documented Stage 8
  checkpoint state, not Stage 9 damage; this rerun changed no production code.
- "Full suite 426 OK (skipped=3)" — superseded; see the rerun's logged
  full-suite result in `BPM_KEY_AUDIT.md` ("Stage 9 (human ground truth)
  addendum"). Targeted re-verification: test_stage8 15 OK,
  test_bpm_e1_candidate 35 OK, test_agreement_pins 3 OK, synthetic audit
  BPM 48/52 + key 36/36, E1 recomputed 129→153 (24/0, CI [15,33]).

What this rerun added (gaps the first pass left): separate
perceived-tempo vs store-convention BPM capture (UI/schema/guidelines),
adjudication validation+summary code (`tests/stage9_adjudication.py`),
detector-vs-human evaluation with separated targets
(`tests/stage9_human_evaluation.py`), reproducible artifact generation
(`tests/stage9_closeout.py`, artifacts regenerated), HTML fixes
(calibration stepping, revisit-restore, audio filename fallback), and
strengthened record validation. New units: `tests/test_stage9.py` (19).
Human annotations remain **0/200** — no annotators were available and none
were simulated; all human-dependent results above stay pending.

## Stage 10 recommendation

Execute the human pass exactly as prepared: calibration (12 Tier-S tracks,
revealed-after-submit) → two independent annotators × 200 sampled tracks →
agreement report (now computable) → adjudication of disagreements with
originals preserved → tier qualification report → only then detector-vs-human
evaluation on the labelled subset. Keep confirmation (241) locked until a
frozen final configuration exists. Algorithm work should resume only where
human evidence identifies a measurable, reproducible problem.


---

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
