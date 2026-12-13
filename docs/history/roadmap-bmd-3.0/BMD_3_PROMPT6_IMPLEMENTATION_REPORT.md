# BMD 3.0 — Prompt 6 Implementation Report: Integrated Music Player

## Delivered

**Host media service** — new `app/helper/media_server.py` (loopback-only, ephemeral port, per-boot token with rotation, pinned-origin CORS + foreign-origin 403, tracks-index-only file resolution inside OUTPUT with link refusal, single-range GET/HEAD, no-listing), started lazily by `media.session` and stopped with the host session. `media.peaks` (threaded lane) + artwork extraction with `(id,size,mtime)` disk caches in `helper.py` (`compute_peaks`, `extract_artwork`, `_iter_pcm16_samples` streaming decode). NM whitelist extended both sides (`media.session`, `media.peaks`, both read-only); `health` advertises `media_server`/`waveforms` at protocol 2.

**PlayerService** — `createPlayer()` in `common.js` (shared by popup+dashboard, unit-tested with injected fakes): owner/mirror model over one `<audio>` element, media-session minting + storage.session caching, play/pause/next/prev/seek/volume, repeat off/all/one, shuffle, queue contexts, position persistence + paused resume, Media Session handlers/metadata, one-shot re-session on stream error then labelled failure, cross-surface `BMD_PLAYER` broadcasts (listener registration injected by pages to preserve common.js's no-listener invariant).

**UI** — dashboard persistent playback bar (artwork, metadata/context, transport, shuffle/repeat, waveform canvas fed by cached peaks, seek+times, volume, keyboard shortcuts), Library-detail Play and playlist-row Play with queue contexts, popup mini-player (mirrors + controls; owns audio only if started there — closing the popup stops it, dashboard is the persistent surface).

## Tests

- **Python `tests/test_media_v2.py` (11, CI standard tier):** full + range/suffix/416/HEAD serving, token/track 404-oracle behaviour, unindexed/linked file refusal, origin 403/CORS, artwork route + token rotation immediacy, loopback-bind assertion, `media.session` dispatch→real HTTP round-trip, peaks bucketing + cache-hit decode-once + missing-file rejection, artwork cache hit, `media.peaks` validation.
- **JS:** `shared.test.js` +6 PlayerService tests (session URL/persist, ended-advance, repeat-one, shuffle≠current, toggle, error re-session-once-then-surface, storage resume, non-owner broadcast-only); `dashboard.test.js` playback-bar test (bar appears/fills on Play, `media.session` issued). One invariant interaction found & fixed by design: listener registration moved from common.js to pages (script-order test green again).
- **Regressions:** Python `test_app + test_library_v2 + test_protocol_v2 + test_media_v2 + test_quality_gates` = **207 OK**; JS full suite **195/195**; Ruff clean.

## Architecture & compatibility

See `BMD_3_PLAYER_ARCHITECTURE.md` (access-option comparison rejecting File-System-Access and NM-transfer, security shape, format/browser matrix, waveform/artwork caching, reliability mapping).

## Residuals

Real-ffmpeg peaks/artwork *extraction* paths are exercised in CI's standard tier but skipped on this dev machine (no ffmpeg on PATH; unit tests cover bucketing/caching with a stubbed decoder). No live-Brave listening test was performed (Playwright/Chromium playback of the loopback stream is the natural next verification; the HTTP contract itself is test-proven). Owner-surface-close stopping playback is the documented single-owner limitation. Gapless playback and crossfade remain out of scope (MASTER §11).
