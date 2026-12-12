# BMD Phase 18 Report — Full Pipeline Cross-Runtime Parity & Browser-Native Readiness

*Behavioural parity phase. The JS prototype now implements the complete
production BPM pipeline (slicing → aggregation → E1) and HPCP Policy A key,
verified decision-identical to Python on the 52-case golden set and on all
200 real persistent tracks. Python remains authoritative; no production
policy changed (Policy B/C remain experimental, unpromoted); no commits.
Parity ≠ accuracy: human labels remain 0/200.*

## Initial state

HEAD `9416491`; Stage 6–17 tree intact. Phase 17 artifacts reused
(hpcp-experiment, real-audio-parity). Serena (HTTP MCP) used for symbol
reference analysis (`_score_key` consumers; facade consumer at
`helper.py:729`); Context7/Sentry/GitHub not needed; Playwright not required
(no extension/UI changes — prototype is Node-tested, browser wiring is
proposal-only in WP6).

## WP1 — Parity contract

`evaluations/phase18/parity-contract.md`: BPM steps 1–9 (decode → slicing →
RMS → tempogram → arbitration chain → rivals/confidence → aggregation →
E1 → refusals) and key steps 1–5 (finite filter → HPCP → EDMA gates →
Goertzel fallback → output/Camelot), each tagged [EXACT]/[NUMERIC]/[GAP]/
[UNVALIDATED], with the Phase 14 gaps (aggregation, E1, HPCP) named.

## WP2 — JS BPM pipeline completed

Added to `tests/js/audio_core_portable.js`: window slicing identical to
`_window_readings`, faithful `_cluster_windows`/`_aggregate_windows` port
(valid + rescue paths, candidates, ambiguity labels incl. `swing-related`,
confidence_detail/label, coverage), `_relationship`, and `_apply_e1_swap`
port (prior-ratio ≥1.4, markers preserved). Snake_case detail keys kept for
serialization parity. Phase 14's single-window API (`detectBpm`) unchanged;
`detectBpmFull`/`bpmFromSegments` are the full pipeline.
**Golden: 21/21 vs Python full pipeline; aggregation unit expectation
recorded from Python (120+60 section-disagreement case) matches exactly.**
One port bug was caught in review before testing: Python window readings
carry pre-gate `rival_ratio` distinct from post-gate `alt_ratio` — JS now
mirrors both.

## WP3 — JS HPCP Policy A completed

Hand-written radix-2 FFT (4096), symmetric Hann, peak picking/fractional
pitch voting mirroring `_hpcp_chroma`; EDMA scoring with production gates
via a generalized `scoreKeyDetailed` (refusal reasons: tonic_margin /
mode_margin / min_fit / no_chroma). Policy A semantics preserved: existing
chroma + gate refusal = verdict (no fallback); only missing chroma falls
back. Policies B/C exist as explicit experimental options in
`detectKeySegments(segments, policy)` — never wired to production.
**Golden: 31/31 vs Python production HPCP; Goertzel golden parity (31/31)
intact.** 31/31 Phase 14 BPM and 31/31 Goertzel criteria preserved.

## WP4 — Real-audio benchmark (200 tracks, identical input)

`scripts/phase18_real_parity.py` (production decode + results + f32 exports
with SHA-256) → `scripts/phase18_real_parity.js` (full JS pipeline) →
`evaluations/phase18/real-audio-parity.json`, `mismatch-catalog.json`,
`real-audio-parity.md`.

| Metric | Result |
|---|---|
| Scored / decode failures | 200/200, 0 |
| Input hash mismatches | 0 |
| BPM agreement (production, incl. refusals) | **200/200** |
| Key agreement (Policy A, incl. 57 refusals reproduced) | **200/200** |
| Catalog mismatches (all classes) | **0** |
| Window sections identical | 200/200 |

Classifier vocabulary (input/windowing/numerical/algorithm/arbitration/
confidence/refusal/serialization/unresolved) implemented in the runner;
empty catalog is a measured result, not a skipped check — confidence diffs
max <0.0001 (Python exported at 4 dp) stayed under the 0.02 catalog threshold.

## WP5 — Performance (equivalent inputs, per-stage)

Means per track: decode (Python) 166.3 ms; BPM Python 250.6 ms vs JS 17.8 ms;
key Python 391.6 ms vs JS 52.8 ms. JS excludes decode by design (inputs are
the production-decoded segments) — stated in every table. Single machine/run;
ratios indicative. No optimization was needed or applied (nothing was slow
enough to justify risk); Phase 13 array('f') storage retained on both sides.

## WP6 — Browser-native architecture

`evaluations/phase18/browser-native-architecture.md`: acquisition/decode via
Web Audio → mono 8 kHz segments; Worker-based analysis with transferable
buffers and cooperative cancellation; preview-only UI behind an off-by-default
feature flag; versioned contract (snake_case detail shapes, contractVersion);
capability detection + silent degradation to native-only; rollback = flag off;
promotion criteria requiring human-labelled evaluation on both runtimes.
NativeLauncher/Python path untouched.

## WP7 — Regression

- `test_phase18.py` 3 OK (benchmark artifact schema/counts, catalog
  vocabulary, docs presence). JS portable suite now 10 tests (full-pipeline
  golden, HPCP golden, Python-recorded aggregation case, policy separation).
- Synthetic audit unchanged (detectors untouched; Phase 17 audit identity).
- Full Python suite: **557 OK (15 skipped)** (554 + 3). Full JS suite:
  **145/145 pass** (141 + 4 new portable tests).

## Production behaviour changes

**None.** Detector policies A/B/C: A replicated, B/C experimental-only.
Thresholds, E1, EDMA gates, refusals: unchanged. `helper.py` facade wiring
is Phase 14's, retained.

## Remaining limitations & Phase 19 recommendation

- Parity proven on synthetic golden + this corpus's decoded segments;
  browser-side decoding (codec/resample differences) is unexercised — the
  next parity risk lives there, not in the detectors.
- Multi-segment JS timings on very long tracks and worker integration are
  proposal-stage only.
- **Phase 19:** staff the human campaign (unchanged blocker). After labels:
  re-run this benchmark's Python-vs-JS comparison *and* human accuracy on
  both runtimes; only then discuss browser authority. Grow golden hard cases
  (tempo change/drift/modal) via the generator to hunt residual divergences.
