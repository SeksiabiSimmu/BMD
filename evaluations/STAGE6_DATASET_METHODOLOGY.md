# Stage 6 Dataset Methodology

## Tiers

| Tier | Source | Status |
|---|---|---|
| T (tuning) | GiantSteps+ `tuning_ids` (316) from the frozen Stage-2 split | Existing; used for calibration only |
| C (confirmation, spent) | GiantSteps+ `confirmation_ids` (284) | Consumed in Stage 2 for G-family selection; regression reference only, never independent evidence again |
| **S (this stage)** | **Fresh synthetic corpus, generator `tests/stage6_corpus.py`, seeds disjoint from `tests/audit_bpm_key.py`** | **New independent-by-construction corpus (368 tracks)** |
| R (real, fresh) | GTZAN (HF `storylinez/gtzan-music-genre-dataset`), GiantSteps non-plus (Zenodo) | **Assessed and rejected this stage** (below) |

## Why no fresh real corpus (documented limitation)

- **GTZAN** (HF mirror, ungated): audio+genre only — no key or BPM ground truth in
  the release. Without verified key annotations it cannot confirm key detection.
- **GiantSteps (non-plus)**: same Beatport provenance as GiantSteps+ (commercial
  metadata, not human-verified keys) and potential track overlap with the 600 —
  independence would be nominal at best. Dedup by Beatport id would still leave
  shared annotation methodology/bias.
- Kaggle/licensing-gated sources were not used. A qualifying real corpus
  (independent human key+BPM annotation, disjoint ids, sufficient EDM/modal
  representation) remains future work; Stage 6 does not manufacture one.

## Tier-S corpus (368 tracks, 16 s, 22050 Hz mono WAV, generated in `%TEMP%\bmd-stage6-corpus\`)

Cells: edm 120 (four-floor major/minor across all tonics + detune/sparse/modulation/
relative-ambiguous overlays), dnb 48 (174 BPM breakbeat-style, bass-boosted),
house 48, techno 48, hiphop 40 (swung 16ths), modal 64 (dorian/phrygian/lydian/
mixolydian ×16). Ground truth is exact by construction (generator parameters):
key candidates (relative-ambiguous cell lists both tonics; modulation cell GT is
the first key, documented in the manifest), grid BPM (swing is subdivision
placement only), detune cents, per-track seed (`20261209 + index×7919`) and
SHA-256 (see `evaluations/stage6-corpus-manifest.json`, the reproducible record;
audio itself is regenerable byte-identically and deliberately not committed).

Annotation honesty: synthetic GT encodes *intended* harmony; it cannot measure
annotation ambiguity, mastering artifacts, or repertoire bias of real music.
Tier-S results are therefore always reported as synthetic-tier evidence and were
cross-checked against real tuning-partition audio before any adoption decision
(the modal-template rule that looked perfect on Tier-S was rejected on exactly
that cross-check).

## Partition discipline for Stage 6

- Tuning decisions: Tier-S + real tuning partition (316) only.
- Confirmation partition (284): not accessed this stage (already spent in
  Stage 2; re-running it would not be independent).
- Pre-registered adoption bar (fixed before Tier-S results): a candidate is
  adopted only if its paired exact-accuracy CI on fresh data excludes 0 in the
  positive direction, with no precision regression beyond noise. No candidate
  met it; production is unchanged.
