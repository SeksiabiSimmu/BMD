# BMD Phase 12 Report — Detection Accuracy Optimization & Production Integration

*Evidence-first optimization pass. Two small production improvements were
implemented and regression-proven; every threshold-tuning idea was
investigated and either rejected on evidence or deferred for lack of human
labels (still 0/200). No commits were made (see "Git status" — the tree
carries uncommitted Stage 6–11 work, and the standing safeguard is no
commit without explicit authorization; proposed commit split below).*

## Baseline (before any change)

Produced first, then compared after: synthetic audit
(`tests/audit_bpm_key.py`, deterministic generator parameters as truth):
**BPM 48/52 (half=1, double=3, missed=0, wrong=0), KEY 36/36**.
E1 recompute on frozen confirmation artifact: 129→153, 24/0, CI [15,33].
Serena architecture audit: symbols/references for `detect_bpm_detailed`,
`_apply_e1_swap`, `detect_key_segments` (consumer `helper.py:732`),
`bpm_from_segments` (consumer `helper.py:727`).

## Changes implemented (production: `app/helper/audio_core.py` only)

### 1. Non-finite audio robustness (bug fix, probe-evidenced)
Probe findings (synthetic, production-shaped tuple input):
- One `Inf` sample crashed BPM with `ZeroDivisionError` in
  `_aggregate_windows` (cluster weight 0) — in production the helper's
  blanket `except` would silently drop *both* tempo and key tags.
- `detect_bpm_detailed` crashed on NumPy-array input (`if not samples`
  truth-value ambiguity) — latent API fragility; key path already tolerated arrays.
- Key fallback scored overflowed/NaN blocks into arbitrary keys instead of refusing.

Fixes (all refusal-preserving, `_aggregate_windows` internals untouched):
- `_all_finite()` helper; `_detect_window` returns `None` for non-finite
  windows (other windows still count — same semantics as silence).
- `detect_key_segments` drops non-finite segments; none left → `None`.
- Array-safe `len(...)` guards in `_window_readings`, `detect_bpm_detailed`,
  `_hpcp_chroma` (identical behaviour for list/tuple production inputs).

After: Inf/NaN/huge inputs refuse cleanly (`bpm: None`, key `None` or scored
from the finite segments only). Pinned by `tests/test_phase12.py` (7 tests).

### 2. Camelot wheel metadata (additive feature, standard mapping)
No Camelot conversion existed anywhere in the codebase. Added
`camelot_key()` (detector key string → wheel code `1A`–`12B`) with the
canonical public wheel tables, emitted as an **additional** `camelot`
metadata field alongside the unchanged `TKEY`/`INITIALKEY` values — in both
the ffmpeg path (`_metadata_args`) and the WAV ID3 path (`TXXX` mirror).
Existing tag formats/values are byte-identical; strict parsing (only the
two shapes detectors emit, else `None`). Pinned by 6 tests covering all
24 codes, relative-pair numbering, invalid inputs, and both metadata paths.

## Algorithms investigated and rejected/deferred (with reasons)

- **WP1 BPM threshold/genre tuning — rejected.** All real-audio partitions
  (dev/validation/confirmation store BPM, GiantSteps) are spent; human
  labels are 0/200. Any threshold/E1-style change now would be tuning on
  exhausted data or on the synthetic generator. Known residual risks stand

  as documented: genuine ≥~182 BPM primaries in the `half-time` bucket can
  be swapped upward; synthetic audit's 1 half + 3 double errors are
  generator-convention cases, not fitted evidence.
- **Confidence recalibration (WP1/WP2) — rejected.** The audit harness
  doesn't emit confidences per case and 52 synthetic cases + 0 human labels
  cannot calibrate a production confidence honestly. Detector confidences
  are reported (clean-case BPM ≈0.94); recalibration waits for human data.
- **WP2 key pooling / first-stretch hearing — not revisited.** Multi-stretch
  pooling was rejected on confirmation evidence (Stage 8/9); reintroducing
  it needs new evidence this phase cannot legitimately produce. HPCP
  first-60 s limitation and EDMA gates unchanged.
- **WP3 joint BPM+key fusion — rejected for now.** The synthetic audit's
  BPM and key case sets are disjoint (fusion not even computable there),
  and the only joined real rows (confirmation-241) are a spent partition —
  fitting fusion weights on them would be exactly the forbidden tuning.
  No complementary-evidence claim is made.

## Before/after benchmarks

| Benchmark | Before | After | Verdict |
|---|---|---|---|
| Synthetic audit BPM | 48/52 (half 1, double 3) | 48/52 (half 1, double 3) | identical case-for-case* |
| Synthetic audit key | 36/36 | 36/36 | identical case-for-case* |
| E1 confirmation recompute | 129→153, 24/0, [15,33] | identical | unchanged |
| Inf-sample BPM | `ZeroDivisionError` | refusal (`bpm: None`) | **fixed** |
| Array-input BPM | `ValueError` | correct result | **fixed** |
| Camelot metadata | absent | `camelot=8A` etc. additive | **added** |
| Perf, 60 s @8 kHz mono | BPM 0.284 s / key 0.232 s | BPM 0.270 s / key 0.249 s | unchanged (noise) |

\* Audit JSONs compared field-by-field excluding per-case `secs` timing: identical.

## Tests

New `tests/test_phase12.py`: 13 OK. Targeted: `test_bpm_e1_candidate` 35 OK,
`test_app` 106 OK (metadata change regression-checked), stage8/9/10/11 suites
unchanged. Full Python suite: **528 OK (15 skipped)** (515 + 13).
JS suite: **135/135 pass**. Extension UI untouched (no changes needed;
metadata is additive argv fields).

## Performance / compatibility

- Guard cost: one `math.isfinite` scan per window/segment — measured within
  noise at decode rate (above). No new dependencies; stdlib-only path preserved
  (NumPy remains lazy/optional for HPCP).
- Determinism: detectors remain pure functions; no RNG introduced.
- Backward compatibility: `TBPM`/`bpm`, `TKEY`/`INITIALKEY`/`key` formats and
  values unchanged; `camelot` is an extra field older readers ignore.
  Failure handling strictly improves (refuse corrupt windows instead of
  crashing/arbitrary keys).

## Files modified

- `app/helper/audio_core.py` — `_all_finite`, guards in `_detect_window` /
  `_window_readings` / `detect_bpm_detailed` / `_hpcp_chroma` /
  `detect_key_segments`; `camelot_key()` + `_CAMELOT_*` tables;
  `camelot` emission in `_metadata_args` and `wav_id3_tag`.
- `tests/test_phase12.py` (new, 13 tests).
- `BMD_PHASE12_REPORT.md` (new), `BPM_KEY_AUDIT.md` (Phase 12 addendum).
- Untouched: `_aggregate_windows`, `_apply_e1_swap`, E1 threshold, EDMA
  profiles/gates, `bpm_experiment.py`, all partitions/manifests.

## Git status / proposed commits (not executed)

No commit was made: the tree contains uncommitted Stage 6–11 work and the
long-standing safeguard requires explicit authorization. Suggested split
when authorized: (1) `feat(audio): refuse non-finite windows/segments in
BPM and key detection` (`audio_core.py` hunks + `test_phase12.py` robustness
class), (2) `feat(metadata): add additive Camelot wheel field` (remaining
`audio_core.py` hunks + Camelot tests), (3) docs. Note (1)/(2) share one
working-tree file with the uncommitted Stage 8 E1 diff — commit author
should stage by hunk or take the file whole with a combined message.

## Remaining limitations

Human ground truth still 0/200 — every accuracy claim above is synthetic or
historical-store-BPM, labelled as such. Key: first-stretch HPCP hearing,
major/minor-only output space, ~25% refusals on confirmation-era evidence.
BPM: E1 fast-primary swap risk; perceived-tempo effect unproven.
Camelot: ffmpeg/WAV paths covered; ID3-only readers see it as `TXXX`.

## Recommended Phase 13

Staff the human campaign (calibration → pilot → 200-track annotation per
Stage 11 plan). Phase 12's deferred items (confidence calibration, fusion,
key hearing) become legitimate experiments only against those adjudicated
labels, evaluated on data never used for fitting. Codebase cleanup/
modularization (old Stage 13 roadmap item) should follow, not precede,
that evidence.
