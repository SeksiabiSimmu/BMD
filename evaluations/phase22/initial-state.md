# Phase 22 Initial State (verified 2026-12-12)

- Repo: `C:\Users\Simon\Documents\Antigravity\BMD-main-final`, HEAD `9416491`,
  branch `main`, full Stage 6–21 uncommitted tree preserved.
- Phase 21 artifacts present: cross-browser matrix/report, decode-span
  migration json/report, human-campaign readiness pack, coordinator
  checklist, recruitment-status template.
- Corpus: 200 MP3s in persistent sibling dir + 12 calibration WAVs in
  `evaluations/annotation_campaign/calibration/` (hash-verified Phase 21).
- Annotation progress: **0/200** (no inbox directory exists; no exports).
  Calibration 0, pilot 0/10, adjudications 0.
- Binary-cap fix present (`_BINARY_TAIL_BYTES` derived from decode
  constants) with regression tests (`test_phase20.py`).
- Extension preview: ships **disabled** (checkbox unchecked, controls
  hidden, run disabled — pinned by `test_phase21.py`), labelled experimental.
- Worker contracts: v1 (pre-decoded segments), v2 (sinc preprocessing),
  v3 (swr-matched preprocessing) all accepted; others → typed
  `version_mismatch` error.
- Golden fixtures: 64 cases (52 byte-identical through Phase 19 expansion).
- Extension drift: `app/extension/audio/*.js` byte-identical to tested
  `tests/js/` sources (hardlinked; drift test active).
- Test baselines entering Phase 22: Python 569 OK (15 skipped), JS 159/159.
- Tooling this phase: Serena (HTTP MCP), Context7 (Phase 19/20 web-audio docs
  carried; re-query only if new API questions arise), Playwright (Chromium +
  installed Firefox/WebKit builds). No external messaging tool used or claimed.
