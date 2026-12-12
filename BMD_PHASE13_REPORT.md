# BMD Phase 13 Report — Codebase Optimization & Architectural Cleanup

*Incremental, evidence-measured cleanup. Two optimizations implemented
(compact decode storage; faster finite scan), one dead import removed,
Phase 14 proposal written. No behaviour change: synthetic audit is
case-for-case identical before/after. No commits (standing safeguard;
tree carries uncommitted Stage 6–12 work).*

## Architecture before → after

Boundaries are unchanged (and were verified sound via Serena references +
`ARCHITECTURE.md`): extension → NativeLauncher → `native_host.py` →
`helper.py` (orchestration) → `audio_core.py` (decode/analyse/tags) →
ffmpeg encode. Phase 12's detectors, E1, EDMA gates, and frozen experiments
are preserved byte-for-byte in behaviour.

What changed is representation and hygiene inside `audio_core`:
- Decoded samples are now compact float32 `array('f')` instead of tuples of
  Python floats (~8× less memory; values bit-identical — both are the
  float32 decode widened to double on access).
- The Phase 12 finite-scan uses `all(map(math.isfinite, ...))` (C-loop map)
  instead of a per-element generator expression (~3.6× faster scan).
- Dead `decode_mono` import removed from `helper.py` (zero references
  anywhere; the documented re-export is only for `SUPPORTED_FORMATS`).

## Audit findings (investigated, deliberately not changed)

- **No dead production code found.** Every candidate checked by reference
  count + Serena (`detect_key`, `decode_window`, `_goertzel_mag`,
  `_correlate`, `_chroma`, `_octave_powers`, …) has live consumers in
  production, research modules, tests, or the audit harness.
  `ARCHITECTURE.md` documents `detect_key` as public API — kept.
- **`_strip_url_queries` duplication (helper × installer_core): deliberate.**
  The two ship in separately payloaded components/processes; a shared module
  would couple installer and app payloads. Both copies are pinned identical
  by `test_agreement_pins.py`. Accepted, documented debt — revisit only if
  the payload layout changes (Phase 14 territory).
- **EDMA profiles duplicated (audio_core × key_experiment): deliberate.**
  Research copy is payload-excluded (`RESEARCH_ONLY` in `build_release.py`);
  production must not import research code. Equality is test-pinned.
- **Version/config duplication** (`VERSION` in 8 files, format tables):
  enforced consistent by `build_release.py:check_versions` by design for
  the multi-language payload. Single-sourced where it matters
  (`FORMATS`, `BPM_RANGE`, `DECODE_RATE` live once in `audio_core`).
- **No circular dependencies found**: audio_core ← helper ← native_host is
  a clean DAG; research modules import audio_core, never vice versa.
- **Type hints**: public detector APIs remain untyped (historical style);
  Phase 12's new functions are typed by contract in docstrings and pinned by
  tests. Bulk annotation was judged churn without behaviour benefit;
  incremental typing on touched functions only (none needed new signatures).
- **Lint**: `ruff.toml` exists in the tree but ruff is not installed in this
  environment and no network installs were attempted — lint not run,
  recorded honestly. Recommendation: add ruff to the pinned dev tooling.

## Performance measurements (synthetic, 60 s @ 8 kHz mono unless noted)

| Item | Before | After |
|---|---|---|
| Finite scan (per 60 s) | 24–29 ms (genexpr) | **6.6–7.1 ms** (`map`) |
| Decode storage, 30 s | tuple: 1.92 MB pointers + ~5.8 MB float objects | `array('f')`: **0.96 MB** (~8× less) |
| Array conversion cost | — | 5.7 ms / 30 s (vs seconds of ffmpeg decode) |
| BPM detect (60 s) | 0.27–0.33 s | unchanged within noise |
| Key detect (60 s) | 0.23–0.38 s | unchanged within noise |
| Detector results on array vs tuple | — | identical (BPM 231/BPM 231, key equal) |

Profile (cProfile, for hotspot ID): HPCP chroma and Goertzel fallback dominate
detector time; both are algorithm work, not overhead to strip without accuracy
evidence. The Phase 12 finite guard was the largest *overhead* line under the
profiler, hence the `map` optimization; unprofiled end-to-end timings confirm
no regression and ~17–22 ms saved per 60 s track across BPM+key scans.

## Tests

- New `tests/test_phase13.py`: 6 OK (compact decode returns from
  `decode_mono`/`decode_window`/`decode_segments`, honest memory assertion,
  array↔tuple detector equivalence, finite-scan semantics).
- Targeted regressions: `test_phase12` 13 OK, `test_bpm_e1_candidate` 35 OK,
  `test_app` 106 OK (decode-segments + metadata paths).
- Synthetic audit re-run: **48/52 BPM + 36/36 key, identical case-for-case**
  to Phase 12 (excluding `secs` timing fields).
- Full Python suite: **534 OK (15 skipped)** (528 + 6). JS: **135/135 pass**.
- Playwright: not needed (no extension/UI changes this phase); prior passes stand.

## Files modified

- `app/helper/audio_core.py` — `array('f')` decode returns in
  `decode_mono`/`decode_window` (+docstrings), array-safe `len()` guards in
  `decode_segments` (2 sites the array representation would otherwise break),
  `map`-based `_all_finite`.
- `app/helper/helper.py` — removed dead `decode_mono` import (1 line).
- `tests/test_phase13.py` (new), `ARCHITECTURE.md` (Phase 14 proposal section),
  `BMD_PHASE13_REPORT.md` (new), `BPM_KEY_AUDIT.md` (addendum).
- Untouched: detector algorithms/thresholds, E1, EDMA, `_aggregate_windows`,
  research modules, extension, installer, packaging.

## Remaining technical debt (prioritized)

1. **Payload-coupled duplication** (URL scrubber ×2): accepted while payload
   layout stands; revisit with Phase 14 packaging.
2. **Untyped public APIs** across audio_core/helper: add types incrementally
   when touching signatures; do not bulk-churn.
3. **No linter in the pinned toolchain**: add ruff (offline-pinned) to CI/dev
   setup; `ruff.toml` already exists untracked.
4. **Decode conversion transient**: `array('f', unpack(...))` briefly holds
   both forms; a `frombytes` fast path (native-order guarded) could halve
   transient memory — measured unnecessary (5.7 ms), noted for completeness.
5. **Research modules in-tree** (`beat_tracker`, `timbre`, experiments):
   correctly payload-excluded and kept as evidence; do not delete without
   an archival decision.

## Phase 14 recommendations (proposal in ARCHITECTURE.md)

Freeze golden fixtures from the synthetic audit first; facade the existing
decode→analyse→tag flow behind typed interfaces (no behaviour change);
prototype the portable stdlib subset (tempogram + Goertzel chroma) in JS
against the same fixtures to measure parity/latency before committing to a
browser core; keep the native host authoritative for final tags. Full
proposal: `ARCHITECTURE.md` → "Phase 14 proposal — shared Audio Core".
