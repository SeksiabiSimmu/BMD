# BMD Stage 6 Report — Independent Validation & Next-Generation Detection Research

*No production changes were integrated. No commits, tags, or pushes.
Supporting artifacts: `evaluations/stage6-corpus-manifest.json`,
`evaluations/stage6-annotation-summary.json`, `evaluations/stage6-bpm-results.csv`,
`evaluations/stage6-key-results.csv`, `evaluations/stage6-experiment-summary.json`,
`evaluations/STAGE6_DATASET_METHODOLOGY.md`. Temporary scripts (outside repo):
`%TEMP%\bmd-stage6-analysis.py`, `%TEMP%\bmd-stage6-artifacts.py`,
`%TEMP%\bmd-modal-tuning.py`.*

## 1. Baseline verification

HEAD `9416491` on `main`, tree clean apart from Stage 4/5 deliverables.
Serena-verified production shape: HPCP+EDMA primary in `detect_key_segments`,
KK fallback in `_key_from_blocks`, `detect_key` (KK) intact; BPM structured
pipeline (`detect_bpm_detailed`, `_aggregate_windows`, `_detect_window`)
unchanged since Stage 7. Synthetic audit reproduced this stage (BPM 48/52,
key 36/36). Frozen manifests verified: split `dedeb48f…` (316 tuning / 284
confirmation, seed 20261209), config `301cd2a6…`, GiantSteps+ audio zip
`34abdc15…`. The confirmation partition remains **spent** (Stage 2 selection
use disclosed in every result below that touches it).

## 2. Corpus provenance (R6)

- **Tier-S (built):** 368 fresh synthetic tracks (`tests/stage6_corpus.py`,
  seeds disjoint from all previous generators): edm 120, dnb 48, house 48,
  techno 48, hiphop 40 (swung), modal 64 (dorian/phrygian/lydian/mixolydian),
  plus detune (±25–50¢), sparse/bass-heavy, modulation (GT = first key), and
  relative-ambiguous overlays. Ground truth exact by construction; per-track
  SHA-256 + seeds in `stage6-corpus-manifest.json`; audio regenerable
  byte-identically, deliberately not committed. Methodology:
  `evaluations/STAGE6_DATASET_METHODOLOGY.md`.
- **Tier-R (real, fresh): not obtained — documented limitation.** GTZAN's
  public release carries genre labels only (no key/BPM ground truth);
  GiantSteps (non-plus) shares Beatport provenance with GiantSteps+ and risks
  id overlap. Neither meets the independence standard; substituting either
  would have manufactured a confirmation. A qualifying real corpus remains
  Stage 7 work (commissioned/human annotation or a disjoint licensed source).

## 3. R2 — POOL_MEAN independent confirmation: NOT ADOPTED (pre-registered bar failed)

Pre-registered bar (fixed before Tier-S results): Tier-S paired CI for
POOL_MEAN−SHIP exact accuracy must exclude 0 positively.

Tier-S (368 tracks, one decode each): SHIP = POOL_MEAN = POOL_MED at
**28.8% exact / 35.1% precision / 82.1% coverage, gained 0 / lost 0, CI [0, 0]**.
Within-stretch thirds aggregation is a true null on stationary synthetic
material (the mechanism POOL captures — temporal section diversity — is absent
by construction here, and 120 s real excerpts decode as one stretch). The
Stage 5 tuning point estimate (+10 net, CI [−0.6, +7.3]) and the spent-holdout
observation (+8 net) remain *suggestive only*; selecting POOL_MEAN on that basis
would be holdout-informed adoption, explicitly rejected. **Production pooling
unchanged (first-stretch HPCP).** Runtime overhead of pooling would be ~0 (shared
FFT), so the barrier is evidence, not cost.

## 4. R1 — BPM candidate-specific features: REJECTED

New per-candidate features (grid concentration, kick-band periodicity, third
stability) computed for primary and alternative on all 368 Tier-S tracks.
Baseline: primary exact 76.1%, primary-or-alternative 76.1% — on synthetic
material the alternative is *never* the correct one when primary is wrong
(contested-alt-better n=0), so there is nothing for a reranker to recover.
Feature diagnostics confirm why: kick periodicity is systematically *higher*
at the double-time alternative (median 1.89 vs 1.81 on primary-correct tracks) —
subdivision energy masquerades as beat evidence. Every rule in the grid
(swap on grid/kick/stability margins) is harmful or null (best: grid:0.1 → 0 swaps).
This corroborates Stage 5's tuning-partition rejection on independent data:
**production BPM arbitration retained unchanged.** (GT here is the synthesis grid
tempo; Beatport-GT tuning results are in the Stage 5 artifacts and agree.)

## 5. R4 — Modal pitch-class-set residuals: REJECTED (cross-tier falsification)

Constructed modal templates (tonic 1.0 / dominant 0.65 / scale 0.45 / off-scale
0.06 — documented constructions, not published profiles) + gap feature
(best-modal fit − best major/minor fit):

- **Tier-S:** gap separates strongly (modal median +0.053 vs major/minor −0.090);
  best rule removes 32/36 modal false-answers at 0 correct losses.
- **Real tuning audio (316 tracks, cross-check):** gap medians modal +0.054 vs
  major/minor +0.028 — heavily overlapping; best rule removes **0** modal errors
  at 0 correct losses (any threshold trading ≥1:1 or worse, up to 121 correct lost).

The Tier-S separation was generator/template circularity (my templates encode
exactly the scale sets my generator synthesized). **No modal rule integrated**;
modal false-answers remain gated only by production fit/margin gates. This is
the stage's clearest methodological lesson: synthetic-tier wins must survive a
real-audio cross-check before adoption.

## 6. Genre-specific performance (Tier-S, SHIP detector)

| Cell | n | Exact | Answered |
|---|---|---|---|
| edm | 120 | 55 (45.8%) | — |
| house | 48 | 16 (33.3%) | — |
| techno | 48 | 16 (33.3%) | — |
| hiphop | 40 | 11 (27.5%) | — |
| dnb | 48 | 8 (16.7%) | — |
| modal | 64 | 0 by construction (major/minor answers vs modal GT) | 36 wrong answers |

Synthetic minor tracks frequently collapse to their relative major (pitch-class
identical sets; pooled chroma loses the bass-root emphasis that per-block KK
scoring retains) — SHIP exact here (28.8%) is *below* its real-music holdout
rate (43.3%), a reminder that Tier-S measures construction artifacts as much as
detector quality. Real-music genre evidence remains the Stage 2/5 tables.

## 7. Statistical comparisons

Paired bootstrap (2000 reps, seed 20261209) throughout. Tier-S: POOL_MEAN−SHIP
CI [0.0, 0.0] (exact null); BPM rules all ≤0 or null. Combined with Stage 5
tuning CIs (POOL_MEAN [−0.6, +7.3] pts on 316 real tracks), the honest summary
is: pooling is *unproven*, tuning is *disproven as a default*, Temperley is
*disproven for EDM*, modal entropy/gap rules are *disproven cross-tier*.
Multiple-comparison caution applies to every near-positive point estimate above.

## 8. Performance measurements

Tier-S bench: 165 s / 368 tracks all-inclusive (decode + BPM + 3 key variants +
features) ≈ 0.45 s/track. Detector-only (Stage 2 harness): HPCP 0.56 s vs KK
1.19 s per 2-minute track. NumPy import 45 ms once/process, FFT working set
~0.25 MB traced. No production performance change (no production change).

## 9. Production changes

**None.** Verified: `git diff HEAD` over production paths is empty. Stage 6
files: `app/helper/key_experiment.py` (pooled-HPCP helpers added),
`tests/stage6_corpus.py`, `tests/stage6_benchmark.py` (new),
`evaluations/stage6-corpus-manifest.json`, `evaluations/stage6-annotation-summary.json`,
`evaluations/stage6-bpm-results.csv`, `evaluations/stage6-key-results.csv`,
`evaluations/stage6-experiment-summary.json`, `evaluations/STAGE6_DATASET_METHODOLOGY.md`,
and this report. Regressions: none possible (no production diff); synthetic
36/36 + 48/52 reproduced; key-experiment units 17/17.

## 10. Rejected experiments (with reasons)

| Candidate | Verdict | Evidence |
|---|---|---|
| POOL_MEAN thirds pooling | Deferred (not adopted) | Tier-S exact null; tuning CI includes 0 |
| POOL_MED | Rejected | Null on both partitions |
| BPM grid/kick/stability rerank | Rejected | All rules harmful/null; kick anti-correlates |
| Modal gap refusal rule | Rejected | Separates synthetic only; fails real tuning audio |
| Modal entropy gate (Stage 5) | Rejected | No separation (Stage 3 tuning) |
| Temperley profiles (Stage 5) | Rejected | −11 net on tuning |

## 11. Remaining uncertainties

- Whether pooling helps *real long-form* tracks (intros/breakdowns/modulation)
  — Tier-S excerpts are stationary by construction; needs real long-form data.
- True accuracy ceiling under multi-candidate/modal annotation ambiguity.
- BPM alternative selection on human-verified GT (Beatport GT used here for
  tuning; Stage 8's library set remains the human reference, n=100).
- FL Studio display behaviour (unverifiable in this environment, prior round).

## 12. Stage 7 recommendation

1. **Commission/collect a real fresh corpus** (disjoint ids, human key+BPM
   annotation, EDM+modal+Dnb cells ≥40 each) — the single blocker for every
   open adoption question above.
2. On that corpus, single frozen evaluation: SHIP vs POOL_MEAN (pre-registered
   bar already written in §3) — adopt only on CI-excluded improvement.
3. BPM candidate features on human-verified GT with per-candidate onset-evidence
   features beyond tempogram ratios.
4. Modal research only with real modal training data; pc-set residual features
   must beat the Tier-S circularity trap by validating cross-source.
5. Release preparation (version bump incl. NumPy-aware notes) only after 1–2.
