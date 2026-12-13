# BMD 3.0 — Integrated Player Architecture & Decisions (Prompt 6)

## 1. Audio-access decision (the load-bearing choice)

| Option | Verdict | Why |
|---|---|---|
| Browser File System Access (`showOpenFilePicker`/handles) | ❌ rejected | Per-file user pickers; handles don't survive library-scale browsing; Chrome-only; every track would need re-granting. |
| Transfer bytes over Native Messaging | ❌ rejected (brief-explicit) | 1 MiB frames, JSON/base64 bloat (~33%), whole-file buffering, no Range/seek, blocks the command pipe. |
| Extension-managed local URLs (`blob:` from File System Access) | ❌ rejected | Same picker problem as row 1. |
| **Native-host loopback streaming** ✅ chosen | ✅ | Host already owns the files/index; HTTP gives Range/seek/HEAD/content-types natively; browser `<audio>` does the decoding (no host CPU). Cost: a small, hardened HTTP surface — bounded below. |

## 2. Media server security shape (`app/helper/media_server.py`)

- Binds **`127.0.0.1` only**, ephemeral port (OS-assigned; loopback-only asserted in tests).
- **Per-boot 256-bit token** (`secrets.token_hex(32)`, `hmac.compare_digest`), rotated on demand (`media.session {rotate:true}`) and per process boot; wrong/absent token and unknown track both answer **404** (no oracle).
- **Origin:** present-but-foreign `Origin` → 403; CORS granted only to the pinned extension origin `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab`. Non-browser local callers still need the token.
- **Routes only:** `GET|HEAD /media/<32-hex>?t=` and `/artwork/<id>?t=`; everything else 404. No listing, no directory structs.
- **Files:** resolved from `tracks` rows only; path must be strictly inside OUTPUT (`bmdfs.is_within`) and not a symlink/junction (`is_link` refused even when indexed — test-pinned).
- Single-range `Range` support (incl. suffix), 416 on unsatisfiable, `Accept-Ranges`, `Cache-Control: no-store` on media. Started lazily on first `media.session`, stopped with the host session (`native_host.main` finally).
- The token reaches only extension pages (via NM `media.session`, stored in `storage.session` with local fallback in-memory mirrored state); it is never logged by the host.

## 3. PlayerService (`common.js createPlayer`) — one state machine, all surfaces

- **Owner model:** the surface that starts playback owns the single `<audio>` element. Other surfaces mirror state (storage `bmd.player`, throttled writes ≤5 s for position, immediate for play/pause/track changes) and *broadcast* controls (`BMD_PLAYER` runtime messages, relayed page-to-page; registration injected by pages so common.js keeps its no-listener invariant). Owner closing stops playback and clears via its last pause/persist — documented limitation; dashboard is the persistent surface, popup mini-player is a remote/control view unless it started playback.
- **Features:** play/pause, next/prev (prev >3 s restarts track), seek, volume (persisted), repeat off/all/one, shuffle (≠current), queue contexts (library list, playlist), position persistence + paused resume at stored position, Media Session API (metadata + play/pause/seek/next/prev handlers, guarded), error recovery (one automatic re-session on stale token/host restart, then a labelled error — never a retry loop).
- **Surfaces:** dashboard persistent bottom bar (artwork, title/artist/context, transport, shuffle/repeat, seek+times, volume, waveform canvas, keyboard: Space toggle when bar-focused, Ctrl+←/→ prev/next) and popup mini-player (title, toggle, next). Library detail Play + playlist-row Play start playback with the right queue context.

## 4. Formats & compatibility matrix

| Format | Brave/Chromium (target) | Firefox | Safari/WebKit | Notes |
|---|---|---|---|---|
| WAV (PCM 24-bit) | ✅ native | ✅ | ✅ | `audio/wav` |
| FLAC | ✅ native | ✅ | ✅ (modern) | `audio/flac` |
| MP3 320k | ✅ native | ✅ | ✅ | `audio/mpeg` |
| Media Session API | ✅ | ⚠️ partial (metadata/handler gaps) | ⚠️ partial | Best-effort guarded; core playback unaffected |
| Range seeking over loopback HTTP | ✅ | ✅ | ✅ | Single-range implemented server-side |

BMD only ever writes WAV/FLAC/MP3 (Prompt 5 index), so unsupported-format handling reduces to: unknown extension inside an indexed row → `application/octet-stream` → browser error event → re-session once → labelled error toast. No transcoding-for-playback is offered (files are already browser-playable by construction).

## 5. Waveforms & artwork (cached, never re-analysed)

- **Peaks:** `media.peaks` (threaded lane) → `helper.compute_peaks`: ffmpeg decode to mono 8 kHz s16le streamed (bounded memory, 240 buckets), cache file `cache/waveforms/<id>-<size>-<mtime>.json` via atomic write. Cache key includes size+mtime, so an unchanged file is decoded once ever; a changed file re-decodes once. Missing/outside/linked files raise a validation error. Dashboard draws peaks with played-portion colouring; canvas absence (tests/old engines) degrades silently.
- **Artwork:** `/artwork/<id>` serves the embedded cover extracted once by ffmpeg (`cache/artwork/<id>-<size>-<mtime>.jpg`, >100 B sanity, atomic rename); no embedded picture → 204 → UI placeholder tile. Extraction failures are best-effort (None), never player failures.

## 6. Reliability mapping

Missing file: indexed-but-gone → row serves `file_present:false` in library; stream request → 404 → error event → re-session → labelled error. Unsupported/corrupt audio: browser error event, same path. Browser suspension: SW death doesn't own audio (page element); page close stops owner (documented). Navigation (dashboard page switches): bar is outside routed sections, playback continues. Audio-device interruption: browser `pause` event syncs state; resume via toggle/MediaSession. Host restart: token/port rotate → one re-session retry. Large files: streamed with Range, never buffered whole on either side (host reads 256 KiB chunks; browser streams).

## 7. Performance notes

Media serving is I/O-bound chunked reads (256 KiB) with no host decode. Peaks cost one streaming decode per unique (id,size,mtime) ever (240-bucket pass over 8 kHz mono ≈ 1 MB/min of audio); artwork one ffmpeg frame extraction per unique file. Player state writes are throttled (position ≤1/5 s, transitions immediate). Measured test-suite timings are in TEST_EVIDENCE-equivalent Prompt 6 report below.
