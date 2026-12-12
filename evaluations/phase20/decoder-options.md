# Decoder Options — Phase 20 WP2 Decision Record

*Evidence: `divergence-analysis.json` (Experiments A/B/C on the Phase 19
30-track subset, identical-input stages), Phase 19 decode harness, Phase 18
identical-PCM parity. No option is adopted on coverage alone; the chosen
candidate must still pass the 200-track gate (WP3/WP4).*

## Measured facts (A/B/C isolation)

- **Experiment A — codec decoding is nearly innocent.** Chromium
  `decodeAudioData` vs ffmpeg, both stereo@48000: sample counts identical
  (60/60 channels), RMS ratio median 0.9999. Bytes differ (0/60 SHA-equal —
  floating-point decoder implementation differences, peaks differ ~20%),
  but signal level/content match. The MP3 decoders are not the divergence.
- **Experiment B — downmix mode is downstream-irrelevant.** From identical
  Chromium-decoded stereo: mean/sum/left × (Offline render | JS sinc)
  window-BPM agreement vs Python: 24–25/30 offline, 25–28/30 sinc.
  Gain/content choice among these does not move decisions materially
  (detectors are level-normalizing); `mean` is chosen for level safety.
- **Experiment C — resampler is the remaining driver.** From identical
  ffmpeg mono@48000: Offline render 24/30, JS windowed-sinc **28/30**,
  linear 24/30 (vs Python first-30 s window BPM, aligned spans).
  Phase 19's 11/30 was measured against a *misaligned* Python reference —
  the Phase 20 production truncation bug (see report) made the comparator
  a different 50 s span — so 11/30 conflated span mismatch with decode
  differences. Corrected downstream agreement for the plain browser path
  (Offline render) is 24/30, sinc 28/30.

## Root cause of the Phase 19 divergence (three parts)

0. **Production truncation bug (found Phase 20, fixed):** `helper.command`
   capped binary stdout at 1,600,000 bytes while `decode_mono` requests up
   to 120 s × 8000 × 4 B = 3.84 MB, so short-track analysis silently heard
   the **last** 50 s, not the documented opening stretch (all 200 Phase 18
   reference segments were 400,000 samples = the truncated tail). Fixed by
   deriving the cap from `DECODE_SECONDS*DECODE_RATE*4`; regression-tested.
   Phase 18 parity conclusions stand (both runtimes saw identical samples);
   Phase 19's downstream comparator was span-misaligned and Phase 20
   recomputed it aligned.

1. **Production truncation bug (fixed Phase 20):** `helper.command` capped
   binary stdout at 1,600,000 bytes while `decode_mono` requests up to
   120 s × 8000 × 4 B = 3.84 MB. Short-track analysis silently received the
   **last** 50 s instead of the documented opening stretch.
   Fix: cap derived from `DECODE_SECONDS*DECODE_RATE*4` (3,840,000 B);
   regression test added. All Phase 18/19 Python references were recomputed
   post-fix for Phase 20 comparisons (Phase 18 parity itself remains valid:
   both runtimes analysed identical samples).
2. **Resampler response**: Chromium's resampler and a naive linear
   resampler diverge from libswresample enough to flip ~20% of window
   arbitrations; a Kaiser windowed-sinc (β=8.6, cutoff 0.97, half-width 32,
   centre-aligned, renormalized edges) recovers 28/30.

## Candidates

| Candidate | Verdict |
|---|---|
| A. Web Audio OfflineAudioContext resampling | Simple, but 24/30 downstream — below target. Retained only as comparison baseline. |
| **B. Deterministic JS preprocessing (mean downmix + resampler)** | **Selected, refined to swr-matched polyphase.** Zero deps, deterministic, explicit edges. Windowed-sinc: 28/30 subset but **188/200 (94.0%) on the full corpus — below the 95% gate**. Measured-impulse swr-match kernels (`ffmpeg_resample_kernel.js`, system-identified from production ffmpeg, not fitted to labels): **30/30 subset, 198/200 (99%) full corpus** widths downstream. Selected for Worker v3 + extension preview. |
| C. WASM FFmpeg/libswresample | Not adopted. Would match swr closest, but: multi-MB wasm core + JS glue in an MV3 extension, seconds-scale init, LGPL/GPL build-flag licensing review burden, and maintenance of a pinned binary — unjustified while B meets the subset target. Revisit only if B fails the 200-track gate. |
| D. WebCodecs | Not viable as sole path: browsers expose `AudioDecoder` but no MP3 demuxer; would still need a demuxing layer. Documented blocker, no dependency taken. |

## Decision

**Candidate B refined to swr-matched polyphase resampling**
(`tests/js/audio_preprocess.js` + measured kernels from
`scripts/phase20_measure_swr.py`) proceeds to Worker v3 integration and the
200-track benchmark — where it measured **198/200 BPM (99%) and 200/200 key**
agreement vs production Python through different decoders (WP4 artifacts).
The plain windowed-sinc variant missed the 95% gate at 188/200 and was
rejected on that measurement. Candidate C (WASM) remains unnecessary unless
a future corpus/browserset breaks the matched-filter approach; Candidate D
(WebCodecs) remains blocked on the absence of a browser MP3 demuxer.
