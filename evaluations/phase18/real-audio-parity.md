# Real-Audio Parity Benchmark — 200 tracks (Phase 18 WP4/WP5)

*Implementation parity only. Matching Python output is NOT evidence of
correctness against human perception (0 human labels exist).*

## Method

- Corpus: the persistent 200-track selection (hash-verified, unaltered).
- Python side (`scripts/phase18_real_parity.py`): production decode
  (ffmpeg via `helper.command`), production `bpm_from_segments` +
  `detect_key_segments` with refusal attribution; exports every decoded
  segment as float32le + offsets to `%TEMP%/bmd-phase18-parity/`.
- JS side (`scripts/phase18_real_parity.js`): portable full pipeline
  (window slicing → aggregation → E1; HPCP+EDMA Policy A) on byte-identical
  segments (SHA-256 verified per track: 0 input mismatches).
- Reproduce: run both scripts in order; outputs land in this directory.

## Results

| Metric | Result |
|---|---|
| Tracks decoded/scored (both runtimes) | 200/200 (0 failures) |
| Input hash mismatches | 0 |
| BPM exact agreement (ints, incl. refusals) | **200/200** |
| Key exact agreement (incl. refusals) | **200/200** |
| Mismatch catalog entries | **0** (no class: input/windowing/numerical/algorithm/arbitration/confidence/refusal/serialization) |
| Confidence diff (JS vs Python, same bpm) | mean 0.0000, max <0.0001 (Python exported at 4 dp) |
| Window sections identical | 200/200 tracks |

Production key refusals reproduced identically by JS: 57/200 tracks refuse
under Policy A in both runtimes.

## Performance (means per track, this machine)

| Stage | Python | JS prototype |
|---|---|---|
| Decode (ffmpeg, production path) | 166.3 ms | — (inputs pre-decoded; excluded by design) |
| BPM analysis | 250.6 ms | 17.8 ms |
| Key analysis | 391.6 ms | 52.8 ms |

JS timings exclude decoding; Python decode is listed separately so the
comparison is like-for-like per stage. One machine, one run — treat ratios
(~14× BPM, ~7× key) as indicative, not guarantees.

## Interpretation

The portable JS now reproduces the complete Python production pipeline —
multi-window aggregation, E1 arbitration, HPCP+EDMA Policy A refusals —
decision-for-decision on 200 real tracks plus the 52-case synthetic golden
set. Remaining known divergences are outside this benchmark's inputs:
browser MP3 decode (not exercised; parity inputs are ffmpeg-decoded PCM),
multi-segment long-track timing paths beyond the exported segments, and any
material unlike this corpus. Accuracy vs human perception remains
unvalidated (0/200 labels) — see `../../docs/history/DEVELOPMENT-HISTORY.md` for the campaign.
