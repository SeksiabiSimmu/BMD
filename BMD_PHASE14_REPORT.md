# BMD Phase 14 Report — Shared Audio Core & Cross-Runtime Architecture

*Foundation phase, not a detector rewrite. Golden fixtures + typed Python
facade + isolated JS prototype, parity measured. Native host remains
authoritative; no runtime switching; no detector behaviour changed
(synthetic audit must be re-verified — see Tests). No commits.*

## Architecture before → after

Before: `helper.py` called `bpm_from_segments` + `detect_key_segments`
separately; contracts were implicit dicts; no cross-runtime fixtures existed.

After:
- **Typed facade** (`audio_core.analyse_segments`): one call returning
  `AnalysisResult{tempo: TempoDetail, key, camelot}` with documented
  ownership (caller owns buffers; detectors never mutate/retain), error
  contract (refuse-by-`None`, caller errors propagate), and `Segment` alias.
  `helper.py` now consumes only the facade (same order, same rescued/contested
  handling). Detectors themselves untouched.
- **Golden fixtures** (`tests/fixtures/golden/`, 52 cases, ~14 MB): synthetic
  signals from the established audit generators exported as 16-bit WAVs;
  Python outputs recorded on the exact decoded bytes. Regeneration is
  explicit (`scripts/make_phase14_golden.py`), reviewable, and pinned
  byte-for-byte by `test_phase14.py` — drift fails loudly.
- **JS prototype** (`tests/js/audio_core_portable.js`, isolated, zero deps):
  faithful ports of RMS envelope, Goertzel tempogram with the full
  arbitration chain (swing → double-time → subdivision guard → octave
  preference → parabolic peak → alt rival), and Goertzel/KK chroma key with
  production gates, incl. Python banker's rounding where the original rounds.
  Deliberately subset: single-window (no aggregation/E1), Goertzel key path
  (no HPCP/FFT). Not wired into the extension; production unchanged.

## Interfaces and contracts (WP2/WP3)

Pipeline responsibilities are now named in code: ingestion (`decode_*`) →
analysis (`analyse_segments`: feature extraction, BPM, key, confidence) →
metadata (`_metadata_args`/`wav_id3_tag`, unchanged formats). `Segment =
tuple[float, Sequence[float]]`; samples may be list/tuple/`array('f')`/
ndarray; non-finite stretches refuse per-window (BPM) or are dropped (key).
Results are plain dicts (TypedDict-documented) — JSON-serializable shapes
suited to a future JS twin. Existing public APIs (`detect_bpm`,
`bpm_from_segments`, `detect_key_segments`, …) are unchanged.

## Golden coverage (WP1)

21 BPM cases (four-floor spread 60–240, EDM/rock/hip-hop/swing/syncopated/
DnB/sparse-half patterns, pad-only, silence/DC/white-noise, 1 s short) and
31 key cases (all 12 major + 12 minor progressions, bass-heavy, percussive,
harmonic minor, single triad, silence, white noise). Difficult/ambiguous
cases are included as recorded behaviour (e.g. sparse-half), not scored truth.

## Python vs JavaScript results (WP5, measured)

Runner: `node scripts/audio_core_parity.js` → `evaluations/audio-core-parity-report.json`.

| Metric | Result |
|---|---|
| BPM JS vs full Python pipeline | **21/21 exact** (rounded int) |
| BPM JS vs generation truth | 19/21 (the 2 misses are Python's own deviations — JS reproduces Python, incl. `sparse_half-140` and `short-1s`) |
| Key JS vs Python Goertzel fallback | **31/31 exact** |
| Key JS vs Python production (HPCP) | 31/31 exact (on this synthetic tonal set) |
| Key JS vs generation truth | 31/31 |
| Confidence, mean abs diff (JS window vs Python aggregate) | 0.0975 — expected: different estimators (single-window vs aggregated), reported not hidden |
| JS latency | BPM mean 5.5 ms/case (15 s audio); key mean 22.3 ms/case (20 s) |
| Disagreements JS-vs-Python | **none** on the golden set |

Honesty bounds: golden signals are clean synthetic loops; parity here proves
the ports are faithful, **not** real-world accuracy. Half/double handling in
JS matches Python because the arbitration chain was ported whole; the
Python-only pieces (multi-window aggregation, E1 swap, HPCP) are documented
divergence risks on harder material and are exactly what new fixtures must
probe before any browser authority is considered.

## Tests

- `test_phase14.py` (5): facade == direct detectors, empty/corrupt refusal,
  no input mutation, golden regeneration byte-identical, coverage shape.
- `tests/js/audio_core_portable.test.js` (6): banker's rounding, Camelot
  spot checks, WAV rejection, non-finite refusal, golden parity pins
  (exact-count assertions — regressions fail loudly, tolerances never widened).
- Existing pipeline tests updated to the facade seam (`analyse_segments`
  mocks in `test_app.py`, same downstream assertions) — required by the
  intentional WP2 wiring; 4 tests initially errored on the removed names and
  pass again against the new seam.
- Full Python suite: **539 OK (15 skipped)** (534 + 5; runtime grew — the
  golden-regeneration pin re-runs generation + detection on all 52 cases).
  Full JS suite incl. the new file: **141/141 pass** (135 + 6).
- Synthetic audit re-run after all changes: **48/52 BPM + 36/36 key,
  identical case-for-case to Phase 13** (excluding `secs` timing).
  CI (`ci.yml`) and `DEVELOPMENT.md` test commands now include the new JS test.

## Files created/modified

Created: `scripts/make_phase14_golden.py`, `scripts/audio_core_parity.js`,
`tests/fixtures/golden/` (52 WAVs + golden.json + README),
`tests/js/audio_core_portable.js`, `tests/js/audio_core_portable.test.js`,
`tests/test_phase14.py`, `evaluations/audio-core-parity-report.json`.
Modified: `app/helper/audio_core.py` (facade + TypedDicts only),
`app/helper/helper.py` (facade wiring + import swap),
`tests/test_app.py` (4 mock seams), `.github/workflows/ci.yml`,
`DEVELOPMENT.md`, `ARCHITECTURE.md` (proposal → implemented status).
Untouched: all detector algorithms/thresholds, E1, EDMA, aggregation,
extension runtime code, installer, packaging, partitions/manifests.

## Remaining limitations & Phase 15 recommendation

- JS prototype is single-window/single-stretch: multi-window tracks,
  tempo changes, and E1-affected readings will diverge from Python by design
  until those stages are ported — do not enable runtime switching on this basis.
- Parity is proven only on synthetic golden material (0 human labels).
  Real-audio parity needs the Stage 11 human dataset first.
- Golden set growth is the lever: add hard/ambiguous synthetic cases
  (tempo changes, drift, swing extremes, modal material) via the generator,
  never by editing expected outputs.
- **Phase 15 recommendation:** documentation/tooling consolidation can now
  proceed on a stable core contract; but the sequenced priority remains the
  human annotation campaign, after which JS/Python parity should be re-measured
  on real audio before any browser-native authority is considered.
