# BMD 3.0 — Prompt 7 Implementation Report: Advanced Audio Intelligence

Architecture/decisions: `BMD_3_AUDIO_INTELLIGENCE_ARCHITECTURE.md`. Benchmark evidence: `evaluations/audio-intelligence/BENCHMARK.md` (+ `.json`).

## Delivered

- **`intelligence.py` service** (`bmd-intelligence-1`): BS.1770 loudness + true peak (existing measurement), streaming clipping/dynamic-range, silencedetect parsing, Goertzel band spectral features (centroid/rolloff/HF/bands), chroma-sequence fingerprint + alignment similarity, factual quality indicators (no subjective composite score; bitrate reported as measurement-only). Sections degrade independently with recorded errors; audio files are never modified.
- **Preserved detectors:** `audio_core` BPM/key untouched (verified by unchanged golden/detection suites in the regression run); deep analysis reuses `decode_segments`+`analyse_segments` and mirrors fields under the same rescued/refused rules.
- **Persistence (schema v3):** `analysis_reports` versioned history + mirrored `tracks` columns; `(algo_version, size, mtime)` cache — unchanged files are analysed once. Migration is additive with verified backup (`.pre-3.0-v2.bak`).
- **Host/UI:** `intelligence.analyse` (mutating, threaded, 140 s SW budget) + `intelligence.report`; acoustic-match groups in library duplicates (≥0.95, report-only); dashboard intelligence panel + Run deep analysis in track detail.
- **Benchmark harness:** seeded synthetic corpus v1 (CC0 generated), `scripts/benchmark_intelligence.py` → `evaluations/audio-intelligence/`. Measured (fallback key path — no local NumPy): BPM 6/7 exact + 1 half; key 1/6 exact (documented fallback/synthetic limitation, production HPCP figures unchanged); clipping/spectral-ordering/fingerprint-identical-vs-transposed all correct; median case 0.53 s, ≈8.7 MB peak.

## Tests & review

- New `tests/test_intelligence.py` (8, CI fast tier): pure DSP (clipping classes, silence parse, spectral ordering, fingerprint identical/transposed), patched-seam integration (persist+mirror+cache-once+force, outside-path rejection, host contracts), acoustic duplicate grouping/exclusion.
- Regressions: Python `test_app + test_library_v2 + test_protocol_v2 + test_media_v2 + test_intelligence + test_quality_gates` = **220 OK**; JS full suite **196/196** (incl. dashboard intelligence panel test); Ruff/cycles/ext/doc-links clean.
- Independent code-reviewer agent pass (verdict: changes requested, 2 critical / 10 warnings) — **all addressed before this report**:
  C1 synthetic job-id dead path → intelligence-local `_run_capture`/`_run_loudnorm` seams + real-ffmpeg integration test (CI standard);
  C2 fingerprint 1-block 1.0 → minimum-overlap (≥4 blocks and ≥half the shorter sequence) + energy-bucket agreement;
  W1 trailing-silence arithmetic → EOF-anchored definition + clamped pairing; W2 rc checks + zero-sample section errors (no fabricated 'none');
  W3 native-channel clipping decode (no mono downmix) with method labelled; W4 error reports never cached + stale mirrors cleared;
  W5 fingerprint limits documented, energy used, bucketing widened, misleading docstring corrected;
  W6 idempotency singleflight + per-track analysis lock; W7 SW analyse budget 600 s aligned with bounded internal passes;
  W8 early-stop decode kills promptly instead of stalling 10 s; W9 mirror whitelist + column-list insert + existence check + report pruning + rowid tiebreak;
  W10 malformed fingerprints degrade per-track. Plus S1–S4 (a:0 probe, spectral window labelling, search-row fingerprint stripping, conditional benchmark footer/tracemalloc scoping).

## Residuals

- Real-ffmpeg section paths (loudnorm/silencedetect/native decode) are seam-tested here and exercised for real only where ffmpeg exists (dev machine has none; CI standard lane + benchmark script cover them with the pinned ffmpeg).
- Key accuracy on human-labelled data remains the open evidence gap (0 labels; annotation campaign exists). Spectral features are band approximations capped by the 22.05 kHz analysis rate, labelled as such in every report/UI string.
- Fingerprint is chroma-sequence v1 — deliberately conservative; a Chromaprint-class algorithm remains a future, separately-benchmarked decision.
