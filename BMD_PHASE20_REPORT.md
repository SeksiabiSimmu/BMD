# BMD Phase 20 Report — Audio Decode Equivalence & Controlled Extension Preview

*Decode divergence isolated to its sources, a matched deterministic JS
preprocessing path built and measured at 198/200 BPM + 200/200 key decision
agreement through different decoders, and a flag-gated extension preview
integrated. A pre-existing production truncation bug was found and fixed.
Python remains authoritative; no detector policy changed; no commits.
Parity ≠ accuracy (0 human labels).*

## Initial state

HEAD `9416491`; Stage 6–19 tree intact. Phase 19 artifacts reused (decode
harness, persistent corpus, parity reports). Serena (HTTP MCP: decode/facade
references) and Context7 (MDN Web Audio; FFmpeg swresample docs) used;
Playwright for Chromium decode/E2E runs; Sentry/GitHub not applicable.

## WP1 — Divergence isolation (Experiments A/B/C)

Refs: `evaluations/phase20/divergence-analysis.json` +
`experiment-configurations.json` (ffmpeg 9.1, Chromium via Playwright).

- **Exp A (decoder):** Chromium vs ffmpeg stereo@48k — sample counts
  identical (60/60), RMS ratio median 0.9999, bytes never identical
  (float decoder rounding; peaks differ). **Decoder ≈ innocent.**
- **Exp B (downmix):** identical decoded stereo → mean/sum/left ×
  (Offline|sinc): downstream 24–28/30 regardless of mode. Downmix choice
  is not the driver (detectors are level-normalizing).
- **Exp C (resampler):** identical ffmpeg mono@48k → Offline 24/30,
  linear 24/30, windowed-sinc 28/30 vs Python first-30 s window.
  Resampler response is the remaining flip driver.
- **Production bug found (root cause of part of Phase 19's 11/30):**
  `helper.command` capped binary stdout at 1,600,000 bytes while
  `decode_mono` requests up to 120 s×8000×4 = 3.84 MB — short-track
  analysis silently received the **last** 50 s instead of the documented
  opening stretch (all 200 Phase 18 reference segments were exactly
  400,000 samples, the truncated tail; sample-exact match at +70 s offset
  on the 120 s previews). Phase 19's downstream comparator compared
  browser-first-30s against Python-last-50s-span windows — conflating span
  mismatch with decode differences. Aligned, the plain browser path is
  24/30, not 11/30.

## Production fix (the one production-code change)

`helper.py`: binary tail cap derived from
`DECODE_SECONDS*DECODE_RATE*4` (3,840,000 B) instead of the stale fixed
1,600,000 B. This restores the documented opening-stretch behaviour;
detectors/thresholds unchanged. Regression tests:
`test_binary_cap_covers_full_decode_mono_stretch` +
`test_command_binary_delivers_full_stretch` (test_phase20.py), plus the
pre-existing 30 s alignment test still passes. **Behavioural consequence
to note:** short-track analysis now hears the opening 120 s (windowed)
instead of the last 50 s — musically the documented intent, but detector
outputs on real files will change where intro/outro differ. No label
evidence exists to prefer either span; the fix aligns code with its own
documented contract (`decode_segments` docstring), and golden/audit
fixtures (direct detector calls) are unaffected.

## WP2 — Decoder options & decision

`evaluations/phase20/decoder-options.md`. A Web Audio Offline render:
24/30. B deterministic JS preprocessing: windowed-sinc 188/200 full-corpus
(94.0%, below the 95% gate) → refined by system identification to
**swr-matched polyphase resampling** (measured ffmpeg impulse kernels,
30/30 subset) → **198/200 (99%)**. C WASM FFmpeg: evaluated, not adopted
(multi-MB core, init cost, licensing review burden — unjustified now B
meets targets with zero deps). D WebCodecs: blocked (no browser MP3
demuxer). **Selected: B-refined (mean downmix + swr-matched resampler).**

## WP3/WP4 — 200-track benchmark (chosen candidate)

`evaluations/phase20/decode-parity.json` + `mismatch-catalog.json` +
`real-audio-parity.md` (Phase 18 file, identical-PCM; new decode-parity is
the through-decoder benchmark). Browser (Chromium decode → mean downmix →
swr-match) vs corrected Python production reference:

- **BPM agreement 198/200 (99.0%)** — gate ≥95% met; 30-track subset 30/30 window-level.
- **Key agreement 200/200** (Policy A both sides).
- Remaining mismatches (2, both classified): 5622199 108 vs 109
  (Algorithm — 1 BPM rounding boundary, E1 both sides);
  298847 octave arbitration (128 vs 256, neither E1).
- No unexplained sample-count differences (first-segment counts identical;
  full-file counts differ only by preview trimming, same both decoders).

## WP5 — Worker preprocessing integration

Contract v3 (`audio_core_worker.js`): v3 requests carry raw decoded
channels+rate; worker preprocesses in-process (mean downmix + swr-match at
48k, sinc fallback at other rates) before the unchanged analysis;
v1 (pre-decoded segments) and v2 (sinc) still accepted. Lifecycle tests
extended (v2/v3 shapes, bad-request paths); snake_case serialization and
cancellation semantics preserved. Contract documented in
`evaluations/phase19/worker-contract.md` header + code.

## WP6 — Extension preview (gate met)

Smallest safe integration, justified by WP3/WP4 measurements:
popup section "Browser preview" (off by default, persisted flag default
false, controls disabled until opted in), local file pick →
Web Audio decode → Worker v3 (files in `app/extension/audio/`, hardlinked
from the tested `tests/js/` sources) → labelled experimental result,
never written to files/tags. Verified in Chromium on the real popup DOM:
flag gating, upload, run → "120 BPM · key unclear" (HPCP refusal on the
percussive fixture, honestly shown). Rollback = uncheck (controls hide,
no state else persisted beyond the flag). NativeLauncher/Python path
untouched; no silent replacement anywhere. `check_extension.py` clean;
popup tests 33/33.

## WP7 — Performance (like-for-like stages)

Browser bench200 means: fetch 15.4 ms, decode 476.7 ms, preprocess
(sinc run) 249.0 ms / (swrmatch in-worker ~similar order), BPM 43.4 ms,
key 83.1 ms. Python: decode 196.4 ms, BPM 537.1 ms, key 428.5 ms.
Browser decode is slower than ffmpeg decode; JS analysis is faster than
Python pure loops. No optimization was applied on one-off timings;
the sinc kernel-cache fix (per-fractional-phase Kaiser cache, identical
math) cut resampling from seconds to ~36 ms/32 s and was regression-tested.

## Tests

- `test_phase20.py` 4 OK (cap regression + full-stretch delivery,
  benchmark acceptance gates ≥190 BPM/≥195 key, divergence schema).
- JS: preprocess suite 7 (incl. swr-match DC/impulse pins), worker suite 7
  (incl. v2/v3 contract), portable suite 10 (golden incl. extended cases).
- Full Python suite: **565 OK (15 skipped)** (561 + 4). Full JS suite:
  **159/159 pass** (incl. popup tests against the preview wiring).
  One mid-phase full-suite failure (generated kernel file CRLF vs LF-only
  payload gate) was diagnosed, fixed at the generator (`newline='\n'`),
  and re-verified green — recorded here, not hidden.

## Human campaign status (WP9)

Unchanged: briefs/handoff/handbook current, corpus integrity verified,
progress 0/200. Recruitment still requires a human coordinator.

## Remaining risks & Phase 21 recommendation

- Swr-match kernels are measured for 48000→8000 only; other source rates
  fall back to sinc (documented). Browser decode variance across browsers
  (only Chromium measured) and non-MP3 codecs (WAV-covered by golden;
  FLAC/AAC-by-browser unmeasured) remain open.
- The truncation fix changes short-track analysis span (opening 120 s
  windowed vs last 50 s): detector outputs on real files will differ from
  pre-fix tags. This needs a deliberate release note + the human-labelled
  evaluation to confirm no accuracy loss (expected: opening-window
  aggregation is the documented design and strictly more context).
- **Phase 21:** (1) human campaign staffing (unchanged blocker);
  (2) cross-browser decode spot-checks (Firefox/Safari where available);
  (3) with labels: score swr-match browser path vs Python vs humans —
  only then discuss any authority change. Preview stays flag-off default.
