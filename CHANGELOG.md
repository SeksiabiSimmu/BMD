# Changelog

Brave Music Downloader releases, newest first. This file is the single
authoritative version history; the detailed implementation and publication
record for each release is preserved in git history (see
[`docs/HISTORY.md`](docs/HISTORY.md)).

## 3.1.0 — 2026-12-14

Dashboard redesign release. Protocol v2 and schema v5 are unchanged; the
download pipeline, detectors and installer behavior are unchanged. No files
added to the payload; dependency pins unchanged.

### Added
- Diagnostics summary verdict (Healthy / Attention required / Missing /
  Incompatible / Running check / Unknown) with version, protocol and
  extension-ID rows, per-tool integrity pills, and state-specific next steps.
- Overview health strip (connection verdict, repair action, inline counts)
  and prominent quick download.
- Track-detail drawer subviews: intelligence report grouped by
  loudness/clipping/spectrum/fingerprint/detection, with measured-estimate
  captions for BPM/key.

### Changed
- Token-based design system and seven-destination shell (Overview, Downloads,
  Music Library, Analytics, AI Assistant, Settings, Diagnostics); playlist
  import moved under Downloads as a tab; library rows show artwork/thumbnails
  and current-track marking.
- Metadata Studio grouped into fieldsets with client-side validation,
  unsaved-change warnings, artwork preview, and live rename-template preview
  with invalid-variable explanations.
- Audio Studio explains each operation, input file and backup behavior, and
  enables only the parameters each operation uses.
- Analytics downloads chart is range-honest (weekly aggregation over 31 days,
  range in the heading) with settled empty/unavailable states.
- AI assistant: provider-gated configuration fields, endpoint validation,
  missing-key warning, single-flight chat, explanatory suggestion cards with
  Dismiss, and empty-conversation recovery. Still off by default, key
  write-only.
- Settings grouped as Audio output / Download behavior / Advanced, with
  saved-state feedback and a visible warning when saved settings cannot load.
- Documentation modernization: rewritten user/troubleshooting guides,
  architecture/development UI sections, genuine screenshots, and a
  documentation consistency checker wired into CI.

### Fixed
- Media session minting is single-flight (a 50-track library render issued
  50 redundant `media.session` RPCs; now 1).
- Library search/selection and analytics refreshes are single-flight /
  generation-guarded against stale overwrites; bulk cancel is two-step armed
  with in-flight locking.
- Tool-version probes retry once on cold-start timeout (diagnostics no
  longer reports a healthy yt-dlp broken under load).
- 375px panel overflow, hollow reconnect-reply classification, and
  preview "In queue" badge state filter.

### Known limitations
- The installer remains unsigned; verify downloads against `SHA256SUMS.txt`.
- BPM/key accuracy remains not human-validated (0 human labels).
- Clean-machine Windows installation was not executed for this build (no
  disposable VM available) — no clean-VM claim is made. FFmpeg GPLv3 formal
  legal confirmation has not been recorded; the verbatim-download +
  source-offer posture from 3.0.x carries over.
- Queue-row artwork and Audio Studio A/B audition await backend affordances
  (job→track linkage, media serving for backups).

## 3.0.1 — 2026-12-13

Patch release on 3.0.0. Protocol v2 and database schema v5 are unchanged;
detectors, the download pipeline and installer behaviour are unchanged.

### Fixed
- Helper compatibility: a matching 3.0 helper that negotiated protocol 1
  (caller offered no range) could be reported as "incompatible"; acceptance
  is now judged by the protocol-2 capability the helper advertises, and
  genuinely old helpers are rejected with an actionable repair message.
- Library paging: tracks with no BPM/duration/title value could become
  unreachable when paging sorted by that field; all rows are now reachable
  in every sort order (including non-ASCII titles).
- Audio analysis: a stalled decoder can no longer wedge an analysis or
  waveform job forever — both streaming decode paths enforce their time
  budget, terminate the decoder on expiry, and surface an honest error.
- Player media server: a malformed (non-ASCII) media token now answers the
  designed 404 instead of dropping the connection.
- Native Messaging: well-framed but non-object requests now answer
  `malformed_request` instead of an internal error.
- Release gate: `release_gate.py --run-tests` again covers the full CI
  standard tier (it had drifted behind), and malformed trees report
  NOT READY instead of a traceback.

### Technical
- Documentation consolidation: one authoritative document per subject
  (live guides under `docs/`, research under `evaluations/`, historical
  record preserved in git history — see `docs/HISTORY.md`).

### Known limitations
- BPM/key accuracy remains not human-validated (0 human labels); tags and
  confidence scores are measurements, not probabilities.
- The installer is unsigned; verify downloads against `SHA256SUMS.txt`
  and use `/SELFTEST` before installing.
- Source-quality analysis is a per-track, on-demand library report, not a
  per-download record of the source codec/bitrate at download time.
- No Side Panel in 3.0.x: playback persistence lives in an open dashboard
  tab (the popup mini-player mirrors and controls it).
- AI features require your own provider endpoint/key and are never
  required for core functionality.

## 3.0.0 — 2026-12-13

The complete browser extension: protocol v2 (negotiation, structured
error codes, request-id idempotency, threaded slow lane), schema v5,
integrated music library and player, audio intelligence, Metadata &
Audio Studios, optional AI assistant, DJ recommendations and local
analytics. Production BPM/key detectors unchanged.

### Added
- Music library (FTS search, facets, playlists/smart collections,
  duplicate candidates, consistency checks) on additive schema migrations.
- Integrated player with loopback-token media streaming, waveform/artwork
  caches, queue/repeat/shuffle and cross-surface playback state.
- Audio intelligence: LUFS/true-peak, clipping, silence, spectral
  features, chroma fingerprinting.
- Metadata Studio (batch tags/artwork, filename tools, undo) and Audio
  Studio (normalize/limit/trim/convert/restore with protected originals).
- Optional AI assistant (off by default, confirm-only actions),
  deterministic DJ recommendations, local analytics, queue priority and
  bandwidth presets.

### Changed
- The extension requires a protocol-2 helper (2.7.x helpers report
  incompatible with a setup-repair hint). Version unified across all
  literals.

### Known limitations
- BPM/key detection is not human-validated; see
  [`evaluations/BPM_KEY_AUDIT.md`](evaluations/BPM_KEY_AUDIT.md).
- The installer is unsigned, and no clean-VM installation run had been
  recorded for this release (see `docs/HISTORY.md`).

## 2.7.2 — 2026-12-13

Remediation release on 2.7.1. Detector thresholds and policies unchanged;
BPM/key accuracy remains not human-validated (0 human labels).

### Changed
- MusicBrainz lookup is opt-in (off by default); stored preferences are
  preserved exactly.
- Tool execution is fail-closed: only app-managed or install-recorded
  system binaries run, never whatever PATH resolves.
- Third-party license distribution completed (`THIRD-PARTY-NOTICES.txt`,
  `FFmpeg-SOURCE-OFFER.txt`); the extension archive carries the MIT
  `LICENSE`.

### Fixed
- YouTube Music page button floats in a shadow-DOM host (no longer
  crushes the volume slider); unanswered enqueues time out cleanly.
- Silent tempo/key and update-check failures now leave log lines.
- Broken CI standard-tier PATH fixed (locked FFmpeg invoked by full path).

## 2.7.1 — 2026-12-12

Post-2.7.0 hardening release. Detector thresholds unchanged.

### Changed
- Clean download filenames (no source-id suffix, no overwrites).
- Wider embedded metadata (composer/publisher/ISRC/disc) in WAV, FLAC
  and MP3; embedded failures are recorded on the job.
- Optional, off-by-default experimental browser tempo/key preview in the
  popup (never writes tags).
- Online-only installer: the one setup downloads SHA-256-pinned tools
  during installation; no standalone offline outputs.
- Notify-only update check (opt-in, off by default); transactional job
  and library commits; Job-Object launcher; hung-port recovery.

### Fixed
- Short-track analysis now hears the documented opening stretch (capture
  cap derived from the decode constants).
- MusicBrainz covers now reach the encoder (validated, dropped with a
  warning when unusable); `Unknown artist` is never embedded.
- Download/archive handling, redirect revalidation, junction-safe
  sweeps and payload-boundary validation hardened in both the Python
  and PowerShell paths; CI actions SHA-pinned.

## 2.7.0 — 2026-12-09

Detection you can interrogate, and a release you can reproduce
(reproducible build, pinned tools, CI/security gates).

### Added
- Structured tempo result: competing metrical candidates (double-time,
  half-time, triplet, subdivision), ambiguity label, decomposed
  confidence, signal quality and coverage. Contested readings are named
  as such; rescued low-confidence readings are never tagged.
- Wider tempo range (50–300 BPM) and full-track sampling for long tracks.

### Changed
- Key detection refuses ambiguous/modal harmony instead of guessing.
- Release builds keep only the newest release per output folder.
- Page-button errors show a short reason on the button.
- Stage 5/6 research modules are excluded from the installer payload.
- Licensed under MIT.

## 2.6.1 — 2026-12-09

- Musical key detection redesigned (bass-weighted chroma, two-stage
  acceptance; ambiguous harmony is refused, never guessed).
- Metadata sidecars removed: every tag and artwork now lives inside the
  audio file itself.
- Popup and dashboard share one module (`common.js`/`poller.js`); the
  offline-installer Python-archive defect, junction-boundary deletion
  and several queue/popup reliability issues fixed.

## 2.6.0 — 2026-11-28

- The setup opens an installation manager: it assesses every component
  (Brave, program files, pinned tools, Native Messaging, extension link)
  before offering Install, Repair or Uninstall. Installs are incremental
  (unchanged components reused) and transactional.
- Real-Brave end-to-end testing caught and fixed a legacy-database
  migration defect (leftover 2.0.x `library` table).

## 2.5.0 — 2026-11-28

- Installer rebuilt as one setup program; the release build refuses to
  hand out a tree whose version literals, payload checks or gates fail.

## 2.4.0

- Output formats WAV (24-bit PCM), FLAC (lossless) and MP3 (320 kbps)
  with embedded metadata/artwork; BPM detection added (best-effort).
- Smart installer reuses unchanged pinned components on update.
- `tabs` permission removed; format-aware UI throughout.

## 2.3.0

- Rebuilt feature set on the 2.3 installer base: format-aware enqueue,
  version floors between extension and helper, and the component
  checks later releases refined. (Detailed record in git history.)
