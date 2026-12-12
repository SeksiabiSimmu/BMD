# BMD Detection Stage 6 — Consolidated Results (2026-12-10)

*Single-file consolidation of RESEARCH / BENCHMARK / EXPERIMENTS / RESULTS / ROADMAP. Sections preserved verbatim below.*

**Headline verdict:** E1 half-time swap PASS on the untouched validation partition (27 gained / 0 lost, CI [18,37]; BPM exact 61.7% → 73.5%), independently reproduced. E4 bar-failed honestly; E2 degenerate on excerpt corpora; E3 closed. No production change; integration needs maintainer authorization (see ROADMAP §1).

---

# BMD Detection Stage 6 — Research

*Central question: why have previous experimental approaches failed to
demonstrate sufficient improvement over the production detector, and what can
be done differently? Answer (from artifact-level post-mortem, recomputed this
stage): mostly methodological failures — effects tested on the wrong corpus
tier, rules pooled across asymmetric buckets, and samples/labels too
small/noisy for the claimed effects. One large addressable bucket was hiding
inside a previously rejected rule. Consolidated single file: sections below
are RESEARCH / BENCHMARK / EXPERIMENTS / RESULTS / ROADMAP in order.*

## 1. Production baseline (verified in code this stage)

`app/helper/audio_core.py` (unchanged by Stage 6 — `git diff` empty):

- **Key primary** `detect_key_segments` → `_hpcp_chroma` (numpy STFT peaks,
  20–3500 Hz, top-60/frame, harmonics 1–4 at 1/h, fractional semitone split,
  **first decoded stretch only**, ≤60 s) scored vs EDMA profiles by
  `_score_key` (tonic→mode two-stage). Gates: tonic margin ≥0.05, mode gap
  ≥0.015, fit ≥0.45; any gate failure → refusal (never a fallback trigger).
- **Key fallback**: bass-weighted Goertzel chroma + Krumhansl–Kessler,
  same gates. `detect_key` (KK-only) preserved.
- **BPM**: Goertzel tempogram per 30 s window, three halving arbitrations
  (swing / double-time+offbeat / accent-modulation + octave preference with
  log-Gaussian prior centred 110 BPM, σ=0.8 octaves), confidence-weighted
  window clustering; structured result with candidates, ambiguity class
  (`half-time` / `double-time` / `section-disagreement` / `swing-related`),
  decomposed `confidence_detail`. Rescued results withheld from TBPM.

Headline references: HPCP+EDMA 43.0% exact / 57.6% precision / 74.7% coverage
on the (now spent) GiantSteps 284 holdout vs KK 21.8%/48.1%/45.4%. Tuning-316:
SHIP exact 139/316 (44.0%), refuses 59. Stage-7 dev-309 vs analyst labels:
25.2% (label-tier-bound, see BENCHMARK).

## 2. Why previous experiments failed (post-mortems)

| Approach | Outcome | Root cause (artifact-backed) |
|---|---|---|
| Temperley / Temperley-2005 profiles | Rejected (−11/−7 net vs KK) | Profile mismatch for EDM pitch-class distributions; genuinely falsified — do not retry |
| Tuning estimation | Neutral HPCP (−1/120), harmful with KK (−11 holdout); OFF in production | Fractional semitone splat already absorbs sub-semitone detune; estimator variance > benefit; corpus is A440-quantised DAW material |
| Segment-agreement rescue | 0 rescues / 404 tracks, two designs | Gate design made rescue unreachable (agreement demanded of stretches disagreeing by construction) — design flaw, signal unproven either way |
| POOL_MEAN "thirds" pooling | Tuning +10 net, CI [−0.6,+7.3]pts; dev +0.4pt; Tier-S exact null | **Three interventions conflated**: within-stretch thirds ≠ cross-stretch pooling; Tier-S stationary 16 s audio makes the null tautological. The production-relevant cross-stretch variant had never been measured (Stage 6 measured it: degenerate on 120 s excerpts, see RESULTS) |
| Modal entropy / pc-set residual rules | Entropy removes 0; residual gap separates Tier-S (32/36) but falsifies on real audio (0 removed) | Generator/template circularity on synthetic; real modal n tiny (17 tuning, 11/780 Stage-7) → unmeasurable regardless |
| **BPM rerank rules (contested / pooled double+half / separation)** | All rejected; pooled swap 112 tracks → 52.3% (CI [−24.4,−10.8]) | **Asymmetry dilution — the key miss.** `double-time` bucket is 79/88 primary-correct while `half-time` is 0/24: one symmetric swap rule guarantees harm and hides a near-perfect conditional. Stage-6 rerank features then failed on Tier-S where the alternative is *never* correct — wrong corpus for the question |
| Sub-bass exclusion (<60 Hz) | DnB 5/16 vs shipped 8/16, rejected | Sub-bass carries tonic evidence for DnB rather than contaminating it |
| Gate loosening | +6 exact for −2.7pts precision (frontier move) | Threshold-only gains exhausted (~1 correct per 2–3 incorrect); evidence, not operating point, is the constraint |
| HPCP decay / peak-count probes | Flat (±1 track) | Production config already on a plateau. Closed |

Cross-cutting causes: (a) corpus-tier mismatch (synthetic cannot express
real-audio arbitration failures); (b) label-tier ceilings (analyst vs store
labels disagree directionally on parallel mode — 219/780 one-directional);
(c) statistical power (DnB n=16, modal n=17 cells); (d) bucket pooling of
asymmetric phenomena.

## 3. Field survey (researcher pass; sources verified via Context7/Crossref)

- **Ellis DP beat tracking** (JNMR 2007) and librosa's implementation add beat
  *phase*, not new tempo candidates; BMD's own Ellis-style tracker
  (`beat_tracker.py`, research-only) already lost to production on real audio
  (26/100 vs 34) because real basslines fill the kick band. Spectral flux
  reproduces the same octave peaks as the energy envelope (BMD Stage-4
  measurement). **No candidate generator fixes octave confusion by
  construction** — all are period-constrained once a hypothesis exists.
- **madmom** (RNN beat activations + DBN): the only *learned* front-end, but
  model files are **CC BY-NC-SA 4.0** (barred from MIT redistribution), last
  release 2018, no cp312 wheel. **Do not ship.**
- **Essentia** RhythmExtractor2013/KeyExtractor: estimate *distributions* are
  interesting, but Essentia is **AGPL-3.0** with no Windows cp312 wheel.
  **Do not ship.** (BMD's existing use of Essentia profile *facts*, e.g. EDMA
  constants, is a different, lower-risk posture; keep it that way, licence-
  review before any change.)
- **librosa** (ISC, py≥3.12): licence-compatible, but pulls scipy/numba/etc.
  (each needs a pinned win_amd64 cp312 wheel — unverified); CQT advantage
  largely moot at BMD's 8 kHz decode (≈2 Hz STFT bins already); HPSS→key has
  **no published head-to-head** retrieved. Research-oracle use only.
- **Octave arbitration**: literature distinguishes true tempo via meter-level
  accent structure / learned activations (McKinney 2007; Schreiber & Müller
  2020 on octave-error conventions), not envelope periodicity — BMD's own
  measurements agree (kick-periodicity was *higher* at the double-time
  alternative on real audio). BMD's surviving guards already encode the
  robust subset. The Stage-6 E1 result adds: cross-window rival consistency
  at exactly ×½ is itself strong evidence the window guards lack.
- **Calibration**: Platt (2-param sigmoid) is feasible at n≈300; isotonic is
  explicitly not recommended ≪1000 samples (sklearn docs); conformal sets at
  24 classes / n≈300 would be uninformative and exchangeability is violated
  by systematic label conventions. BMD key margins exist offline
  (`score_chromas`) but production discards them — Stage 6 stored them for
  analysis; descriptive bins only (no fitting on the check set).
- **Modal detection**: no retrieved method reliably above chance on real
  audio; Essentia itself outputs major/minor only. BMD's cross-tier
  falsification is consistent with the field.

## 4. Statistical power (why several questions stay open)
Paired-comparison MDE ≈ 2.8·√(p_disc/n) (α=.05, power .8): at n=284,
p_disc=0.15 → **≈6.4 pts** — the spent holdout can never resolve +3–5 pt
effects. For p_disc=0.20: +4pt needs ≈980 tracks, +5pt ≈630, +3pt ≈1,740.
Detectable effects in this stage were therefore restricted to bucket-local
phenomena with lopsided discordants (E1: 27:0) — by design, not by luck.

---

# BMD Detection Stage 6 — Benchmark & Evaluation Integrity

*How evidence was partitioned, what each tier can and cannot support, and the
conventions used for every number in RESULTS. Stage 6 made **zero** production
changes and consumed **no** locked/spent partition.*

## 1. Corpus tiers and their status (all audited this stage)

| Tier | n | Status | Role in Stage 6 |
|---|---|---|---|
| GiantSteps+ confirmation 284 (seed 20261209) | 284 | **SPENT** — selected variant G in Detection Stage 2, re-passed frozen in Stage 5; marker-guarded against rerun | Historical reference only. Nothing new claimed on it; any "improvement" there would be selection-contaminated (Dwork et al. 2015 reusable-holdout) |
| GiantSteps+ tuning 316 | 316 (279 GT-valid BPM) | Derivation set, heavily reused | E1/E4 rule derivation cross-check; baseline reproduction reference |
| Stage-7 dev 309 (Beatport EDM, full tracks) | 309 (306 GT-valid BPM) | Observed once in Stage 7; rows on disk (`%TEMP%\bmd-stage7-out\dev309.json`) | E1/E4 derivation (mined offline, not rerun) |
| Stage-7 validation 230 | 230 | **Untouched until Stage 6**; now used **once** as the pre-registered check partition for E1/E4 (and second-check for E2/E3) | **Partially spent after Stage 6** — say so wherever its numbers are cited |
| Stage-7 confirmation 241 | 241 | **LOCKED, never evaluated**, marker-guarded (`stage7-confirmation-evaluated.marker` absent — reviewer-verified) | Reserved for a single future frozen-configuration decision. Not touched |
| Tier-S synthetic 368 | 368 | Generator-known GT (16 s synthetic wavs) | Mechanism tests only. **Not** evidence about real-audio arbitration/pooling/modal rules (alt never correct; pooling null tautological; modal templates circular) |
| Human annotations | **0** | Stage-8/9 infrastructure complete (schema v2, guidelines, 200-track sampling manifest 104 dev + 96 validation, blind tool, adjudication); **zero human labels collected** | No human-GT claim of any kind is supportable. The 100-track human-verified BPM set exists only as published aggregates (no per-track rows in repo) |

## 2. Label-noise bound (the binding constraint on key claims)
Stage-7 tiers: analyst labels (`keys_txt`) vs store metadata (`store_meta`)
agree verbatim on **8/780** tracks; 219 parallel conflicts are *one-directional*
(analyst minor vs store major, same tonic) — a convention split, not random
noise. Consequences enforced throughout Stage 6:
- GT tiers are **never merged**; every key metric is reported per tier.
- **Tonic/pitch-class claims are comparatively robust** (the 219 share tonics);
  **mode-exact claims are capped and directionally biased** against either
  tier — a perfect mode detector could score badly against the "wrong" tier.
  Mode-only conclusions are therefore labeled unsupportable until human
  adjudication exists.
- BPM GT is Beatport's nominal store field in tuning/dev/validation — the
  *same tier* across derivation and check partitions, so relative rule claims
  (E1/E4) are internally valid; absolute tempo-perception claims vs humans
  are not. Note the half-time phenomenon may partly *be* the store convention
  (written vs performed tempo) — stated explicitly wherever E1 is cited. For
  TBPM tagging, the store convention is the product-relevant one.

## 3. Metric conventions
- **Headline BPM/key exactness = int-round equality** (`int(round(pred)) == int(round(gt))`),
  matching the stored Stage-5/Stage-7 conventions (verified 279/279 on tuning rows).
  2%-relative-tolerance figures are reported as secondary. (Stage 6 derivation
  caught an architect-prose tolerance mix-up — tuning int-equality vs dev 2% —
  and recomputed everything under both; tables in RESULTS carry both.)
- Refusals are reported as their own category, never silently dropped;
  coverage and precision are separated from exact-overall.
- Paired comparisons: 2000-rep track-bootstrap, seed 20261209, percentile CIs;
  discordant pairs (gained/lost) always reported alongside deltas.
- No result is claimed significant without its CI; n=230 check partition
  resolves only large bucket-local effects (see RESEARCH §4).

## 4. Integrity mechanics (verified by independent reviewer)
- Runner asserts `partition == 'validation'` (filter + all-rows assertion +
  length 230); row track IDs ∩ confirmation = ∅ (joined against
  `evaluations/stage7-partition-manifest.json`); no confirmation marker exists.
- E1/E4 predicates frozen from derivation files timestamped *before* the
  validation runner started (mtime chain coherent; single constant `1.4`
  occurrences in analysis code — no threshold shopping). Caveat: mtimes are
  forgeable; future stages should anchor derivation hashes externally.
- No production file changed: `git diff HEAD -- app/helper/audio_core.py` empty;
  full Python suite identical to Stage-3 final (**427 run, OK, 20 skipped**);
  synthetic audit unchanged (BPM 48/52 scored, key 36/36 scored).
- Raw rows/artifacts live outside the repo by design:
  `%TEMP%\bmd-stage7-out\validation230-stage6.json`,
  `%TEMP%\bmd-stage6-checks\{e1-derivation,stage6-analysis}.json` (+ scripts).
  Summaries should be promoted into `evaluations/` only after maintainer review.

---

# BMD Detection Stage 6 — Experiments

*Isolated research only. No production code changed (`audio_core.py` diff empty);
all experiment code lives in `%TEMP%\bmd-stage6-checks\` plus the pre-existing
uncommitted `app/helper/key_experiment.py` work. Interpreter for audio work:
`%TEMP%\bmd-realpython\python.exe` (CPython 3.12.10 + numpy 2.5.5) — the
canonical `~/.local/bin/python3.12.exe` (3.12.16) lacks numpy (flagged in
Phase 1; nothing installed). ffmpeg via `%TEMP%\bmd-tools\ffmpeg.exe` v9.1.*

Pre-registration discipline: E1/E4 predicates and bars were frozen from
derivation data (tuning CSV + dev-309 rows) **before** any validation row was
opened; E3's λ grid `{0.25, 0.5, 0.75, 1.0, 1.5}` and AUC/rescue definitions were
written into the runner header before execution. Bars below are verbatim.

## E1 — BPM asymmetric half-time swap (target: half-time ambiguity bucket)

- **Hypothesis.** When `ambiguity == 'half-time'` and the tempo prior prefers
  the halved alternative, the written tempo is the alt, not the doubled
  primary. Mechanism: window-level halving guards fail on eighth-note-rich
  material, but cross-window rival consistency at exactly ×½ is itself the
  evidence those guards lack. (Prior symmetric rerank rules failed by pooling
  this bucket with `double-time`, which is 79/88 primary-correct.)
- **Frozen predicate (derivation).**
  `ambiguity=='half-time' AND alt_bpm AND primary_bpm AND _tempo_prior(alt)/_tempo_prior(primary) >= 1.4`
  with `_tempo_prior(bpm)=exp(-0.5*(log2(bpm/110)/0.8)**2)` (audio_core.py:339).
  Threshold 1.4 sits in the derivation gap (max primary-correct sibling ratio
  1.3094 < 1.4 < next caught alt-correct 1.4468). Stored fields only.
- **Derivation results.** Tuning: swapped 23, gained 22, lost 0 (+1 neither).
  Dev: swapped 24, gained 18 (int-eq) / 21 (2% tol), lost 0. DnB primary-correct
  sentinel (175 BPM, ratio 1.3094) protected; genuine fast tempos structurally
  protected by the ambiguity+direction conditions (0 double-time collateral).
- **Pre-registered bar (validation).** PASS iff swapped primOnly_eq == 0
  (≤1 tolerable only if net strongly positive) AND swapped altOnly rate ≥60%
  (int-eq) AND overall exact delta > 0. Kill: primOnly ≥2, alt rate <60%, net ≤0.
- **Verdict: PASS** — see RESULTS (27 swapped, 27 gained, 0 lost, CI [18,37];
  independently reproduced). Production integration NOT done (requires
  maintainer authorization per brief §16; see ROADMAP).

## E4 — BPM section-disagreement alt selection (candidate; same pass)

- **Hypothesis.** Within `section-disagreement`, a halved alternative with
  prior support is usually right (section-level doubling ambiguity).
- **Frozen candidate predicate.**
  `ambiguity=='section-disagreement' AND alt<primary AND priorRatio>=1.4`.
  Derivation: pooled swapped primOnly 0/44 (tuning 27 swapped: 15 altOnly eq /
  0 primOnly / 12 neither; dev 17: 16/0/1).
- **Candidate-score sub-hypothesis: DEAD on derivation** (alt_score bands
  non-monotonic, overlapping everywhere; `candidate_separation` ≡ 1−alt_score;
  tuning CSV stores no scores at all).
- **Pre-registered bar.** primOnly_eq == 0 strictly AND altOnly rate ≥50% eq.
- **Verdict: FAIL (bar)** — validation produced 1 primOnly loss (rate 65%,
  net +12, CI [5,20] all pass; the strict zero-loss conjunct does not).
  Disposition: promising but **not adoptable**; importing E1's ≤1-exception
  post-hoc would be bar-moving (reviewer-concurred). Revisit only with fresh
  derivation discipline (new derivation data or pre-registered revised bar
  *before* any further check partition is opened).

## E2 — Cross-stretch HPCP pooling (key)

- **Hypothesis.** `classify_hpcp_pooled(segments,'edma','mean'/'median')`
  (cross-stretch aggregation in uncommitted `key_experiment.py`) beats
  first-stretch production SHIP on multi-stretch full tracks. Explicitly *not*
  the within-stretch "thirds" variant measured in Stages 5–7.
- **Outcome: degenerate on this corpus.** All Stage-7 files are 120 s excerpts
  decoding as a **single stretch** (`n_segments==1` on 230/230 rows), so pooled
  labels ≡ SHIP labels (230/230), delta 0, CI [0,0] — **not proven** (no-op by
  construction, not evidence against the intervention on real full tracks).
- **Supplementary (within-stretch thirds, stage7 POOL definitions):** deltas vs
  SHIP include 0 under both GT tiers (keys_txt mean/median +4, CI [−3,11];
  store_meta mean +5 [−3,13], median −1 [−8,7]) — **not proven / not promising**.
- **Kill criterion for the thirds family: met** (replicates prior nulls).
  Cross-stretch pooling stays open **only** for genuine multi-stretch audio
  (production-length tracks >150 s decode to multiple stretches) — untestable
  on GiantSteps (120 s) or Stage-7 (120 s) excerpts; needs full-length corpus.

## E3 — Bass-root tonic evidence (key refusals)

- **Hypothesis.** Pooled full-range chroma dilutes bass-root tonic emphasis
  (53/72 holdout refusals are tonic-margin-bound; Tier-S minor→relative-major
  collapse is the synthetic signature; sub-bass *exclusion* hurt DnB, proving
  sub-bass carries tonic signal). A low-register (<150 Hz peaks) tonic score as
  additional evidence may rescue correctly-ranked refusals without loosening gates.
- **Design.** Runner stored per-track bass chroma + 12 bass-tonic EDMA scores.
  Pre-registered λ grid {0.25…1.5} combining bass tonic into the pooled tonic
  score (formula in runner header); AUC of `bass_tonic_scores[winner tonic]`
  separating correct-winner vs wrong-winner refusals; rescue = gate-passing
  after combination (analysis-side).
- **Verdict: not proven promising.** AUC 0.644 (keys_txt, 22/25) / 0.521
  (store_meta, 19/20); rescue precision vs keys_txt *decreases* with λ
  (27.5% @0.25 → 21.6% @1.5; wrong ~3× in 4 even at smallest λ). Close E3;
  the single-feature bass-tonic idea does not beat the pooled winner's own
  ranking. (Kill bar was AUC <0.65 on derivation — validation 0.644/0.521
  straddles it; combined with monotone-worsening rescue precision, closing is
  the honest call. No CI was pre-registered for E3; numbers are descriptive
  second-check evidence.)

## Calibration skim (descriptive only, researcher E1-lite)

Margins stored per validation track (SHIP reconstruction verified 230/230
against production labels). Winner-fit deciles vs keys_txt exact: broadly
increasing (11.8% → 61.1%) **with a mid-range dip** (bins 6–8: 38.9/33.3/33.3%)
— reviewer-corrected wording; not strictly monotonic. Tonic-margin deciles:
weak/non-monotone (35.3% → 50.0% endpoints, mid ~33%). BPM `confidence`
quintiles flat/non-monotonic on derivation (0.68/0.55/0.71/0.67/0.65);
`evidence_strength` monotone-ish (0.42→0.73). **No calibration was fitted on
the check set** (Platt needs a derivation set with margins + adjudicated
labels; see ROADMAP).

## Deviations from plan (all flagged in handoffs)
1. E2 supplementary thirds columns added after discovering corpus degeneracy
   (both literal cross-stretch and thirds reported; neither dressed as the other).
2. 16 manifest `duration_s==0` tracks decoded normally (real durations probed);
   flagged `manifest_duration_zero=true`, not error rows (0 error rows total).
3. SHIP margins reconstructed via `score_chromas` on production HPCP chroma
   (`detect_key_segments` returns label only); verified 230/230 label match.
4. Bench run chunked 2×115 (deterministic manifest order, overwrite-refusing
   outputs) due to per-call timeouts; merged row count/order verified.
5. `test_key_experiment.py` run via a TEMP path-inserting harness (embeddable
   interpreter ignores PYTHONPATH); test file unmodified, 17/17 OK.
6. Canonical python lacks numpy → all audio work on `%TEMP%\bmd-realpython`.

## Reproducibility
- Derivation: `%TEMP%\bmd-stage6-checks\phase1_*.py` → `e1-derivation.json`
  (inputs: `evaluations/stage5-bpm-results.csv`, `%TEMP%\bmd-stage7-out\dev309.json`).
- Validation rows: `%TEMP%\bmd-stage7-out\validation230-stage6.json` (230 rows).
- Runner/analysis: `%TEMP%\bmd-stage6-checks\stage6_validation.py`,
  `stage6_analysis.py` → `stage6-analysis.json`.
- Independent reproduction: `%TEMP%\bmd-repro6\repro.py` (stdlib-only; matched
  every stored CI endpoint). Bootstrap: 2000 reps, seed 20261209, paired.
- Always: never `--partition confirmation`; validation runner asserts
  partition=='validation' and refuses overwrite.

---

# BMD Detection Stage 6 — Results

*All numbers independently reproduced by the reviewer from stored rows
(`%TEMP%\bmd-repro6\repro.py`, stdlib-only) — exact match to the track and to
every CI endpoint. Headline tolerance = int-round equality (official stored
convention); 2% tolerance secondary. GT tiers never merged.*

## 1. E1 (half-time swap) — PASS on the untouched validation partition

Derivation (frozen before validation): tuning swapped 23 / gained 22 / lost 0;
dev swapped 24 / gained 18eq (21 tol2) / lost 0.

**Validation-230 (pre-registered check):**

| | int-eq | 2% tol |
|---|---|---|
| Swapped | 27 | 27 |
| Gained (altOnly) | **27** | 27 |
| Lost (primOnly) | **0** | 0 |
| Neither | 0 | 0 |
| Net exact delta | **+27** | +27 |
| Paired bootstrap 95% CI (count) | **[18, 37]** | [18, 37] |
| DnB swaps | 0 (guard protects cell trivially here) | 0 |

Overall BPM exact on validation: primary 142/230 (61.7%) → **E1 applied
169/230 (73.5%)**; primary-or-alt ceiling 194 (84.3%). At 2% tol: 62.6% → 74.3%
(closer to the 85.7% ceiling).
**Verdict: PASS** vs every pre-registered conjunct (primOnly==0, alt rate
100% ≥60%, net >0, CI excludes 0). This is a *store-convention* result
(Beatport nominal BPM tier — the product-relevant TBPM convention); absolute
perception-vs-human claims are explicitly not made (see BENCHMARK §2).
**Not integrated** — production integration requires maintainer authorization
(brief §16); see ROADMAP.

## 2. E4 (section-disagreement candidate) — FAIL vs pre-registered bar

| | int-eq | 2% tol |
|---|---|---|
| Swapped (bucket n=59) | 20 | 20 |
| Gained / Lost / Neither | 13 / **1** / 6 | 14 / 1 / 5 |
| Net | +12 | +13 |
| 95% CI | [5, 20] | [6, 21] |
| AltOnly rate | 65% (bar ≥50% ✔) | — |
| primOnly == 0 (bar) | **✘ (1 loss)** | ✘ |

**Verdict: FAIL** — the strict zero-loss conjunct fails; importing E1's
≤1-tolerance post-hoc would be bar-moving (reviewer concurred). Disposition:
*promising but not adoptable*; requires fresh derivation discipline before any
further check. E1+E4 combined would read 78.7% eq — reported for scale only,
**not** a sanctioned configuration.

## 3. E2 (pooling) — not proven (two distinct nulls, do not conflate)

- **Cross-stretch pooled (mean/median): degenerate here.** Stage-7 corpus files
  are 120 s excerpts → single decoded stretch → pooled labels ≡ SHIP on
  230/230 rows; delta 0, CI [0,0]. The intervention remains **untested** on
  genuine multi-stretch (full-length) audio — neither supported nor refuted.
- **Within-stretch thirds (supplementary):** vs SHIP exact — keys_txt: mean
  +4 tracks CI [−3,11], median +4 [−3,11] (SHIP 28.3% exact, cov 77.8%,
  tonic-PC 42.2%); store_meta: mean +5 [−3,13], median −1 [−8,7] (SHIP 17.4%,
  tonic 29.1%). All CIs include 0 → **not proven / not promising**; thirds
  family closed (third independent null across stages).

## 4. E3 (bass-tonic rescue) — not proven promising (closed)

SHIP refusals evaluable 51/51. Bass-tonic AUC: **0.644** vs keys_txt (22 pos /
25 neg), **0.521** vs store_meta (19/20) — weak to near-chance. Rescue
precision (keys_txt) *decreases* with λ: 27.5% @0.25 → 25.5% @0.5 → 23.5%
@0.75/1.0 → 21.6% @1.5 (store_meta ≤19.6% everywhere); larger λ changes more
tonics (10→21) and loses precision monotonically. Even λ=0.25 rescues wrongly
~3 times in 4. **Closed** — single-feature bass evidence does not improve on
the pooled winner's ranking.

## 5. Calibration skim (descriptive; nothing fitted on the check set)

Answered SHIP tracks n=179. Winner-fit deciles (keys_txt exact):
[11.8, 16.7, 16.7, 44.4, 55.6, **38.9, 33.3, 33.3**, 50.0, 61.1]% — broadly
increasing with a mid-range dip (reviewer-corrected wording; **not** strictly
monotonic). Tonic-margin deciles: weak/non-monotone (35.3% → 50.0% endpoints,
mid bins ~33%). BPM `confidence` quintiles flat (derivation); `evidence_strength`
monotone-ish (0.42→0.73). Interpretation: fit ranks risk; margins as currently
gated do not separate correct from wrong winners well enough to recalibrate
without adjudicated labels (see ROADMAP).

## 6. Failure-bucket recap (why E1 was the right target)
Key (spent 284, historical): refused 72 (tonic-margin 53 / mode-gap 14 /
min-fit 5), other-wrong 32, parallel 23, fifth 21, modal 7 (0% by
construction), relative 4, semitone 3. BPM (tuning): wrong primaries almost
all octave-class (2.0×: 50, 0.5×: 11, random: 0); confidence labels inverted
at the top (`high` 4/19 exact vs `low` 167/203) — periodicity strength does
not track octave correctness, which is exactly the E1 phenomenon.

## 7. Regression safety
- `git diff HEAD -- app/helper/audio_core.py`: **empty** (production detector
  byte-identical). No Stage-6 production change of any kind.
- Synthetic audit (embedded python): BPM **48/52 scored**, key **36/36 scored**
  — unchanged.
- `tests/test_key_experiment.py`: **17/17 OK**.
- Full suite (canonical python): **427 run, OK, 20 skipped** — identical to the
  Stage-3 final (no production diff this stage).
- Partition integrity: validation rows ∩ confirmation = ∅; no confirmation
  marker exists anywhere; 230/230 rows decode-clean (0 error rows; 16
  manifest `duration_s==0` tracks flagged, decoded normally).

## 8. Independent review
Reviewer verdict **APPROVE**: E1 reproduced exactly (incl. CI endpoints and
swapped-ID set), E4 FAIL confirmed as the honest call, E2 degeneracy and E3
numbers reproduced, statistics sound (paired bootstrap, explicit denominators,
no merged GT tiers), freeze-before-validation coherent (mtime chain; external
hash anchoring suggested for future stages). No CRITICAL/WARNING findings.
Unverified by reviewer: audio-level rerun (verification is from stored rows +
manifest cross-checks + full statistic recomputation).

---

# BMD Detection Stage 6 — Roadmap & Recommendations

*Stage 6 was research-only: nothing below is integrated. Production integration
requires, per the assignment §16: independent-eval improvement, no unacceptable
category regression, sound confidence/refusal behavior, acceptable runtime,
regression tests, independent review, and **explicit maintainer authorization**.*

## 1. E1 half-time swap — candidate for production (awaiting authorization)
Evidence strength: derivation (tuning + dev, 0 losses in 47 swaps) + pre-registered
validation PASS (27/0, CI excludes 0) + independent reproduction. This meets the
*technical* bar; the remaining gates are process ones:
1. **Maintainer authorization** to integrate (this is the explicit blocker).
2. **Implementation locus** (choose one, smallest first): post-cluster arbitration
   in `_aggregate_windows` (audio_core) applying the frozen predicate to the
   structured result before `detect_bpm` returns its plain answer — predicate
   uses only stored fields (`ambiguity`, `bpm`, `alt_bpm`, `_tempo_prior`), so
   no detector internals change. Rescued/contested interplay must be specified
   (recommend: predicate applies regardless of `rescued`, swap only affects the
   returned primary; TBPM writing path unchanged).
3. **Tests**: predicate unit tests (boundary ratio 1.4, DnB 174-with-alt-87
   negative, exact-octave ≥182 synthetic positive per derivation risk note),
   synthetic audit must stay 48/52+36/36 (expect the synthetic half-time case
   count to improve or hold — re-measure, don't assume), full suite green.
4. **Confirmation option**: spend the locked Stage-7 confirmation-241 one-shot
   on the *integrated* detector only if a frozen configuration decision is
   imminent — it is the last clean check available; do not spend it casually.
   Alternative cheaper confirmation: human labels (item 4 below).
5. **Runtime**: predicate is O(1) on stored fields — no perf impact.
Risk statement to carry into authorization: the rule encodes the *store*
written-tempo convention; a genuine exact-octave primary ≥~182 BPM with
half-time ambiguity would be swapped (derivation saw none; validation DNb cell
had 0 swaps). Document in release notes if shipped.

## 2. E4 section-disagreement — do not adopt as-is
Bar-failed (1 primOnly loss on validation) despite net +12 / CI [5,20].
Options, in order: (a) leave closed; (b) fresh derivation on *new* data
(e.g. human-adjudicated subset) with a pre-registered revised bar — never
retune on the now-partially-spent validation partition. The derivation subset
(narrower `prim>=180 & alt≈prim/2`) also had 0 derivation losses and captures
14–15 of 16–19 gains — if revisited, derive that variant from scratch data.

## 3. E2 cross-stretch pooling — needs the right corpus, then one shot
Untestable on 120 s excerpts (GiantSteps + Stage-7 are both excerpt corpora).
Production tracks are full-length and decode to multiple stretches, where
first-stretch-only analysis is a real exposure (intros/breakdowns). Next step:
assemble/verify a **full-length** evaluation slice (existing full tracks):
- Cheapest source: the Stage-7 corpus manifests' original full Beatport files
  if retained anywhere (they were excerpted to 120 s for the frozen corpus —
  check what survives on disk; do not re-download sources with unclear rights).
- Otherwise: newly collected full-length tracks with the same partition
  discipline (annotation via the Stage-8/9 instrument).
- Evaluate `classify_hpcp_pooled` mean vs median vs SHIP-first-stretch with
  paired CIs; pre-register before looking. Power: need ~600–1,000 tracks for
  +4–5pt resolution (RESEARCH §4) — a 230-track check can only confirm large
  effects; say so in advance.

## 4. Human ground truth — the unlock for everything else
Stage-8/9 infrastructure is complete and verified (schema v2, guidelines,
200-track sampling manifest disjoint from confirmation, blind tool v2/v3 with
calibration + adjudication modes, agreement analytics with insufficient-data
guards). **Zero annotations exist.** Recommended execution (unchanged from
Stage 9): calibration (12 Tier-S tracks, revealed-after-submit) → two
independent annotators × 200 tracks → agreement report → adjudication →
tier qualification → only then detector-vs-human evaluation. This unlocks:
mode-claims (currently capped by the 219-track parallel convention split),
honest E2/E3-style key questions, and Platt calibration validation.

## 5. Calibration — measurement path (no code shipped)
- Emit margins in production-adjacent detailed output (`detect_key_segments_detailed`
  mirroring `detect_bpm_detailed`: tonic_margin, mode_gap, winner_fit,
  runner-up + relationship) — logging-only change, no decision change.
- Fit Platt (2-param) on tonic_margin/fit using *derivation* labels; validate
  on adjudicated human subset (item 4). Never fit on the check partition.
- Current evidence: winner_fit ranks risk (11.8%→61.1% deciles, mid-range dip);
  tonic_margin is weak/non-monotone; BPM `confidence` is flat — treat scalar
  confidence as uncalibrated until proven otherwise.

## 6. Closed doors (do not reopen without new evidence types)
Temperley profiles · tuning estimation · symmetric BPM reranks · sub-bass
exclusion / genre-conditional chroma · gate-threshold-only moves · modal
entropy/gap rules · HPSS/CQT/front-end swaps without a full-length corpus ·
madmom/Essentia/librosa shipping (licence/wheel bars — RESEARCH §3) ·
segment-agreement rescue without first demonstrating rescue candidates exist.

## 7. Stage 7 priorities (recommended order)
1. **Human annotation pass** (item 4) — unblocks mode claims + calibration.
2. **E1 integration decision** (item 1) — maintainer authorization gate.
3. **Full-length corpus slice** for E2 cross-stretch pooling (item 3).
4. **Fresh confirmation strategy**: decide whether locked-241 is spent on E1-
   integrated detector, reserved for a pooled/calibrated frozen config, or
   supplemented by a newly collected ≥600-track labelled corpus (power math,
   RESEARCH §4). Do not spend it piecemeal.
5. Key-margin detailed output + Platt calibration on adjudicated labels (item 5).

## 8. Stage 3 carry-overs (unchanged owners)
GitHub token rotation incl. F-08 readonly endpoint (user action — runbook in
`.agents/environment/STAGE-3-CHANGELOG.md` §5) · clean-VM cycle (needs a VM) ·
Sentry project creation (user org action) · dummy interpolation test D-1
(post-restart, synthetic only).
