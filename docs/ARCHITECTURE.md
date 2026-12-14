# Architecture

Brave Music Downloader (BMD) is a Windows-only, per-user YouTube-audio downloader:
a Manifest V3 browser extension queues tracks, a small Python helper on the same PC
downloads and converts them to WAV/FLAC/MP3 with embedded tags, BPM, musical key and
artwork. There is no server, account or telemetry; the one exception is an opt-in,
off-by-default update check that asks GitHub for the latest release tag
(`check_for_update` in `app/helper/helper.py`) — BMD itself downloads nothing.
User-facing install/usage docs are
in [`app/README.md`](../app/README.md) (installed with the app); the project overview is
in [`README.md`](../README.md). This file is the developer map.

## Component map

| Component | Path | Role |
| --- | --- | --- |
| Browser extension | `app/extension/` | Page button, popup, dashboard. `background.js` (service worker) is the **only** code that talks to the helper; `common.js`/`poller.js` are shared by popup and dashboard. |
| Native bridge | `app/bridge/NativeLauncher.cs` | Byte-for-word forwarder between the browser and the Python host, with the helper in a Job Object so closing the launcher reaps its process tree; compiled by the installer. |
| Native host | `app/helper/native_host.py` | Length-prefixed JSON protocol (`{id, method, params}` → `{id, ok, data\|error}`); singleton lock, diagnostics, dispatch. |
| Helper engine | `app/helper/helper.py` | Single worker thread: prepare → download (yt-dlp) → trim → metadata/MusicBrainz → analyse → encode (FFmpeg) → atomic commit. |
| Audio core | `app/helper/audio_core.py` | Encode commands, loudness, decode windows, BPM/key detection, WAV ID3 embedding. Formats defined once in `FORMATS`. |
| Store | `app/helper/store.py` | SQLite (WAL, `synchronous=FULL`) job queue + library index. Schema v5; v1→v5 additive migrations run in place with a verified pre-migration backup. |
| Library service | `app/helper/library_service.py` | Read-side library queries: FTS search with keyset paging, facets, storage stats, duplicate identification, consistency checks. |
| Intelligence service | `app/helper/intelligence.py` | Versioned per-track deep analysis (loudness/true-peak, clipping, silence, spectral, fingerprint) recorded in `analysis_reports` and mirrored onto tracks; sections degrade independently and failed reports are never cached. |
| AI service | `app/helper/ai_service.py` | Optional assistant backend: user-configured provider only, write-only key, confirm-only validated actions, size-capped scrubbed responses. |
| Media server | `app/helper/media_server.py` | Loopback-only (127.0.0.1) token-gated streaming of indexed library files to the player; per-boot token, pinned extension origin, single Range. |
| Metadata | `app/helper/music_metadata.py` | Conservative MusicBrainz matching and cover-art fetch (HTTPS only). |
| FS safety | `app/helper/bmdfs.py` | The deletion boundary: `safe_unlink`/`safe_rmtree` never follow links/junctions; `commit_new_file` is atomic and never overwrites. |
| Paths | `app/helper/paths.py` | Install/data/output locations; overridable via `BMD_*` environment variables. |
| Installer engine | `app/installer/installer_core.py` | Transactional install/repair/uninstall/diagnose; ownership record drives safe uninstall. |
| Setup program | `app/installer/launcher/` (C, built with Zig) + `Setup.ps1` | Single-file exe: verifies and unpacks the payload, then runs the PowerShell manager UI, which calls the engine. |
| Payload format | `app/installer/payload_container.py` ↔ `launcher_core.c` | `BMDPKG` container appended to the setup PE; both sides must stay byte-compatible (`tests/test_container.py`). |
| Tools pin | `tools.lock.json` | Pinned Python/yt-dlp/Deno/FFmpeg versions + SHA-256; refreshed only by `scripts/refresh_tool_lock.py`. |
| Research modules | `app/helper/beat_tracker.py`, `app/helper/timbre.py` | Experimental Stage 5/6 components. **Not imported by production code** and excluded from the installer payload (`RESEARCH_ONLY` in `scripts/build_release.py`); kept in the tree with their experiments/tests as evidence. See [`evaluations/BPM_KEY_AUDIT.md`](../evaluations/BPM_KEY_AUDIT.md). |

## Download flow

1. The extension sends an enqueue request through the service worker over Native
   Messaging (`com.bravemusic.downloader`); the bridge forwards frames to
   `native_host.py`, whose stdout carries **only** length-prefixed JSON (logs go to
   stderr/file).
2. `Store.enqueue` deduplicates against the library and active jobs, caps queue and
   history sizes, and wakes the single worker thread.
3. `process_job` downloads with yt-dlp (progress, cancellation between stages,
   retry with back-off; cancellation kills the active subprocess), optionally trims
   leading silence losslessly, matches MusicBrainz metadata, measures loudness when
   normalisation is on, then analyses tempo/key from decoded segments.
4. Encoding writes a `.processing-<job>.<ext>` temp file; on success it is committed
   to its final path in one atomic step (`bmdfs.commit_new_file`) under the store
   lock, after a final cancelled/existing check. Incomplete downloads are never
   presented as complete; temp files are always unlinked.
5. Metadata (title/artist/album/BPM/key/source URL) and artwork are embedded in the
   audio file itself for every format — no sidecars. Analysis is best-effort: a
   failed BPM/key/artwork step degrades to “no tag”, never to a failed download,
   and rescued low-confidence tempos are never written to the `TBPM` tag. A failed
   WAV embed is recorded on the job (`metadata_error`) with the audio preserved;
   recovery is remove-the-file and re-queue (no partial tag rewrites).

### Embedded metadata by format

One canonical tag set (`metadata_from_info` + MusicBrainz enrichment) is mapped per
format; missing fields stay absent (the `Unknown artist` display fallback is never
embedded as if real). Verified by reading files back with ffprobe/mutagen in
`tests/test_metadata_embed.py`:

| Field | WAV | FLAC | MP3 |
| --- | --- | --- | --- |
| Title/artist/album/album artist | RIFF INFO + ID3 | Vorbis | ID3v2.4 |
| Track/disc (+totals), date, genre, comment | INFO + ID3 (disc totals ride ID3 only) | Vorbis | ID3 |
| Composer/publisher/ISRC | ID3 (TCOM/TPUB/TSRC) | Vorbis | ID3 (ISRC as `TXXX:isrc`, FFmpeg's mapping) |
| BPM/key | ID3 TBPM/TKEY | TBPM + INITIALKEY | TBPM/TKEY |
| Artwork | ID3 APIC | Picture block | APIC |

WAV has no standard picture/BPM container: those ride the injected ID3 chunk, which
some DAWs ignore — FLAC is the most portable target. Filenames are clean
(`choose_output` strips positively identified source-id suffixes, collisions become
`Name (2).ext`); the library scan recovers ids for clean names from the embedded
Source comment after a database loss.

## BPM and key detection

Production detection lives in `audio_core.py` (`detect_bpm`,
`detect_bpm_detailed`, `bpm_from_segments`, `detect_key`, `detect_key_segments`).
`detect_bpm()` is a thin wrapper over the structured result: it returns the dominant
tempo, or `None` for rescued (sub-gate-only) readings. The structured result adds
competing candidates with relationships (double/half-time, triplet, subdivision),
an eight-way ambiguity label, decomposed confidence, signal quality, coverage and
swing flags — additive keys only; `TBPM` tag content is unchanged. Key detection
refuses to name a key when the harmony is ambiguous rather than guessing.

The full history — eight stages, failed experiments, synthetic and real-world
(GiantSteps+) validation, and known limitations — is preserved in
[`evaluations/BPM_KEY_AUDIT.md`](../evaluations/BPM_KEY_AUDIT.md) and must not be
rewritten to imply accuracy the measurements do not support. Confidence values
are scores, not calibrated probabilities.

## Audio pipeline boundaries

`helper.py` orchestrates everything: download → `decode_segments`
(`audio_core.py`, ffmpeg subprocess) → `bpm_from_segments` +
`detect_key_segments` (pure functions over `(offset, samples)` segments;
samples are compact float32 `array('f')`) → tags dict → `encode_command`
/ `_metadata_args` / `wav_id3_tag`. The detectors are nearly pure: the only
external dependency is optional NumPy for HPCP key detection, with a stdlib
Goertzel/KK fallback. Confidence is structured (`confidence_detail`,
candidate lists) rather than a bare number.

- **Ingestion:** `decode_mono/window/segments` in `audio_core.py` (ffmpeg
  subprocess, compact float32 `array('f')` segments).
- **Preprocessing:** loudness measure + trim decisions as data in `helper.py`
  ffmpeg filters. The browser pipeline follows the contract in
  [`evaluations/phase19/preprocessing-contract.md`](../evaluations/phase19/preprocessing-contract.md).
- **BPM/key:** `bpm_from_segments` / `detect_key_segments` return structured
  results (candidates, ambiguity labels, `confidence_detail`); the tag-facing
  wrappers keep their pre-3.0 behaviour — detector thresholds are unchanged
  and golden fixtures pin them (`tests/fixtures/golden/`).
- **Metadata:** one canonical tag set (`metadata_from_info` + MusicBrainz
  enrichment) mapped per format by `_metadata_args` / `wav_id3_tag`.
- **Extension comms:** Native Messaging JSON via `native_host.py`; the
  extension method whitelist is pinned against the host `METHODS`
  (49 methods) by `tests/test_quality_gates.py`.
- **Browser preview:** the portable JS pipeline in `app/extension/audio/` is
  off by default, flag-gated and labelled experimental (golden fixtures and
  a 200-track real-audio parity benchmark were measured during its
  development; the JSON evidence remains under `evaluations/`). The native
  host remains authoritative for tags, and no runtime switching is enabled.

Standing risks: JS vs Python float behaviour can flip borderline gates —
parity tolerances come from fixture diffs, not assumptions. The URL scrubber
and file hashing live once in `bmdfs.py`, shared by helper, installer and
metadata code.

## Dashboard UI architecture (as built)

The dashboard is three classic scripts in dependency order — `common.js`
(shared link rules, settings binding, job cards, player service; also loaded
by the popup and the service worker via `importScripts`), `poller.js`
(visibility-aware polling), then `dashboard.js` (page controllers) — pinned
by `tests/js/shared.test.js`. There is no bundler or framework; any split of
`dashboard.js` must update that pin and the vm test harness together.

- **Shell:** seven sidebar destinations (Overview, Downloads, Music Library,
  Analytics, AI Assistant, Settings, Diagnostics) with `page()` switching,
  heading focus moves, and per-page descriptions. Playlist import is a tab
  inside Downloads (`dlTab`); the track detail drawer carries its own tab
  list (`dtab`: Overview, Audio intelligence, Metadata, Audio Studio,
  DJ tools) under a persistent track header.
- **Design system:** all tokens live in `:root` in `dashboard.css`
  (surfaces, borders, text tiers, accent/success/warning/danger, focus ring,
  spacing/radii/type/control sizes). Components are the legacy class hooks
  (`.primary/.subtle/.nav/.filter/.select/.panel/.status/.arm`, …) restyled
  from tokens — new rules should use tokens, not raw hex. Layout: sidebar →
  icon rail (≤1100px) → top strip (≤900px); grid items carry `min-width: 0`
  so panels can shrink at narrow widths.
- **State & single-flight:** queue paging is generation-guarded
  (`pagingGeneration`), library search/selection likewise
  (`libGeneration`/`selectGeneration`), and async actions lock their triggers
  (`mutationInFlight`, `analyticsInFlight`, `asBusy`, `importInFlight`).
  `createPlayer` (common.js) mints its media session single-flight and is
  shared by dashboard and popup; exactly one surface owns the `<audio>`
  element, others mirror `bmd.player` storage + `BMD_PLAYER` broadcasts.
  Page bottom padding tracks the measured playback-bar height
  (`--player-h` via `ResizeObserver`).
- **Performance shape:** 2.2s visibility-gated poller; the service worker
  coalesces identical `jobs` reads (2.5s cache, per param-shape); library
  search debounces 300ms; lists render through `syncList` keyed rebuilds.
  Measured (Phase 09, stub RPC): recognizing 50 library rows ≈12ms, page
  switches ≈11ms — native RPC latency dominates real-world timing.
- **Settled states:** every list surface renders loading → empty/unavailable
  explicitly (queue, library, analytics, diagnostics summary with
  Healthy/Attention/Missing/Incompatible/Unknown + next step). Errors are
  reported next to their trigger; player errors live in the playback bar.

## Native Messaging protocol v2

The host (`native_host.py`) and the service worker negotiate protocol 1–2 at
`health`: the reply advertises `protocols_supported`, a per-boot `boot_id` and
capability features when v2 is negotiated. Requests may carry a `request_id`
for idempotency (a replayed delivery executes at most once per host boot);
failures answer `{id, ok: false, code, error}` with stable codes
(`unknown_method`, `malformed_request`, `invalid_params`, `not_found`, …) and
URL-query-stripped messages. Slow methods (`media.*`, `intelligence.*`,
`dj.*`, studio jobs) run on a bounded threaded lane (semaphore 4) so `cancel`
is answered immediately on the fast lane; queue state survives a host restart
in SQLite. The full as-built specification is preserved in git history at commit
`4603dd6` (see [`HISTORY.md`](HISTORY.md) for the archive location).

## Installer chain

`BraveMusicDownloader-Setup.exe` (C launcher) verifies each payload entry’s SHA-256,
unpacks the bootstrap, and starts Windows PowerShell on `Setup.ps1`. The script
provides a verified Python and delegates every risky operation to
`installer_core.py`: staged transactional install with journal/rollback, component
reuse on upgrade (unchanged tools are not re-downloaded), native-messaging
registration, and an install-manifest ownership record. Uninstall removes only what
that record owns — music, settings and history are kept by default (history only
with explicit confirmation); repair fixes exactly what diagnostics mark.

## Invariants

- Payload files are LF-only and PowerShell scripts ASCII-only (`.gitattributes`
  enforces LF; the release build refuses the tree otherwise).
- The version in `VERSION` must match the extension manifest, `helper.py`,
  `installer_core.py`, `Setup.ps1`, `setup_version.h`, `setup.manifest`,
  `CHANGELOG.md`’s first version heading, both READMEs and the MusicBrainz
  user-agent — enforced by `scripts/build_release.py` (`check_versions`). See
  [`DEVELOPMENT.md`](DEVELOPMENT.md) for the bump checklist.
- Extension ID derives from the manifest `key` and must match `extension_id.txt`
  and `Setup.ps1` (`check_identity`).
- Deletions go through `bmdfs`; JSON writes are atomic; IPC boundaries validate
  strictly (sender checks in the service worker, typed params in the host).
- Two builds from the same sources, Zig version and tool lock produce
  byte-identical installers.
