# Phase 18 Parity Contract — Python production vs portable JS prototype

*Status labels: [EXACT] behaviour must reproduce bit-for-bit at decision level;
[NUMERIC] float results may differ only below stated tolerance;
[GAP] not yet implemented in JS (Phase 18 closes GAPs marked →done);
[UNVALIDATED] cannot be validated without human annotations.*

## BPM pipeline (production: `audio_core.py`)

1. **Decode** [EXACT-input]: ffmpeg → mono f32le @8000 Hz → `array('f')`
   samples. Segments: ≤150 s tracks = one opening stretch
   (`decode_mono`, ≤50 s); longer = 3–4 seeked 30 s windows spread over the
   track (`decode_segments`). JS receives identical decoded samples via the
   parity harness (no JS decode in this phase except 16-bit WAV loader).
2. **Window slicing** [EXACT]: stretch ≤35 s = one reading; longer sliced
   into 30 s windows (hop 30 s) + tail window if ≥10 s remains. Window
   centres for sections: start+15 s.
3. **RMS envelope** [EXACT]: frame 256, hop 128, prefix sums; <512 samples → [].
   Onset env = positive first difference; steady-signal gate at 5% of mean RMS.
4. **Tempogram** [EXACT-decisions]: Goertzel magnitude at grid 50–300 BPM
   step 0.5 (501 pts), score = mag(f)+0.5·mag(2f)+0.33·mag(3f) at f=bpm/60,
   frame rate 62.5 Hz. Peak = first maximum in grid order.
5. **Arbitration chain** [EXACT, order matters]: swing (divisors 2,3;
   harm gates 0.55/0.8, deviation/sec gates, tempo-prior tiebreak) →
   double-time (harm≥0.55, prior prefers half, offbeat≤0.42) → subdivision
   guard (accent modulation; prior agreement required) → octave preference
   ×2 (subharmonic≥0.8, prior ratio≥0.35) → parabolic interpolation
   (clamped ±1 bin) → clamp [50,300].
6. **Rival/confidence** [EXACT-decisions, NUMERIC-confidence ±0.02]:
   alt = strongest octave rival if ratio ≥0.55 (contested ≥0.70);
   window confidence = clamp(1 − meanScore/peakScore, 0, 0.99);
   gated iff magnitude and score both < 5× their means.
7. **Aggregation** [EXACT]: readings cluster within 2.5% (running weighted
   mean, weight=min(max(strength,evidence),25)); valid-path weighted
   confidence/coverage; rescue path (≥3 gated windows agreeing,
   evidence ≥2.5 each, confidence capped 0.49); section-disagreement and
   octave-rival branches; ambiguity labels incl. `swing-related`;
   confidence label thresholds 0.8/0.55/0.3 with contested caps.
8. **E1** [EXACT]: swap bpm/alt iff ambiguity=`half-time` and
   prior(alt)/prior(primary) ≥1.4; markers `e1_applied`/`e1_original_bpm`;
   candidates/confidence preserved. Store-convention evidence only —
   [UNVALIDATED] for perceived tempo.
9. **Refusals** [EXACT]: empty/short/silence/DC/non-finite → `bpm: None`
   (detail `insufficient-evidence`); rescued readings withheld by
   `detect_bpm`. Rounding: Python banker's rounding at every `round()`.

JS status: steps 3–6 were ported in Phase 14 ([EXACT] on golden).
Phase 18 adds steps 2, 7, 8 (window slicing, aggregation, E1) → full pipeline.

## Key pipeline (production: `detect_key_segments`)

1. **Input**: finite-filtered segments (Phase 12 guard); non-finite dropped,
   none left → refusal. [EXACT]
2. **HPCP (primary)** [EXACT-decisions, NUMERIC-chroma]: first segment,
   ≤60 s; frames 4096/hop 2048, symmetric Hann, |FFT| peaks (local maxima,
   20–3500 Hz), top-60 by magnitude, harmonics 1–4 at 1/h decay with
   fractional pitch split, per-frame L1-normalize, mean-pool, renormalize.
   Any failure/no frames → chroma `None` → fallback (step 4).
3. **EDMA scoring** [EXACT gates]: Pearson correlation vs EDMA profiles;
   tonic stage (both modes compete, margin ≥0.05) → mode stage
   (|Δ| ≥0.015) → min-fit ≥0.45. A chroma that exists but fails gates is a
   **refusal verdict — no fallback** (Policy A).
4. **Goertzel fallback** [EXACT when invoked]: 4 s blocks (energy ≥1e-7),
   ≤8 spread picks, Hann-windowed Goertzel powers C2–B5 (mean-removed),
   octave weights (3, 2, 1.4, 1), chroma normalize, opening/closing blocks
   ×1.5, KK profiles, same gates. This is the Phase 14 JS path and the
   Phase 17 Policy B/C comparator. Modal material enters only as major/minor
   forced choice — refusals are the modal safeguard. [UNVALIDATED] accuracy.
5. **Output** [EXACT]: `_PITCHES[tonic] + ('m'|'')`, Camelot code alongside,
   `TKEY`/`INITIALKEY` formats unchanged (Phase 12).

JS status: step 4 was ported in Phase 14 (31/31 golden vs Python fallback).
Phase 18 adds steps 2–3 (FFT HPCP + EDMA, Policy A) →done; fallback kept as
separate experimental path (detectKeySegments with `policy` option, default
`'A'`; `'B'`/`'C'` selectable for experiments only, never production-wired).

## Known intentional differences (documented, not bugs)

- JS HPCP uses a hand-written radix-2 FFT (float64) vs NumPy FFT: magnitudes
  may differ ~1e-12 relative; peak-pick ties can flip borderline frames.
  Decision-level parity is measured, not assumed (WP4 catalog).
- JS confidence in fallback/gated paths mirrors formulas; HPCP confidence
  does not exist in Python either (gates only) — no invented values.
- WAV loader accepts only PCM16 mono (fixtures); production decode is
  ffmpeg-side in both runtimes during this phase.

## Cannot be validated without human annotations [UNVALIDATED]

Perceived-tempo accuracy (incl. E1 sign), store-BPM accuracy of the human
set, key accuracy incl. modal/ambiguous material, confidence calibration
vs correctness, genre performance. Runtime agreement ≠ accuracy.
