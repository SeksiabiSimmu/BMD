# Architecture

Brave Music Downloader (BMD) is a Windows-only, per-user YouTube-audio downloader:
a Manifest V3 browser extension queues tracks, a small Python helper on the same PC
downloads and converts them to WAV/FLAC/MP3 with embedded tags, BPM, musical key and
artwork. There is no server, account or telemetry; the one exception is an opt-in,
off-by-default update check that asks GitHub for the latest release tag
(`check_for_update` in `app/helper/helper.py`) — BMD itself downloads nothing.
User-facing install/usage docs are
in [`app/README.md`](app/README.md) (installed with the app); the project overview is
in [`README.md`](README.md). This file is the developer map.

## Component map

| Component | Path | Role |
| --- | --- | --- |
| Browser extension | `app/extension/` | Page button, popup, dashboard. `background.js` (service worker) is the **only** code that talks to the helper; `common.js`/`poller.js` are shared by popup and dashboard. |
| Native bridge | `app/bridge/NativeLauncher.cs` | Byte-for-word forwarder between the browser and the Python host, with the helper in a Job Object so closing the launcher reaps its process tree; compiled by the installer. |
| Native host | `app/helper/native_host.py` | Length-prefixed JSON protocol (`{id, method, params}` → `{id, ok, data\|error}`); singleton lock, diagnostics, dispatch. |
| Helper engine | `app/helper/helper.py` | Single worker thread: prepare → download (yt-dlp) → trim → metadata/MusicBrainz → analyse → encode (FFmpeg) → atomic commit. |
| Audio core | `app/helper/audio_core.py` | Encode commands, loudness, decode windows, BPM/key detection, WAV ID3 embedding. Formats defined once in `FORMATS`. |
| Store | `app/helper/store.py` | SQLite (WAL, `synchronous=FULL`) job queue + library index. Schema v1, migrated in place. |
| Metadata | `app/helper/music_metadata.py` | Conservative MusicBrainz matching and cover-art fetch (HTTPS only). |
| FS safety | `app/helper/bmdfs.py` | The deletion boundary: `safe_unlink`/`safe_rmtree` never follow links/junctions; `commit_new_file` is atomic and never overwrites. |
| Paths | `app/helper/paths.py` | Install/data/output locations; overridable via `BMD_*` environment variables. |
| Installer engine | `app/installer/installer_core.py` | Transactional install/repair/uninstall/diagnose; ownership record drives safe uninstall. |
| Setup program | `app/installer/launcher/` (C, built with Zig) + `Setup.ps1` | Single-file exe: verifies and unpacks the payload, then runs the PowerShell manager UI, which calls the engine. |
| Payload format | `app/installer/payload_container.py` ↔ `launcher_core.c` | `BMDPKG` container appended to the setup PE; both sides must stay byte-compatible (`tests/test_container.py`). |
| Tools pin | `tools.lock.json` | Pinned Python/yt-dlp/Deno/FFmpeg versions + SHA-256; refreshed only by `scripts/refresh_tool_lock.py`. |
| Research modules | `app/helper/beat_tracker.py`, `app/helper/timbre.py` | Experimental Stage 5/6 components. **Not imported by production code** and excluded from the installer payload (`RESEARCH_ONLY` in `scripts/build_release.py`); kept in the tree with their experiments/tests as evidence. See `BPM_KEY_AUDIT.md`. |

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
[`BPM_KEY_AUDIT.md`](BPM_KEY_AUDIT.md) and must not be rewritten to imply accuracy
the measurements do not support. Confidence values are scores, not calibrated
probabilities.

## Phase 14 — shared Audio Core foundation (implemented, experimental JS)

*Status after Phase 20: golden fixtures (64 cases), the typed Python facade,
the full JS pipeline (aggregation + E1 + HPCP Policy A), a 200-track
real-audio parity benchmark (200/200 decision-identical on identical PCM),
a Worker execution path proven in Chromium, decode-equivalence work
(swr-matched JS preprocessing: 198/200 BPM + 200/200 key agreement through
*different* decoders — see `evaluations/phase20/`), and an off-by-default
browser preview in the popup (`app/extension/audio/`, flag-gated, labelled
experimental) exist. The native host remains authoritative; no runtime
switching is enabled. The proposal that follows is retained as the migration
rationale. Phase 21 addendum: cross-browser decode measured (Chromium
24/30, Firefox 28/30 downstream agreement on the harness subset; Playwright
WebKit has no OfflineAudioContext — Safari itself untested), and the
Phase 20 decode-span fix quantified (BPM changed 49/200, key 93/200, E1
flips 19 — span only, detectors identical; see `docs/history/DEVELOPMENT-HISTORY.md`).*

### Current boundaries (verified Phase 13)

`helper.py` orchestrates everything: download → `decode_segments`
(`audio_core.py`, ffmpeg subprocess) → `bpm_from_segments` +
`detect_key_segments` (pure functions over `(offset, samples)` segments;
samples are now compact float32 `array('f')`) → tags dict → `encode_command`
/ `_metadata_args` / `wav_id3_tag`. The detectors are already nearly pure:
the only external dependency is optional NumPy for HPCP key detection, with
a stdlib Goertzel/KK fallback. Confidence is already structured
(`confidence_detail`, candidate lists) rather than a bare number.

### Proposed Audio Core interfaces

| Concern | Interface (sketch) | Current home |
| --- | --- | --- |
| Ingestion | `decode(source) -> Segment[]` (offsets + float32 samples) | `decode_mono/window/segments` |
| Preprocessing | loudness measure + trim decisions as data in/out | helper ffmpeg filters |
| BPM | `detect_tempo(segments) -> TempoResult` (bpm, alt, ambiguity, confidence_detail) | `bpm_from_segments` |
| Key | `detect_key(segments) -> KeyResult` (key, camelot, calibrated confidence) | `detect_key_segments` |
| Metadata | `build_tags(...) -> TagSet` per format | `_metadata_args`, `wav_id3_tag` |
| Extension comms | Native Messaging JSON (unchanged wire format) | `native_host.py` |

### Migration steps (ordered, each reversible)

1. **Freeze behaviour with golden fixtures.** Turn the synthetic audit cases
   (`tests/audit_bpm_key.py` generators) into versioned fixture files with
   expected outputs; any core change must reproduce them bit-for-bit
   (float-tolerance stated per field). This is the parity harness Phase 14 needs
   *before* porting anything.
2. **Facade in the helper (no behaviour change).** Wrap decode→analyse→tags
   behind the interfaces above inside `audio_core.py`/`helper.py`; keep the
   Native Messaging protocol and tag formats byte-identical.
3. **Portable subset first.** The stdlib Goertzel/KK key path and the Python
   tempogram are the portable core (no NumPy). Prototype them in JS
   (`Float32Array` in, same fixtures) and measure parity + latency in-browser;
   HPCP/FFT in JS only if parity holds — otherwise the browser core is an
   instant-preview path and the native host remains authoritative for tags.
4. **Extension integration.** Service worker (sole Native Messaging caller)
   keeps final authority; an in-browser core may only add preview hints,
   clearly labelled as such, never silently differing tag values.
5. **Shared fixture corpus.** Versioned synthetic + licensed-audio fixtures run
   in both Python and JS CI lanes; accuracy claims cite fixture-set versions.

### Risks / open questions

JS vs Python float behaviour (Goertzel sums, FFT rounding) can flip borderline
gates (tonic margin 0.05, mode gap 0.015) — parity tolerances must be decided
from fixture diffs, not assumed. Browser latency/memory budgets for
60 s analysis need measurement (current Python: ~0.3 s per detector at
8 kHz mono). The URL scrubber and file hashing live once in `bmdfs.py`, shared by
helper, installer and metadata code; the extension's method whitelist is pinned
against the host's `METHODS` by `tests/test_quality_gates.py`.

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
