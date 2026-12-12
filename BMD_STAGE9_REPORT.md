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
