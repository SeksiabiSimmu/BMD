# BMD Detection Error Analysis — Stage 4

*Investigative stage. No production code was changed. Supporting data:
`evaluations/bmd-detection-failures.csv` (166 classified failures) and
`evaluations/bmd-detection-benchmark-summary.json` (metrics + bootstrap CIs).
Temporary analysis scripts (outside the repo): `%TEMP%\bmd-deep-analysis.py`,
`%TEMP%\bmd-hpcp-probe.py`. Findings labeled VERIFIED / LIKELY / UNCONFIRMED.*

## 1. Executive summary

- **Key (current production: HPCP+EDMA, KK fallback)** — on the frozen 284-track
  confirmation evaluation: **43.0% exact, 57.6% answered precision, 74.7% coverage**
  vs the previous KK/Goertzel detector's 21.8% / 48.1% / 45.4% (paired bootstrap
  95% CI for the exact-accuracy gain: **+14.1 to +27.8 points** — VERIFIED).
  Remaining errors concentrate in tonic-margin abstentions (53 of 72 refusals),
  parallel/fifth ranking errors (44 tracks), and modal ground truth (0% exact).
- **BPM** — synthetic suite 48/52 (failures: 3 double-time, 1 half-time; all
  octave-class, none random). On real music (Stage 8, 100 tracks): primary exact
  34%, primary-or-alternative 57% — the structured alternatives carry real signal
  that the primary pick discards. Confidence labels do **not** calibrate on real
  music (the 'high' bucket was 1/14 exact).
- The largest measured wins available now are **not** new algorithms: HPCP already
  captured the representation win. What remains is gate/abstention policy,
  modal honesty, and BPM alternative-ranking — in that order.

## 2. Frozen production baseline

Production at `9416491` (VERIFIED against code + artifacts):

- **Key:** `detect_key_segments` dispatcher — peak-HPCP (numpy, first stretch ≤60 s)
  + EDMA profiles primary; bass-weighted Goertzel chroma + Krumhansl–Kessler pooled
  fallback; shared two-stage gates (tonic ≥0.05, mode ≥0.015, fit ≥0.45); output
  shorthand (`Am`, `C#`). `detect_key` (samples API) remains KK-only.
- **BPM:** `detect_bpm_detailed`/`bpm_from_segments` (Stage 7 structured result) —
  Fourier tempogram per 30 s window, octave/swing arbitration, section clustering,
  ambiguity taxonomy; `detect_bpm()` wrapper and TBPM semantics unchanged.
- **Historical KK key baseline (pre-HPCP):** 24.7% exact-any / 53.4% precision /
  46.2% coverage on GiantSteps+ 600 (re-derived exactly from
  `evaluations/giantsteps_results600.json` this stage).
- **Current-detector holdout (Stage 2, frozen, single evaluation):** variant G
  numbers above; baseline A on the same 284: 21.8% / 48.1% / 45.4%.
- **Synthetic:** BPM 48/52, key 36/36 — reproduced this stage (not a real-world claim).

## 3. Detection architecture overview

Audio → `decode_segments` (mono 8 kHz; ≤150 s: first 120 s; longer: 3–4×30 s
spread windows) → **BPM:** per-window tempogram readings → arbitration/clustering
→ structured result (primary + rival + ambiguity + decomposed confidence) ;
**Key:** HPCP chroma (or KK fallback blocks) → profile correlation → tonic gate →
mode gate → fit gate → shorthand tag. Both feed tags only after encode-time
analysis on the downloaded source; failures degrade to no-tag, never failed
downloads. Full parameter/config record: `evaluations/key-detection-config.json`.

## 4. Key detection failure analysis

Error taxonomy on the 284-track holdout for the shipped detector (G), from
`bmd-detection-failures.csv`:

| Category | n | Reading |
|---|---|---|
| refused | 72 | Gates: tonic margin 53, mode gap 14, min fit 5 |
| other | 32 | Unclassified pitch-class errors |
| parallel | 23 | Same tonic, wrong mode (dominant-chord pull) |
| fifth | 21 | Dominant-related tonic wins |
| modal_gt | 7 | Modal GT forced into major/minor |
| relative | 4 | Relative major/minor (shared pitch classes) |
| semitone | 3 | Adjacent tonic |

Findings:

- **Abstention is now tonic-margin-bound (VERIFIED).** With HPCP chroma, fit rarely binds (5/72); the tonic gate decides. On the pre-HPCP detector the same gate bound 53% of refusals — HPCP improved ranking enough that *certification*, not ranking, is the constraint.
- **Parallel+fifth = 44 answered errors (VERIFIED)** — the largest *answered* error classes. These are profile/chroma ambiguities (dominant chord ≈ parallel major evidence; fifth-related tonics share most pitch classes), not confidence failures: many sit in high fit bins (see §7).
- **Modal GT: 0% exact across every variant ever measured (VERIFIED)**; the hypothesis space has no modal classes, so modal tracks are either refused or misnamed as major/minor. This is a *design* limit, not a tuning bug.
- **Genre extremes persist under HPCP (VERIFIED, holdout):** Electro House 62.5% exact / 79% precision (best), Progressive House 46.9%, Deep House 41.2%, but **Drum & Bass 26.7% exact at only 30.8% precision** and House 11.8% (n=17, wide uncertainty). DnB's breakbeat + sub-bass remains the worst case on every detector tried.
- **Recoverability:** of 155 baseline refusals, G correctly answers a large share (net +60 exact vs baseline, 87 gained / 27 lost). Remaining refusals with correct pooled winners exist (Stage 1 measured 46 such tracks under KK; G's gate attribution shows the same shape) — recoverable only via better tonic evidence, not lower thresholds (Stage 8 simulation: loosening trades ~1 correct per 2–3 incorrect).

## 5. BPM detection failure analysis

Synthetic failures (VERIFIED, reproduced this stage): `four_floor` 40→80 (below
the 50 BPM floor — folds by design), `hiphop`/`hiphop_hats` 72→144 (offbeat hats
read as the beat), `sparse_half` 140→70 (sparse accent evidence). All four are
**octave-class** errors; zero random-tempo errors (mean |err| on correct = 0.00).

Real-music evidence (Stage 8 documented, `BPM_KEY_AUDIT.md` Workstream C):
primary exact 34/100, **primary-or-alternative 57/100**; ambiguity distribution
section-disagreement 24, double-time 23, half-time 16, swing-related 12,
insufficient-evidence 17. Interpretation (VERIFIED from audit): the *alternative*
hypothesis is correct on a further 23 tracks — primary selection, not tempo
perception, is the bottleneck. DnB (174 BPM material) is the genre where
double/half conventions collide most (audit Stages 2–7 all record this).

Code points (VERIFIED paths): `_detect_window` (tempogram + harmonic scoring),
`_aggregate_windows` (section clustering), `_relationship`/`_confidence_label`
(Stage 7 taxonomy). No BPM algorithm changes are proposed in this stage;
confidence labels must not be presented as probabilities (Stage 8: 'high' bucket
1/14 exact — periodicity strength does not track octave correctness).

## 6. Genre-specific performance

Key, holdout (G vs A): improves nearly everywhere (Electro +46 pts exact,
Progressive House +19, Deep House +15, DnB 0%→27%) except House (small n).
BPM: genre effects documented qualitatively in the audit stages (DnB octave
conventions, hip-hop half-time feel, swing in house/techno) — no per-genre BPM
table exists in committed artifacts; producing one needs per-track BPM rows
(Stage 5 input).

## 7. Confidence and abstention analysis

- **Key fit calibrates monotonically** (holdout G: fit 0.45–0.55 → 25% precision,
  0.55–0.65 → 24%, 0.65–0.8 → 47%, ≥0.8 → 66%): useful ranking signal, still not
  a probability (VERIFIED).
- **Refusals are honest but expensive:** raising coverage by loosening gates was
  simulated in Stage 8 (~1 correct per 2–3 incorrect added) — abstention is
  currently the precision-preservation mechanism (VERIFIED).
- **BPM labels miscalibrate at the top:** 'high' confidence was the *worst*
  bucket on real music (1/14) while 'moderate'/'low' were far better — a
  presentation hazard, mitigated by BMD's "score, not probability" wording.

## 8. Failure taxonomy

Machine-readable: `evaluations/bmd-detection-failures.csv` (166 rows: 162 key
failures from the frozen holdout under G — every non-exact answered/refused track
with gt, pred, margins, gate, probable cause — plus 4 synthetic BPM failures).
Probable-cause classes: tonic-evidence split, mode undecided, weak fit,
parallel-mode inversion, fifth relation, modal forced-choice, relative-key
ambiguity, semitone neighbours, and (BPM) octave-up/offbeat and sparse-signal
half-rate wins. **Recoverable** flags mark refusals whose pooled winner was
correct (gate-bound, not ranking-bound).

## 9. Experimental findings (isolated; tuning partition only for probes)

- Temperley / Temperley-2005 profiles *hurt* on EDM (−11/−7 net vs KK, tuning
  subsample) — rejected. EDMA-on-Goertzel ≈ baseline (+2).
- Tuning estimation: neutral in HPCP (net −1/120), harmful composed with KK on
  holdout (−11) — not shipped.
- Segment-agreement rescue: **zero rescues in 404 evaluated tracks** in both
  designs (per-stretch and block-group) — rejected as designed.
- HPCP sensitivity probes (tuning 120, shared FFT): production config sits on a
  flat optimum — decay 0.5/1.0/1.5 and peaks 30/60/120 all within ±1 exact track
  of production (PyTorch-free numpy path). **No parameter change justified.**
- Peak-HPCP itself is the win: +13 net (KK profiles) / +60 net (EDMA) paired
  tracks on holdout; bootstrap CIs exclude zero for both.

## 10. Performance and reliability findings

Detector latency (holdout harness): KK 1.19 s/track, HPCP 0.56 s/track; local
synthetic: HPCP 38 ms vs KK 313 ms per 32 s segment (VERIFIED). NumPy import
45 ms once per process, FFT working set ~0.25 MB traced. Fallback verified for
missing/corrupt NumPy, extraction exceptions, and timeouts (Stage 3 tests).
Decode dominates wall time on long tracks (spread-window design) — unchanged.

## 11. Root-cause assessment (ranked)

1. **Tonic certification bound** — gates refuse correctly-ranked tracks (53/72 G refusals are tonic-margin). (VERIFIED)
2. **Parallel/fifth ranking errors** — 44 answered errors; profile geometry, not confidence. (VERIFIED)
3. **Modal hypothesis absence** — 0% on modal GT by construction. (VERIFIED)
4. **Genre extremes (DnB)** — breakbeat/sub-bass chroma corruption persists across representations. (VERIFIED for key; LIKELY mechanism)
5. **BPM primary-vs-alternative selection** — 23/100 real tracks have the right answer in the rival slot. (VERIFIED, Stage 8)
6. **BPM/KK confidence miscalibration at the top bucket.** (VERIFIED, Stage 8)

## 12. Prioritized improvement roadmap

| # | Improvement | Evidence basis | Stage-5 validation |
|---|---|---|---|
| R1 | **BPM alternative-ranking fix**: use ambiguity-class priors (genre-free features: section agreement, swing flags) to pick primary vs rival | 23/100 alt-correct (Stage 8) | Tuning-partition BPM eval; needs per-track BPM rows (generate once, freeze) |
| R2 | **HPCP all-stretches pooling** (currently first stretch ≤60 s) | Untested variant; plausible +coverage on long intros | Tuning subsample A/B vs shipped config |
| R3 | **Gate recalibration on full tuning partition** (316) with precision-at-coverage curves | 46 correct-winner refusals (KK era); G tonic-bound refusals | Frozen-split protocol; report curves, adopt only if CI excludes current point |
| R4 | **Modal honesty**: refuse (don't rename) when pitch-class set fits a modal centre better than either conventional key — needs modal templates as *refusal* evidence only | Modal 0% exact, 43% answered-wrong (KK era) | Modal subset metrics; no modal labels claimed |
| R5 | **DnB-specific chroma hardening** (sub-bass band limiting in HPCP peaks) | DnB 30.8% precision under G | Per-genre backtest before any adoption |
| R6 | Fresh confirmation corpus (disjoint ids) for final configuration | Holdout spent | §9 protocol from Stage 3 report |

Explicitly not recommended: threshold loosening without R3's curves; Temperley profiles; segment-agreement rescue as gated; tuning estimation as default; ML/DL detectors without beating G on tuning by a wide margin.

## 13. Recommended Stage 5 implementation plan

1. **Freeze** current production config (done: `key-detection-config.json`).
2. **Generate per-track BPM rows** on the tuning partition (primary, alternative, ambiguity, GT) — the missing artifact for R1.
3. **R2 probe** (all-stretches HPCP pooling) on tuning subsample; adopt only if it beats shipped config at paired significance.
4. **R3 curves** from stored tuning rows + full-316 tuning run for the chosen representation; pick operating point, document in config manifest v2.
5. **R1** alternative-ranking classifier (features already in structured result; no detector change).
6. **R4** modal-refusal rule from pitch-class-set fit; validate modal subset honesty (refusal↑, wrong-answer↓, exact unchanged-or-better).
7. Regression: synthetic suites + full CI; independent review; *then* fresh-corpus confirmation (§K of Stage 3 report) before any release claim.

---

*Evidence index: `evaluations/bmd-detection-failures.csv`, `evaluations/bmd-detection-benchmark-summary.json`, `evaluations/giantsteps_results600.json`, `evaluations/key-detection-config.json`, `BPM_KEY_AUDIT.md` (Stages 1–8), `tests/key_benchmark.py`, `tests/audit_bpm_key.py`, `app/helper/audio_core.py` (production), `app/helper/key_experiment.py` (research). No production code was modified in Stage 4; working tree contains only this report + the two supporting data files.*