# BMD Phase 19 Report — Browser Audio Ingestion, Worker Integration & Extended Validation

*First real browser execution path built and measured. Headline: the Worker
pipeline works end-to-end in Chromium, but **browser decoding is not
decision-equivalent to ffmpeg decoding** (downstream window-BPM agreement
11/30 on identical files) — so browser analysis stays preview-only behind
an off-by-default flag. Python remains authoritative; no production policy
changed; no commits. Human labels still 0/200.*

## Initial state

HEAD `9416491`; Stage 6–18 tree intact. Phase 18 artifacts reused (golden
fixtures, parity reports, persistent corpus). Serena (HTTP MCP: decode/
facade symbol references) and Context7 (MDN Web Audio + Worker docs) used;
Sentry/GitHub not applicable; Playwright used for real Chromium runs below.

## WP1 — Browser decoding parity (measured)

Harness: `evaluations/phase19/decode-harness.html` (Playwright/Chromium,
served locally; corpus never leaves the machine) +
`scripts/phase19_browser_decode.py` (Python reference) +
`scripts/phase19_decode_analysis.py` → `evaluations/phase19/decode-parity.json`/` .md`.

- 30/30 tracks decode (48 kHz context, stereo) and render mono 8000 Hz;
  mean decode 305 ms, render 10.6 ms per track.
- First-segment sample counts identical (400 000; corpus MP3s are 120 s
  previews — corpus `duration_s` is full-track metadata, both decoders see
  the same file). PCM bytes never match; every track classified
  **Channel/downmix differences** (RMS relative diff 8–79%, stereo-width
  dependent gain/content difference between Chromium's downmix and
  ffmpeg `-ac 1`, plus resampler phase differences).
- **Downstream impact is material:** JS window BPM on browser-decoded audio
  agrees with Python on ffmpeg-decoded audio in only **11/30** tracks
  (16/30 vs full production). Flips are octave-arbitration and gated-refusal
  changes driven by envelope shape, not level alone.
- No codec failures or unsupported inputs in this subset; malformed-input
  refusal is pinned by unit tests (Phase 12/18).

## WP2 — Preprocessing contract

`evaluations/phase19/preprocessing-contract.md`: 8000 Hz mono float32,
segment layout identical to production, explicit browser steps
(decodeAudioData → OfflineAudioContext mono render), edge/error semantics
mirroring Python refusals, and the honest statement that PCM identity is
not expected — decision-level divergence is measured and classified (WP1).

## WP3 — Worker implementation

`tests/js/audio_core_worker.js`: versioned message contract (analyse/cancel
in; result/error out with codes `bad_request|version_mismatch|cancelled|
analysis_error`), sequential job queue, cooperative cancellation between
BPM windows (macrotask-sliced) and every 32 HPCP frames (single HPCP pass
documented atomic), transferable-buffer ownership, snake_case results.
Core gained a UMD guard + optional HPCP cancel callback (additive).
Lifecycle-tested in Node (6 tests: result shape, version mismatch,
malformed requests, cancel-before-start + recovery, concurrent independence,
empty-input refusal). Contract: `evaluations/phase19/worker-contract.md`.

## WP4 — Browser-native E2E prototype

`evaluations/phase19/browser-e2e.html`: off-by-default opt-in flag (verified:
run button disabled until checked) → file pick → Web Audio decode →
mono 8000 render → real Worker analyse (transfer) → rendered result.
Playwright/Chromium proof on a golden WAV: decode 80.1 ms, render 2.3 ms,
worker 70.5 ms, total 152.9 ms; tempo BPM 120 (correct), key `null`
(percussive fixture — HPCP refusal, recorded honestly). No extension files
touched; no NativeLauncher/Python path altered; rollback = uncheck flag.

## WP5 — Extended golden validation

Generator extended (`scripts/make_phase14_golden.py`), fixtures regenerated
(52→64 cases; **all 52 previous cases byte-identical** — diff-verified).
New: tempo drift 118→122 (→120 ✓), abrupt change (→140), competing sections
(→120), swung hip-hop (→**270**, recorded divergence), silence intro (→128 ✓),
transient-heavy (→128 ✓), 0.5 s (→None refusal); dorian (fallback Dm,
production refuses), C/Am ambiguity (fallback Am, production refuses),
weak-C and lowfreq-C (fallback C, production refuses), modulation
(fallback refuse, production G). JS matches Python on every case incl. new
ones (existing golden tests iterate the full set). Non-finite/malformed
inputs are API-level (int16 WAV cannot carry them) — pinned by refusal tests.
Reports: `evaluations/phase19/extended-golden-report.{json,md}`.

## WP6 — Browser performance & resources

Measured in Chromium: decode mean 305 ms/track (30 real MP3s, cold page),
render 10.6 ms/track; E2E golden WAV total 152.9 ms (decode 80.1 + render
2.3 + worker 70.5). Python comparisons are like-for-like only where stages
align (Phase 18: JS analysis-only ≪ Python analysis-only on identical PCM;
browser decode replaces ffmpeg decode as a *different* stage with measured
decision divergence — not a like-for-like speed claim). Repeated worker
create/terminate exercised by harness (fresh Worker per E2E run); no
retention observed across lifecycle tests. Cancellation during decode is
not possible (decodeAudioData is atomic) — documented in worker contract.

## WP7 — Human campaign handoff status

Unchanged and verified accurate: `RECRUITMENT.md`/`HANDOFF.md`/`HANDBOOK.md`
current (two-pass rule reflected), corpus integrity 212/212 (Phase 15/18
re-verifications), progress 0/200. Coordinator action required remains
sending the briefs — external, not done by the agent.

## Tests (WP8)

- `test_phase19.py` 4 OK; JS worker suite 6 OK; extended golden covered by
  existing Phase 14 JS/Python pins (regeneration byte-identical).
- Full Python: **561 OK (15 skipped)**. Full JS: **151/151 pass**.
- Production behaviour changes: **none** (detectors, E1, EDMA, policies,
  thresholds untouched; JS core changes are additive: UMD guard, cancel
  callback — golden outputs unchanged).

## Remaining risks & Phase 20 recommendation

1. **Decode divergence is the browser blocker:** downmix/resampler
   equivalence must be solved (replicate ffmpeg swresample behaviour in JS,
   or find a Web Audio configuration matching it) and re-measured with this
   harness before any authority discussion. Quantified acceptance: downstream
   window agreement ≫11/30, ideally ≥28/30 with classified remainders.
2. Worker integration into the real extension (flagged preview first),
   background-tab throttling behaviour, and multi-segment long-track paths
   in-browser remain unmeasured.
3. Human campaign still gates all accuracy claims (0/200).
**Phase 20:** attack decode equivalence (downmix gain/content + resampler
replication experiment against this harness), then in-extension preview
behind the existing flag — still no automatic switching, Python authoritative.
