# Resource Reliability (Phase 22 WP6)

*Measured where the environment permits; unmeasured items are named, not claimed.*

## Measured (Chromium, this machine)

- **Decode+analyse one 120 s MP3 (main-thread probe):** heap 3.7 MB →
  80.7 MB after decode+preprocess+analysis (decoded stereo buffer itself is
  ~46 MB; the remainder is copies/intermediates held by the probe scope).
  With transferable handoff to the Worker (production preview path), the
  main thread drops its references immediately; the Worker owns the single
  mono-8k copy (~3.8 MB). Heap-after in the probe is an upper bound, not the
  preview path's steady state.
- **Stage timings (bench200 means):** fetch 15 ms, decode 477 ms,
  preprocess (swr-match) ~454 ms (sinc run 249 ms), BPM 44 ms, key 83 ms.
  Python equivalents: decode 196 ms, BPM 537 ms, key 429 ms.
- **Repeated analysis:** Worker lifecycle tests run sequential jobs +
  cancel + recovery on one worker instance with no state leakage
  (Node suite); E2E harness creates/terminates a Worker per run.
- **Cancellation responsiveness:** cooperative at BPM-window boundaries
  (macrotask-sliced) and every 32 HPCP frames; one HPCP pass (~50–100 ms)
  is atomic — documented granularity in the worker contract.
- **Large files:** corpus previews are 120 s; decode is capped by segment
  slicing (production: 120 s opening decode; browser v3: caller-supplied
  channels — harness slices to the same segment layout). Whole-file
  decodeAudioData of arbitrary huge files is *not* bounded in the preview
  harness — a known preview limitation, recorded here rather than patched
  speculatively (production path unaffected).

## Not measured (explicit)

- Browser tab backgrounding/throttling (headless environment cannot
  background a tab faithfully); long-file (>10 min) browser decode memory;
  Firefox/WebKit memory (WebKit API-blocked); Safari anything.
- Worker memory retention across many jobs in a long-lived popup/worker
  (tests cover sequential correctness, not hour-long soak).

## Leak/retention checks performed

- No retained Float32Arrays between Worker jobs (state = cancelled-set only).
- Kernel cache in sinc resampler is per-call (released after return);
  swr-match kernels are module constants by design.
- Repeated Worker creation/termination in E2E harness: clean shutdown per run.

## Verdict

Preview path is resource-safe for single-file interactive use in Chromium
today. Long-file/background behaviour is the open risk item for Phase 23,
alongside the human campaign blocker.
