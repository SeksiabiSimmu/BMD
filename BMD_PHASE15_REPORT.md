# BMD Phase 15 Report — Human Ground Truth & Real-World Validation

*Validation-first phase. Dataset and tooling are prepared and verified;
real-audio cross-runtime parity is measured; **human annotations remain
0/200 because no annotators are available in this environment** — so no
human agreement, adjudication, or detector-accuracy-vs-humans result exists
yet, and none is claimed. No detector code/thresholds changed; no commits.*

## Dataset status (verified fresh, not assumed)

- Git HEAD `9416491`; Stage 6–14 tree preserved. Searched repo, Downloads,
  and `%TEMP%` for annotation exports: **none exist** (only earlier synthetic
  smoke fixtures). `evaluations/annotations-inbox/` does not exist;
  progress: 0 tracks annotated, 0 calibration, 0 adjudications.
- Persistent corpus re-verified (Phase 11/13 staging): 200/200 MP3s +
  12/12 calibration WAVs hash-verified in
  `evaluations/annotation_campaign/reports/integrity-report.json`.
- Characterization (`scripts/phase15_dataset.py` →
  `reports/dataset-characterization.json`, test-pinned): 16 genres
  (6–17 tracks each; Drum & Bass 14), store-BPM median 128 (range 1–188
  excl. one `0` missing-sentinel track `4149415`; bands: <90:15, 90–119:20,
  120–139:122, 140–174:40, ≥175:3), ~19.9 h audio, store-key families
  194 major / 6 minor vs analyst tier 83 major / 90 minor / 2 modal / 25 other
  (the store-major convention again), modal-flavour tracks 2.
  Store/analyst labels are sampling strata, **not** ground truth.
- Provenance/licensing: Stage 7 Beatport-sourced corpus; audio lives only in
  the sibling persistent dir (never committed); manifests carry hashes.
  Swing/half-double/tempo-changing/difficult material exists in the selection
  via its patterns/genres, but human difficulty labels await annotators.

## Annotation & adjudication readiness

- Handbook consolidated: `evaluations/annotation_campaign/HANDBOOK.md`
  (guidelines → plan → onboarding → schema, exact commands, adjudication steps).
- Independence supported by the blind UI + pooled-import design (Stage 9/10);
  calibration gate and retest policy ready (Stage 10/11). **No annotator has
  been recruited; calibration/pilot/main counts are all exactly 0.**
- Adjudication workflow (originals preserved, reasoning/confidence/unresolved
  required) is implemented and synthetic-tested; with zero disagreements it
  has processed zero real cases.

## Evaluation framework status

`stage9_human_evaluation.py` + agreement/closeout remain the evaluation path
(perceived vs store BPM separate; key independent; ambiguous-split excluded
from denominators but counted; <10-paired guard). With 0 labels every output
is correctly `pending_human_annotations`. **No BPM/key accuracy vs humans is
reported** — denominators would be zero.

## Real-audio cross-runtime parity (WP6 — measured, labels not required)

First 30 sampling tracks, production Python vs portable JS
(`scripts/phase15_real_parity.py` + `.js` →
`evaluations/real-audio-parity-report.json`; decode via production
ffmpeg path, 0 decode failures):

| Comparison | Agreement |
|---|---|
| BPM JS vs Python window (whole 50 s segment) | 24/30 |
| BPM JS vs Python production (multi-window + E1) | 24/30 |
| BPM JS vs Python on identical first-30 s input | **28/30** |
| Key JS vs Python Goertzel fallback | **30/30** |
| Key JS vs Python production (HPCP+EDMA) | 9/30 |

Disagreement investigation (all 6 BPM cases traced):
- 4 cases: Python slices 50 s segments into two 30 s windows and aggregates;
  JS reads one whole-segment window. At identical 30 s input JS matches
  Python's window reading exactly (verified 6/6 on the disagreeing subset).
- 2 cases (`6235742`, `297129`): Python's E1 swap fires on the 30 s slice
  aggregate (280→140, 184→92; `e1_applied=True`, ambiguity `half-time`) —
  JS deliberately has no E1, so raw window readings agree (280/280, 184/184).
- Key: JS faithfully reproduces the fallback; production HPCP frequently
  refuses (13/30 `None`) where fallback answers — an algorithm difference,
  not a port bug. JS vs production 9/30 is refusal-policy divergence.
- Latency (means): JS BPM+key ~50 ms/track vs Python ~1705 ms/track
  (incl. ffmpeg decode in the Python figure's timing window start) — JS is
  the faster prototype; production authority unchanged regardless.

These are **runtime-agreement** numbers on real audio. They say nothing
about accuracy vs perceived tempo or true key — that still requires humans.

## Tests

- New `test_phase15.py` 3 OK (characterization builder incl. zero-sentinel
  handling; committed characterization ==regenerated; parity report schema).
- Full Python suite: **542 OK (15 skipped)** (539 + 3; note the suite ran
  before a one-line assertion correction in test_phase15, whose targeted
  re-run is green — count unchanged).
- JS suite: **141/141 pass**. Playwright: no UI changes this phase; prior
  passes stand (persistent-dir serve re-verified in Stage 11 re-issue).
- Serena: HTTP MCP used (facade reference check `analyse_segments` →
  `helper.py:729`).

## Remaining limitations & exact remaining work

1. Recruit coordinator + Annotator A + B + adjudicator (≥3 distinct people).
2. Calibration PASS ×2 → 10-track paired pilot → agreement review.
3. Main campaign 400 records with per-session ingest; adjudicate disagreements.
4. Only then: perceived/store BPM accuracy, key accuracy, confidence
   calibration, genre breakdowns — all currently **not supportable**.
5. Dataset thin cells persist (genres 6–17, modal 2, DnB 14, one zero-BPM
   store sentinel); extension batch available from 339 unselected dev/val
   tracks under a new versioned manifest when needed.

## Phase 16 recommendation

Staff the humans. The first Phase 16 milestone is unchanged: 10 paired pilot
tracks, quality-reviewed agreement, then the 400-record campaign. Detector
improvement work (confidence calibration, fusion, key hearing) becomes
legitimate only against the adjudicated labels this phase could not collect.
