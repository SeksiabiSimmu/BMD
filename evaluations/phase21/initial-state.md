# Phase 21 Initial State (verified 2026-12-12)

## Repository

- Path: `C:\Users\Simon\Documents\Antigravity\BMD-main-final`
- HEAD: `9416491 feat(key): integrate HPCP+EDMA key detection with KK fallback`
  (unchanged through Stages 6–20; all work uncommitted in the working tree)
- Branch: `main`; working tree carries the full Stage 6–20 uncommitted delta.
  Nothing reset, cleaned, or committed this phase.

## Current verified status

- **Tests (Phase 20 close):** Python 565 OK (15 skipped); JS 159/159.
- **Annotation progress:** 0/200 tracks, 0 calibration, 0 adjudications
  (re-read from `stage9-annotation-progress.json`; no inbox directory exists;
  no exports found in repo/Downloads/%TEMP% beyond old synthetic fixtures).
- **Binary-cap fix present:** `helper.py` derives
  `_BINARY_TAIL_BYTES = DECODE_SECONDS*DECODE_RATE*4` (= 3,840,000) and
  `command()` tails to it; regression tests in `tests/test_phase20.py`.
- **Extension preview default:** OFF — `popup.html` checkbox ships unchecked,
  controls hidden, run button disabled until opt-in; verified in Chromium
  (Phase 20) and by popup unit tests.
- **Worker contracts:** v1 pre-decoded segments (legacy, accepted),
  v2 sinc preprocessing (accepted), v3 swr-matched preprocessing (current
  default, `CONTRACT_VERSION = 3`); version mismatch is a typed error.
- **Golden fixtures:** 64 cases (52 Phase 14 + 12 Phase 19 extended);
  previous 52 byte-identical after expansion (diff-verified).
- **Persistent audio:** 200 MP3s (120 s previews) + 12 calibration WAVs,
  SHA-256 verified (`integrity-report.json`, 212/212).
- **Phase 20 parity:** identical-PCM 200/200 BPM+key; through-decoder
  swr-match 198/200 BPM + 200/200 key. Human accuracy: still unvalidated.

## Tooling available this session

- Serena over HTTP MCP (symbol/reference queries used; server healthy, not restarted).
- Context7 (MDN Web Audio/Worker; FFmpeg swresample documentation consulted in Phase 20).
- Playwright MCP (Chromium) + locally installed Playwright Firefox/WebKit builds.
- No Sentry/GitHub investigation needed; no access claimed where unused.
