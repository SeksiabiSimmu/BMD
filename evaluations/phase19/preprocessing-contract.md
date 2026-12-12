# Phase 19 Preprocessing Contract — shared by Python (authoritative) and browser

*Normative for parity claims. Production Python behaviour is unchanged;
browser implementations must conform or record a classified difference.*

## 1. Target representation

- Sample rate **8000 Hz**, **mono**, float32 samples in `[-1, ~1]`
  (no hard clipping in either path: ffmpeg float decode and Web Audio both
  produce unclipped float; detector stages assume input-scale-agnostic RMS).
- Segment = `(offset_seconds, samples)`; detectors never mutate or retain
  caller buffers (Phase 14 ownership rule).

## 2. Python production path (reference)

- ffmpeg decode: `-ac 1 -ar 8000 -f f32le` (mono downmix + resample by
  libswresample defaults), 50 s opening stretch for ≤150 s tracks
  (`decode_mono`), seeked 30 s windows ×3–4 spread over the track for
  longer (`decode_segments`/`decode_window`), ffprobe duration with
  fallback to the opening stretch.
- Empty/short decode (<1 s of PCM) → `None` segments → analysis refuses.

## 3. Browser path (contract)

1. `decodeAudioData` on an `OfflineAudioContext` — decode is complete-file
   only; codec support is browser-dependent (capability-detect, never fake).
2. Mono + resample in one explicit step: render through
   `OfflineAudioContext(1, ceil(duration*8000), 8000)` with the decoded
   buffer as source. Channel downmix follows Web Audio spec defaults;
   the resampler is the browser's (implementation-defined) — **this is the
   measured variable in WP1, not an assumed identity with libswresample.**
3. Segment identically to Python: ≤150 s → first 50 s; longer → 30 s windows
   at the same spread offsets (`decode_segments` rules). The E2E harness
   currently takes the first 50 s / single stretch for long files (documented
   limitation, measured in WP1 comparisons on whole-file decode + slicing
   in-page to the same segment layout where feasible).
4. Float32 `Float32Array` handed to the Worker by transfer; after transfer
   the sender must not touch the buffer.

## 4. Edge/error semantics (both runtimes)

- Empty input, <512 samples, silence/DC: detectors refuse (`None`), never throw.
- Non-finite samples: BPM window → `None` reading; key segment → dropped;
  all dropped → refusal (Phase 12 guards, mirrored in JS).
- Malformed/unsupported decode: Python → empty segments (tags skipped);
  browser → typed error `decode_error` surfaced to the caller, no partial
  samples analysed. Partial decode success is not a contract outcome.
- Duration/boundary: sample counts may differ by <1 ms of samples between
  decoders (priming/padding); downstream window slicing is by sample index,
  so boundary shifts are classified in WP1, not hidden.

## 5. Serialization

Segment interchange (parity harnesses): raw float32le + offsets manifest +
SHA-256 of the concatenated bytes. Analysis results: snake_case detail
dicts (Phase 14), contractVersioned at the Worker boundary (Phase 19 WP3).

## 6. What parity means here

Decode-level PCM identity between ffmpeg and a browser decoder is **not**
expected bit-for-bit. The contract requires: same segment layout, same
downstream decisions unless a classified decode difference explains a flip,
and quantified sample-level deltas (count, RMS, correlation, max abs diff)
per track — see `decode-parity.json` (WP1 outputs).
