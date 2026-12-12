# Browser-Native Audio Analysis — Architecture Proposal (Phase 18 WP6)

*Proposal only. Nothing here is implemented or wired into the extension.
Python/native host remains authoritative for all tags. This document defines
how a future browser-native engine could be added behind a feature boundary
without forking behaviour.*

## Current architecture (verified)

Extension (MV3) → service worker (sole Native Messaging caller) →
NativeLauncher → `native_host.py` (length-prefixed JSON) → `helper.py`
(download via yt-dlp → decode via ffmpeg → `analyse_segments` facade →
encode+embed). The JS prototype (`tests/js/audio_core_portable.js`) is a
test-only mirror: full BPM pipeline (windowing, aggregation, E1) and key
(HPCP Policy A + Goertzel fallback) measured at parity on golden + real audio.

## Proposed component boundaries

| Concern | Browser-native | Native host (authoritative) | Shared/testable |
|---|---|---|---|
| Audio acquisition | Page-context audio element / `fetch` → `AudioContext.decodeAudioData` or Web Audio capture | yt-dlp download (unchanged) | — (runtime-specific) |
| Decoding/resampling | `OfflineAudioContext` to mono 8000 Hz `Float32Array` segments (≤50 s first stretch, 30 s windows) | ffmpeg `decode_segments` (unchanged) | Segment contract identical: `(offsetSec, samples)` |
| Analysis | Worker (`audio-core.worker.js`) running the portable core | Python `analyse_segments` | **Same fixtures, same gates** |
| Confidence/refusals | Mirror shapes (`TempoDetail`/`AnalysisResult`) | Same shapes (facade) | Golden + real-audio parity suites |
| Metadata | Preview display only (clearly labelled "preview") | Writes TBPM/TKEY/camelot tags | Tag schema identical |
| Communication | `postMessage` worker ↔ service worker; service worker ↔ native host unchanged | Native Messaging (unchanged) | Versioned contract (below) |

## Worker & responsiveness model

- Analysis never runs on main/UI threads: a dedicated Worker owns the JS core;
  jobs are `{jobId, segmentsTransferable}` with **transferable** `Float32Array`
  buffers (zero-copy handoff; worker owns the buffer after transfer, caller
  drops its reference — ownership stated per message).
- Progressive results: window readings stream back as computed; cancellation
  via `{type:'cancel', jobId}` checked between windows/frames (mirrors the
  Python cooperative cancellation points). Long tracks chunk by segment.
- Memory guardrails: decode cap mirrors Python (segments, not whole files);
  worker terminates on job completion/error and is respawned (no leaked state);
  `performance.memory` sampling in dev builds only.
- UI: preview values render with an explicit "browser preview — Python
  analysis pending" state; final file tags come only from the native host.

## Contracts & versioning

- Analysis contract version travels with every result:
  `{contractVersion: 1, tempo: {...snake_case detail...}, key, camelot}` —
  field-for-field the Python `AnalysisResult`. Any behavioural change bumps
  the contract version; both runtimes assert their version before comparing.
- Determinism: pure functions, no RNG, no clock dependence in results
  (timestamps live outside the core). Identical samples ⇒ identical output
  on both runtimes (parity-proven at decision level; float confidence may
  differ ~1e-2 — tolerated only where decisions don't flip, per parity catalog).

## Capability detection, flags, rollback

- Feature-detect at runtime: `Worker`, `OfflineAudioContext`,
  `AudioContext`, transferable support. Missing any → browser analysis
  disabled silently, native path unchanged (it already is the default).
- Master flag (build-time + remote-off default): browser preview OFF unless
  explicitly enabled per build/channel. Rollback = flag off; no data migration
  (preview results are never persisted as tags).
- **No automatic runtime switching of authority.** Promotion criteria before
  any authority change (future phase decision): parity on the 200-track
  real-audio benchmark at decision level + human-labelled accuracy evaluation
  (Phase 15/16 campaign) on both runtimes. Coverage alone never promotes.

## Cross-browser considerations

- `decodeAudioData` codec support differs (Safari vs Chromium/Firefox) —
  capability-detect and degrade to native-only; never fake a decode.
- Worker/SharedArrayBuffer restrictions (COOP/COEP) — design assumes plain
  transferable buffers, no SAB dependency.
- FFT is hand-rolled radix-2 (no WASM dependency) to keep the prototype
  dependency-free; WASM FFT is a Phase 19+ optimization only if profiling
  in-browser shows need, with parity re-measured.

## Testing strategy (shared)

- Golden fixtures (`tests/fixtures/golden`) run unchanged in Node tests today;
  the same suite runs in-browser via a test harness page (Playwright) against
  the worker build.
- Real-audio parity benchmark (Phase 18 WP4 artifacts) is the acceptance gate
  for any future browser build: identical decoded segments in, classified
  mismatches out, zero unexplained classes before authority is discussed.

## Migration sequence (future phase, not now)

1. Worker-ize the existing prototype verbatim (no algorithm edits); parity
   re-run in-browser via Playwright.
2. Preview-only UI integration behind flag (default off).
3. Human-labelled evaluation on both runtimes (requires Phase 15/16 campaign).
4. Authority decision only on that evidence; native path remains fallback.
