# BMD Stage 8 Report — Human Ground Truth, Annotation Quality & Independent Validation

*Infrastructure complete; **zero human annotations exist**. Agreement and
human-ground-truth detector evaluation are explicitly pending — nothing below
presents infrastructure as empirical human validation.*

## Executive summary

Stage 8 built the complete human-annotation system (versioned schema,
plain-language guidelines with a synthetic calibration exercise, blind
two-annotator tooling, agreement analytics with insufficient-data guards,
adjudication schema, sampling manifest for the first 200 tracks) and verified
it end-to-end, including a DOM-level blindness audit. No annotators were
available in this environment, so **human-labelled tracks = 0** and every
human-dependent statistic correctly reports *pending* rather than a number.
The one empirical result obtainable without humans — why the two existing
label tiers disagree — is quantified (§Reference-tier comparison).

## Starting-state verification

- HEAD `9416491` on `main`, in sync; production diff vs HEAD empty throughout.
- Stage 7 corpus manifest SHA-256 recomputed and **matches** the partition
  manifest record (`e6e16817…`); partitions disjoint and complete (309/230/241);
  spot-checked audio SHA-256 against the extracted corpus file — match.
- Stage 7 baseline reproduced on the dev partition in Stage 7 (SHIP 25.2% exact
  vs `keys_txt`, 20.4% vs store metadata; BPM 62.8% primary vs store tempo) —
  commercial-tier references, not human ground truth.

## Annotation progress

| Metric | Count |
|---|---|
| Tracks selected (sampling manifest) | 200 (104 dev + 96 validation, confirmation excluded) |
| Unique tracks with ≥1 completed human annotation | **0** |
| With two independent annotators | **0** |
| Adjudicated | 0 |
| Unresolved | 200 (awaiting annotators — recorded as selected, not annotated) |
| Unusable audio | 0 known |

Sampling: stratified round-robin over (genre × mode-family), seed 20261209,
first 200 dealt, two annotator slots (A/B) and two batches pre-assigned per
track in `evaluations/stage8-sampling-manifest.json`. Calibration: 12 Tier-S
synthetic tracks with construction-known answers (never detector-generated).

## Annotation quality

Infrastructure: `tests/stage8_annotation_quality.py` (schema/provenance
validation, duplicate detection, BPM agreement incl. exact/±1/±2%/half/double
classification on log-ratio grounds, tonic circular distance, mode Cohen's
kappa, Krippendorff alpha nominal, confidence exact-rate/kappa, confusion
classes) — with a hard guard: **below 10 paired tracks it reports
`insufficient_paired_annotations` and computes nothing**. Tests: 12 unit tests
green (validation, guards, agreement fixtures, blindness literals, sampling
integrity). Empirical agreement: **pending** (0 paired annotations exist);
no statistic is reported.

## Reference-tier comparison (keys_txt vs Beatport store metadata, 780 tracks)

Taxonomy over normalized (pitch-class, family) pairs
(`stage8-reference-tier-comparison.json`):

| Class | n |
|---|---|
| agree (incl. 71 enharmonic-only spellings) | 79 |
| parallel (same tonic, major↔minor) | 219 — **all** in one direction: `keys_txt`=minor vs store=major |
| unknown label in ≥1 tier | 281 |
| other | 115 |
| relative | 49 |
| fifth | 19 |
| modal vs major/minor | 11 |
| semitone | 7 |

Interpretation (evidence-based, not score-shopping): verbatim agreement is
8/780; after enharmonic normalization 79/780. The dominant systematic pattern
is a **mode-convention split** (analyst labels minor where store metadata says
major on the same tonic — 219 tracks, zero in the reverse direction), plus a
large missing-label mass (281). Neither tier is treated as truth here; the
planned human pass adjudicates which convention matches listening evidence,
track by track, without merging tiers.

## Detector evaluation

**Pending human ground truth.** `stage8-detector-evaluation.json` records
`pending_human_annotations` with 0 labelled tracks; `tests/stage8_benchmark.py`
evaluates detectors only on completed human annotations and refuses
confirmation-partition tracks by construction (tested). Commercial-tier
numbers from Stage 7's dev run are referenced as such, never as human GT.

## Confirmation protection

The 241-track confirmation partition remains **unevaluated and untouched**:
sampling is drawn exclusively from dev+validation (verified 0 overlap),
benchmark loaders reject confirmation ids, and no Stage 8 artifact contains
confirmation results. Immutability: Stage 7 manifests verified by checksum at
stage start and never rewritten (all Stage 8 data is in new files).

## Production integrity

- Production files changed: **none** (empty diff vs HEAD over all production paths).
- Detector behaviour changed: **no**.
- Tests: full suite **426 OK (skipped=3)** incl. new Stage 8 units; synthetic
  suites reproduced earlier this session (48/52 BPM, 36/36 key) on identical code.
- CI: not run (push prohibited); HEAD remains CI-green `9416491`.
- Commits/tags/pushes: **none**.

## Limitations

1. **No human annotators were available** — the central limitation of this
   stage; infrastructure completion is not ground-truth completion.
2. Modal coverage remains 11 flavour-labelled tracks (target ≥40 unmet);
   human annotation is the only path to modal ground truth.
3. Commercial tiers disagree systematically (mode convention + missingness);
   any accuracy measured against either alone is tier-relative.
4. Annotation tool isolation is per-browser-profile localStorage — adequate
   for a small trusted annotator pool, not a security boundary; the blindness
   audit verifies label/prediction absence in DOM and exports, which *is*
   the operative guarantee for unbiased labelling.
5. Agreement statistics await ≥10 paired tracks by design.

## Recommendation for Stage 9

1. **Run the human pass**: two independent annotators × 200 sampled tracks
   (tool + guidelines ready), calibration first, adjudication per schema;
   publish agreement (kappa/alpha with CIs) before any detector claim.
2. Re-evaluate SHIP/KK/POOL_MEAN against human labels on the labelled subset;
   only then revisit gate calibration (tuning partition) and the POOL_MEAN
   adoption question with human-tier evidence.
3. Modal cell: commission modal-repertoire tracks into the corpus via the
   same tooling until ≥40 human-labelled modal tracks exist.
4. Keep confirmation (241) locked until a frozen final configuration exists.
