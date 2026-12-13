# BMD 3.0 — Existing Feature Inventory

Evidence classes: **V** verified (test-backed) · **I** implemented, partial/no live evidence · **E** experimental/off-path · **X** absent (listed so 3.0 planning doesn't re-invent or assume it).

| # | Feature | Class | Evidence |
|---|---|---|---|
| F-01 | Queue current YouTube track (button, context menus, `Alt+Shift+M`) | V | `content.js`, `background.js:385-415`, `content.test.js` 27 tests |
| F-02 | Playlist preview + import (≤200, select-all) | V | NM `preview` (`helper.py:1434`), popup/dashboard flows + JS tests |
| F-03 | Formats WAV/FLAC/MP3, per-job `format` | V | `audio_core.FORMATS:38`, encode tests `test_app.py:608,720,733` |
| F-04 | Embedded tags (title…ISRC, BPM/key/camelot, source URL) all formats | V | read-back `test_metadata_embed.py` (12 tests) |
| F-05 | Embedded artwork (CAA > thumbnail), probe-and-drop unusable covers | V | `helper.py:1210`, embed tests |
| F-06 | MusicBrainz matching + cover fetch (opt-in, off by default) | V | `music_metadata.py` gates; `test_music_metadata_pure.py` |
| F-07 | Loudnorm (2-pass linear, −16 LUFS) when `normalize` on | V | `helper.py:938`, `audio_core.make_filter:88` |
| F-08 | Leading-silence trim (lossless pre-pass, opt-in) | V | `trim_leading_silence helper.py:928` |
| F-09 | BPM detection + structured detail (alt/contested/ambiguity, E1) | V(synth) | `detect_bpm_detailed:838`; accuracy vs humans **unmeasured** (0 labels) |
| F-10 | Key detection HPCP+EDMA primary, KK fallback, Camelot | V(synth) | `detect_key_segments:1093`; same label caveat |
| F-11 | Queue: dedup, caps (200/5000), retry ×3, cancel-kills-subprocess, crash resume | V | `store.py`, `test_app.py` §5 of host audit |
| F-12 | Keyset-paged job list + state filter (popup/dashboard) | V | `store.py:300-348`, dashboard generation-guarded paging tests |
| F-13 | Notifications + badge on done/error; 1-min alarm watch | V | `background.js:279-382`, `background.test.js` |
| F-14 | Diagnostics (tools/hashes/DB/disk) + installer diagnose/manage | V(engine) | `helper.diagnostics:1500`, `installer_core.diagnose:1713` |
| F-15 | Opt-in update check (24 h cache, GitHub tag only) | V | `check_for_update helper.py:1666-1690` |
| F-16 | Transactional install/repair/uninstall, journal rollback, ownership-scoped uninstall | V(engine) / I(clean-VM) | `installer_core.py`, RC-01 owed |
| F-17 | Smart-update tool reuse on upgrade (hash-verified, no re-download) | V | `installer_core.install_components:1364` |
| F-18 | Pinned online-only tools (Python/yt-dlp/Deno/FFmpeg/NumPy), hash-verified | V | `tools.lock.json`, §Deps |
| F-19 | Clean filenames + `Name (2).ext` collisions; library ID recovery from embedded Source comment | V | `choose_output`, library reconcile |
| F-20 | SW resilience: backoff persistence, ambiguous-outcome reporting, jobs coalescing | V | `background.js:55-276`, 35 tests |
| F-21 | Browser tempo/key preview from local file (popup only, off by default, never tagged) | I | `popup.js:331-392`; JS suite does not exercise the flow (TD-02) |
| F-22 | JS audio core parity (200/200 decision-identical on identical PCM; 198/200 BPM via different decoders) | V(lab) | `evaluations/phase19-21/`, golden fixtures 64 cases |
| F-23 | Beat tracker (Ellis DP) / timbre classifier | E | `beat_tracker.py`, `timbre.py`; measured, rejected, `RESEARCH_ONLY` |
| F-24 | Key variants: pooled-HPCP, tuning-aware, segment-agreement | E | `key_experiment.py` A–E; not promoted |
| F-25 | E1 tempo-prior experiment module | E→prod rule | `bpm_experiment.py` frozen oracle; rule live in `audio_core:390` |
| F-26 | Side Panel UI | X | zero hits; surfaces = popup + options page only |
| F-27 | TypeScript / bundler / `package.json` | X | plain JS + `importScripts`/script order |
| F-28 | Offscreen document, `downloads` API, cloud sync of settings | X | storage is `local` only |
| F-29 | Source-quality analysis (codec/bitrate/clipping report per job) | X | only loudness measure + decode validate (Gap G-06) |
| F-30 | Code signing; SBOM/attestation of release.json | X | `signed:false`; RC-06 Option B recorded |
| F-31 | Offline installer | X | deliberately FAILs release gate (online-only since Phase 2) |
| F-32 | Non-Windows / non-Brave-Chrome support | X | Windows-only; Brave target, Chrome registered harmlessly |
| F-33 | Accounts, server, telemetry, Sentry | X | local-only by design (`SECURITY.md`) |
| F-34 | Threaded NM dispatch (cancel during preview) | X | sequential dispatch; RC-07 accepted risk |
| F-35 | Human-labelled BPM/key validation corpus | X | 0 labels; campaign docs exist (`evaluations/annotation_campaign/`) |

**Reuse directive for 3.0:** F-01…F-20 are production assets — preserve contracts. F-21/F-22 are the bridge to a browser-side preview tier. F-23/F-24 stay fenced until human evidence exists. F-26…F-35 are the gap list (next document), not a surprise list.
