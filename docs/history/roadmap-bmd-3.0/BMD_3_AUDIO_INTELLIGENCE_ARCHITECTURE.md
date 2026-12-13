# BMD 3.0 — Audio Intelligence Architecture (Prompt 7)

## 1. Preservation rule (hard constraint, honoured)

`audio_core.py` detectors are **untouched**: BPM (tempogram + E1 prior swap), key (HPCP+EDMA primary, Goertzel/KK fallback), confidence/ambiguity semantics, rescued-BPM withholding, refusal-over-guess gates. Prompt 7 *wraps* them (`analyse_segments` over `decode_segments`, exactly as the download pipeline calls it), labels their version in every report (`bpm_key_algo: 'bmd-audio-core-production (E1 tempo prior + HPCP/EDMA key, KK fallback)'`), and changes nothing. No detector is promoted by this work.

## 2. Pipeline (`app/helper/intelligence.py`, algo `bmd-intelligence-1`)

Per track, sections degrade independently (recorded `*_error`, never fabricated, audio never modified):

1. **Probe** — ffprobe streams: codec, measured bitrate, sample rate, channels, duration.
2. **Loudness / true peak** — existing BS.1770 ffmpeg `loudnorm` measurement (`helper.measure_loudness`), integrated LUFS + true-peak dBTP.
3. **Clipping + dynamic range** — one streaming native-rate decode: full-scale/near-full-scale counts, longest clipped run, classification `present|suspected|none` (heuristic thresholds in `clip_stats`), 1 s-RMS percentile dynamic range (p95/p10, capped 60 dB).
4. **Silence** — ffmpeg `silencedetect` (−50 dB, 0.5 s): ratio, leading/trailing, longest interval.
5. **Spectral** — 22.05 kHz/60 s Goertzel band energies (9 log bands, reusing `audio_core._goertzel_mag`): centroid, 85% rolloff, HF (>8 kHz) energy ratio, band distribution. **Labelled band-energy approximation**, not a full FFT spectrum; Nyquist 11.025 kHz bounds the HF claim.
6. **BPM/key** — preserved production path (§1), mirrored onto tracks only when not rescued/refused (same rules as tagging).
7. **Fingerprint** — chroma-sequence over the detector decode windows: per 4 s block `[offset, top1, top2, energy]` from the same `_octave_powers/_chroma` the key detector uses. Similarity = best ±3-block alignment match fraction (both top-2 pitch classes must agree).

**Quality assessment** = the objective measurements above plus factual `indicators` (e.g. "Clipping present: 0.4% of samples", "Energy above 8 kHz: 0.12%"). There is **no composite quality score**, and bitrate is reported as a measurement with the explicit caveat that it alone proves nothing about quality.

## 3. Fingerprinting — what it is and is not

Evaluated options: (a) Chromaprint/AcoustID — the industrial answer, but its fingerprint is a custom FFT-landmark algorithm with an external C library we do not ship; adopting it would mean a new native dependency + licence surface for one feature. (b) Chroma-sequence (chosen): stdlib-only on existing seams, deterministic, versioned (`fingerprint.version: 1`), explainable. (c) Raw-audio hashing — brittle to any transcode. 

Semantics are conservative by design: acoustic groups require similarity ≥ 0.95 over the full sequence (identical recordings: 1.0 in tests; +2-semitone transposition: 0.0). Report-only (`acoustic_match` in duplicates) — remixes/edits/live versions share harmony and *can* approach high chroma similarity, so nothing is ever merged or deleted on fingerprint evidence; the UI labels it a match to review, not proof. Exact-file duplicates remain SHA-256-proven separately.

## 4. Persistence & caching (schema v3)

`analysis_reports(id, track_id, algo_version, created, source_size, source_mtime, report_json)` — append-only, versioned; headline fields mirrored to `tracks` (loudness, true peak, clipping, spectral ×3, silence ×3, dynamic range, fingerprint, analysed_at, analysis_version). Cache rule: latest report with current `algo_version` + matching `(source_size, source_mtime)` is served without re-decoding; any file change re-analyses exactly once. Migration v2→v3 is additive with the verified-backup pattern (`.pre-3.0-v2.bak`); downgrade to v2 code ignores new columns/tables safely (v4+ still refused).

## 5. Benchmarks (preserved-detector characterisation)

`scripts/benchmark_intelligence.py` + corpus `bmd-synthetic-v1` (seed 20261007, CC0, fully generated — no external audio, provenance in script + `evaluations/audio-intelligence/BENCHMARK.md`). Measured locally (Python 3.12.16, **Goertzel/KK fallback — no NumPy on this machine**): BPM 6/7 exact + 1 half-tempo (200→100), key 1/6 exact on the fallback path against pure-sine progressions (a known fallback weak spot; production HPCP path separately measured 43.0% exact on the GiantSteps holdout — see `BPM_KEY_AUDIT.md`), clipping planted→present / clean→none, spectral ordering correct, fingerprint identical=1.0 / transposed=0.0, median case 0.53 s, peak traced memory ≈8.7 MB. **No detector change is justified by these numbers** — synthetic≠human-labelled (0 labels to date); promotion still requires statistically significant gains on human data + independent review.

## 6. Surfacing

Dashboard track detail: intelligence panel (loudness/TP/clipping/dynamic range/silence/spectral/bands/source/fingerprint count/indicators/algo versions) fed by `intelligence.report`, with **Run deep analysis** (`intelligence.analyse`, threaded lane, 140 s SW budget, idempotency-cacheable as mutating). Downstream jobs (download-time BPM/key) remain the source for tags; deep analysis additionally mirrors detector fields onto `tracks` only under the same rescue/refusal rules.
