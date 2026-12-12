# Cross-Browser Report (Phase 21 WP1)

*Machine-readable: `cross-browser-matrix.json` + `browser-mismatch-catalog.json`.
Harness: Phase 19 `decode-harness.html` (30 tracks) driven by Playwright
(`scripts/phase21_crossbrowser.py` analysis). This measures browser decode
through the *OfflineAudioContext render* path (Phase 19 harness), not the
Phase 20 swr-matched preprocessing — kept separate on purpose.*

## Environment matrix

| Engine | Version | Status |
|---|---|---|
| Chromium (Playwright build) | 159.0.8154.6 (chrome-1255 binary) | ✅ 30/30 decoded |
| Firefox | 162.0 | ✅ 30/30 decoded |
| WebKit (Playwright WebKit 27.2) | — | ❌ unavailable: no `OfflineAudioContext` in this build (probe-verified); **not** a Safari result |
| Safari (actual) | — | not tested (no Safari available) |

## Results (30 tracks)

| Metric | Chromium | Firefox |
|---|---|---|
| Decode success | 30/30 | 30/30 |
| Decoded format | 48000 Hz, 2ch, 120 s | 48000 Hz, 2ch, 120 s |
| Downstream window-BPM agreement vs Python (ffmpeg decode) | 24/30 | **28/30** |
| Mean decode time | ~305 ms/track (Phase 19 run) | measured per-row in matrix |
| Phase 19/20 reference | Offline render = 24/30 ✓ reproduced | — |

Firefox's decode+render chain lands closer to ffmpeg's decisions than
Chromium's on this subset (28 vs 24 of 30). Both differ from Python at PCM
level (downmix gain/content + resampler response); neither matches
ffmpeg byte-for-byte. WebKit blocked at API availability, not decode quality.

## Separation of metrics

- **Input/decode parity:** counts/durations identical across engines and
  ffmpeg (120 s previews); RMS levels differ by downmix convention
  (Phase 20 Exp A/B: decoder innocent, downmix gain differs).
- **Preprocessing parity:** the deterministic candidate (mean+sinc/swr-match)
  is engine-independent JS — identical by construction given identical
  decoded channels; measured through-decoder agreement is Phase 20's
  198/200 (Chromium decode) and is *not* re-claimed for Firefox here
  (harness path was Offline render, per Phase 19 design).
- **Decision parity:** Chromium 24/30, Firefox 28/30 (window BPM vs Python
  on ffmpeg decode). Key decisions were not in this harness's scope
  (decode+window BPM only) — key cross-browser parity remains measured only
  via identical-PCM (Phase 18, Chromium JS engine) and is otherwise open.

## Reproduction elsewhere

Install Playwright Firefox/WebKit (`npx playwright install firefox webkit`),
serve the workspace root, open `evaluations/phase19/decode-harness.html`,
read `window.__decodeResults`. Safari requires a macOS Safari host — not
attempted here and not claimed.
