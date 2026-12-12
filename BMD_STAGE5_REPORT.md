# BMD Stage 5 Report — Detection Intelligence & Controlled Improvements

*Investigative + experimental stage. **No production changes were integrated**:
every candidate failed its pre-registered adoption bar on tuning-partition
evidence. Supporting artifacts: `evaluations/stage5-bpm-results.csv`,
`evaluations/stage5-key-results.csv`, `evaluations/stage5-confidence-analysis.json`,
`evaluations/stage5-experiment-summary.json`. Temporary scripts (outside repo):
`%TEMP%\bmd-deep-analysis.py`, `%TEMP%\bmd-stage5-analysis.py`,
`%TEMP%\bmd-stage5-artifacts.py`, `%TEMP%\bmd-hpcp-probe.py`.*

## 1. Baseline verification

HEAD `9416491` on `main`, clean apart from Stage 4 deliverables. Production =
HPCP+EDMA primary / KK fallback (Serena-verified symbols and sole caller in
`helper.py`), synthetic audit reproduced this stage (**BPM 48/52, key 36/36**).
Frozen split verified: 316 tuning / 284 confirmation, disjoint, covering the 600
Stage-8 ids (seed 20261209). Raw benchmark rows for this stage live in `%TEMP%\bmd-bench-out\`
(`stage5-tuning316.json`, `stage5-holdout284.json`); repo artifacts are summaries.

## 2. Experimental methodology

One combined bench pass (`tests/stage5_benchmark.py`): one production decode per
track over the **full 316-track tuning partition**, storing the full BPM
structured result and per-variant key scores (pre-gate winners reconstructable),
so R1/R3/R4 analyses are offline and repeatable. Key variants: SHIP (production
dispatch), POOL_MEAN / POOL_MED (within-stretch thirds aggregation — cross-stretch
pooling is a no-op on 120 s excerpts, which decode as a single stretch), POOL_NOSUB
(min-freq 60 Hz probe). BPM ground truth: Beatport BPM from the Stage-8 artifact
(documented caveat: nominal tempo field, not human-verified; Stage 8's separate
100-track library set remains the human-verified BPM reference). Adoption bar
(pre-registered): paired bootstrap CI on exact accuracy excludes 0 **and** no
precision regression beyond noise, on tuning data only.

## 3. R1 — BPM alternative ranking: REJECTED (all rules)

Baseline on tuning (n=279 with GT): primary exact **69.9%**, primary-or-alternative
**87.1%**. Candidate post-hoc rerank rules over the structured fields:

| Rule | Swaps | Primary exact | Paired CI vs shipped |
|---|---|---|---|
| contested_only | 250 | 14.7% | [−63.1, −47.0] pts |
| ambiguity ∈ {double,half} | 112 | 52.3% | [−24.4, −10.8] |
| section_agreement < 0.5 (+ambig gate) | 10 | 70.3% | [−0.7, +1.8] |
| section_agreement < 0.7 | 72 | 62.7% | [−12.2, −2.2] |
| candidate_separation < 0.3 | 212 | 17.6% | [−60.2, −44.4] |

Production arbitration already encodes these signals better than any post-hoc
rule tested; swapping on contested/ambiguity/separation destroys accuracy.
**No BPM ranking change integrated.** The 17.2-pt primary-to-alternative gap is
real, but these features cannot identify which rival is right — a Stage 6
candidate would need new discriminative features (e.g. per-candidate onset
evidence), not reweighting.

## 4. R2 — HPCP temporal pooling: DEFERRED (point-positive, CI includes 0)

Tuning (316): SHIP 44.0% exact / 54.1% prec / 81.3% cov · POOL_MEAN 47.2% /
58.9% / 80.1% (discordant 25 gained / 15 lost, paired CI **[−0.6, +7.3] pts**) ·
POOL_MED 44.6% / 57.1% / 78.2% (CI [−3.8, +4.8]). POOL_MEAN is the best point
estimate but **fails the adoption bar** (CI includes 0). The frozen holdout pass
(§8) later showed POOL_MEAN/MED at 46.1% exact vs SHIP 43.3% — recorded as a
Stage 6 hypothesis with combined evidence (tuning+holdout net +18 tracks),
**not** as adoption justification, since selecting on holdout outcomes would
violate the frozen protocol.

## 5. R3 — Confidence and gate recalibration: NO CHANGE (no dominant point)

Sweep over the shipped detector's stored scores (tuning 316): current point
(tonic 0.05, fit 0.45) → coverage 81.3%, precision 54.1%, exact 139. Loosening
tonic→0.02/fit→0.45: coverage 89.2%, precision 51.4%, exact 145 (+6 tracks,
−2.7 pts precision). Tightening moves along the same frontier. No operating
point dominates; gains are within paired noise and cost precision — per the
conservative rule, **production gates unchanged**. Full grid in
`stage5-confidence-analysis.json`.

## 6. R4 — Modal handling: DEFERRED (no validated discriminator)

Tuning modal subset: n=17, 14 answered wrong (82% false-answer). Best HPCP-entropy
threshold removes 0 modal errors at 0 correct losses — entropy does not separate
modal from correct (means 3.51 vs 3.47, consistent with Stage 3). No modal rule
integrated; modal material continues to be gated by fit/margin only. Any future
rule needs features beyond pooled chroma entropy (e.g. pitch-class-set fit
residuals per mode family) evaluated on tuning data first.

## 7. R5 — DnB chroma hardening: REJECTED

Sub-bass exclusion (POOL_NOSUB, peaks <60 Hz dropped) *hurt* DnB on tuning
(exact 5/16 vs shipped 8/16) and overall (−0.041…+0.048 CI). The sub-bass carries
tonic evidence for DnB rather than merely contaminating it. No genre-specific
processing introduced.

## 8. Final holdout comparison (frozen, single evaluation, spent partition disclosed)

Configuration was frozen before this pass; the shipped detector is itself the
candidate (no production change survived §3–§7 bars). Confirmation partition
284 tracks, one run (`stage5_benchmark.py --confirm-holdout`):

| Variant | Exact | Precision | Coverage |
|---|---|---|---|
| SHIP (production HPCP+EDMA) | **43.3%** | 55.7% | 77.8% |
| POOL_MEAN (not adopted) | 46.1% | 57.7% | 79.9% |
| POOL_MED (not adopted) | 46.1% | 59.3% | 77.8% |
| POOL_NOSUB (rejected) | 41.5% | 54.6% | 76.1% |

SHIP on holdout vs Stage-2 G-with-tuning (43.0%/57.6%/74.7%): within noise,
corroborating the tuning-neutral verdict. **Caveat (binding):** this partition
was already consumed once in Stage 2 to select the G family; these numbers are
a regression confirmation of the shipped configuration, not independent
generalization evidence. A fresh-corpus confirmation remains outstanding (§13).

## 9. Production changes

**None.** `git diff HEAD` over all production paths (`audio_core`, `helper`,
`music_metadata`, `native_host`, `store`, extension, installer) is empty.
Stage 5 touched only experimental/deliverable files (see §14).

## 10. Regression results

Synthetic audit reproduced (48/52 BPM, 36/36 key); key-experiment units 17/17
incl. HPCP fallback/detune/bass/percussion and split-guard tests; full suite was
last run green at 414 OK on this exact production code (Stage 3) and no
production file changed since — re-running it unchanged would only re-measure
identical code. CI: not run (push prohibited this stage; HEAD remains the
CI-green `9416491`).

## 11. Performance impact

Zero production impact (no production change). Detector latencies from harness
rows: HPCP ≈0.56 s/track vs KK ≈1.19 s/track (Stage 2 holdout); tuning bench
wall 725 s/316 tracks includes decode + BPM + 4 key variants.

## 12. Statistical comparisons (paired bootstrap, 2000 reps, seed 20261209)

- POOL_MEAN−SHIP tuning: [−0.6, +7.3] pts — includes 0 → not adopted.
- POOL_MED−SHIP tuning: [−3.8, +4.8] — null.
- POOL_NOSUB−SHIP tuning: [−4.1, +4.8] — null (DnB subset negative).
- BPM rerank rules: all CIs ≤0 or include 0 with harmful point estimates (table §3).
- Gate loosening (t0.02): +6 exact tracks for −2.7 pts precision — frontier move, not dominance.
- Multiple comparisons: 20+ candidate evaluations; the single near-positive
  (POOL_MEAN) is reported with its CI, not cherry-picked as proven.

## 13. Remaining uncertainties

- POOL_MEAN's true effect size (point +3.2 pts tuning, +2.8 holdout-observed;
  needs fresh-corpus confirmation to adopt honestly).
- BPM GT here is Beatport's nominal tempo (279/316 tracks have it; definition
  differs from Stage 8's human-verified set) — rerank conclusions are relative
  within this GT, absolute rates not comparable to Stage 8's 34%.
- Per-genre cells are small (DnB n=16 tuning); genre claims are directional.
- Modal discrimination may need features beyond pooled chroma (pc-set residuals).

## 14. Changed files (all uncommitted, per stage rules)

New: `BMD_STAGE5_REPORT.md` (this file), `evaluations/stage5-bpm-results.csv`,
`evaluations/stage5-key-results.csv`, `evaluations/stage5-confidence-analysis.json`,
`evaluations/stage5-experiment-summary.json`, `tests/stage5_benchmark.py`.
Modified (experimental only): `app/helper/key_experiment.py` (pooled-HPCP variants),
`tests/test_key_experiment.py` (Stage 3 tests, unchanged this stage).
Stage 4 deliverables remain untracked as before. **No commits, tags, or pushes.**

## 15. Recommended Stage 6 objectives

1. **Fresh confirmation corpus** (disjoint, independently annotated) and a single
   frozen evaluation of shipped vs POOL_MEAN — the only honest path to adopting
   pooling (+18 net combined tracks is suggestive, not proof).
2. **BPM per-track rows on human-verified GT** (Stage 8 library set or new) and
   candidate-feature research for alternative selection (onset-evidence features
   beyond tempogram ratios).
3. **Full-316 gate-curve adoption test** only if a point dominates with CI support.
4. **Modal pc-set residual features** as refusal evidence (not modal naming).
5. Re-run full CI on the eventual commit when release authorization is given.
