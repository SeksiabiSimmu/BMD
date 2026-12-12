# Worker Contract (Phase 19 WP3)

*Implementation: `tests/js/audio_core_worker.js` (browser classic Worker via
`importScripts('audio_core_portable.js')`; also requireable in Node for tests).
Experimental only — the E2E harness gates it behind an off-by-default flag.*

## Messages

| Direction | Shape |
|---|---|
| in | `{type:'analyse', jobId, contractVersion:1, segments:[[offsetSec, Float32Array], ...]}` |
| in | `{type:'cancel', jobId}` |
| out | `{type:'result', jobId, contractVersion:1, result:{tempo, key, camelot}}` |
| out | `{type:'error', jobId, contractVersion:1, code, message}` |

Error codes: `bad_request` (malformed/unknown type, missing segments),
`version_mismatch`, `cancelled`, `analysis_error`. `result.tempo` keeps the
Python snake_case detail serialization (Phase 14 contract).

## Lifecycle & concurrency

- One job at a time (internal sequential queue); jobIds namespace state —
  concurrent submissions cannot corrupt each other (tested).
- Cancellation is cooperative: checked between BPM windows (macrotask-sliced
  via `setTimeout 0`) and every 32 HPCP frames. A single HPCP pass (~50 ms)
  is otherwise atomic — cancel latency is bounded by the current slice,
  documented rather than hidden.
- Cancel-before-start, cancel-during-windows, and post-cancel recovery are
  unit-tested (`tests/js/audio_core_worker.test.js`); state resets per job,
  worker reuse across jobs verified, `terminate()` is the caller's lifecycle
  tool (harness terminates after each run).
- Buffers: caller transfers `Float32Array` buffers (zero-copy where supported);
  after transfer the sender must not touch them. Worker retains nothing
  between jobs.
- Version mismatch fails before any analysis; unknown message types are
  `bad_request`, never silently ignored.

## Verified behavior (Phase 19)

Node lifecycle tests: result shape + tempo correctness, version mismatch,
malformed requests, cancel-before-start + recovery, concurrent-job
independence, empty-segment refusal result. Chromium E2E (WP4 harness):
real Worker spawn → decode → analyse → snake_case result, 70.5 ms worker time
for a 15 s golden WAV; flag-off state disables the run button entirely.
