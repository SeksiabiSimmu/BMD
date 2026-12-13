# BMD 3.0 — Master Product & Technical Specification

**Foundation:** the completed audit in this folder (ARCHITECTURE_AUDIT, FEATURE_INVENTORY, GAP_ANALYSIS, DEBT_REGISTER, SECURITY_ASSESSMENT, DEPENDENCY_INVENTORY, TEST_COVERAGE). Every "existing" claim below traces to verified 2.7.2 code. Companion specs: `BMD_3_UI_SPECIFICATION.md` (UX/design system), `BMD_3_API_CONTRACTS.md` (wire contracts), `BMD_3_DATABASE_SPECIFICATION.md` (schema v2), `BMD_3_ACCEPTANCE_CRITERIA.md` (testable criteria), `BMD_3_IMPLEMENTATION_PLAN.md` (order, estimates, risks).

## 1. Product definition

BMD 3.0 is a **comprehensive music-management and intelligence application that lives entirely in the Brave browser extension**: discover/queue, download, organise a local library, play it, understand it (BPM/key/quality), refine its metadata and audio, ask an assistant about it, and see local analytics — in one app, on one machine, with no account and no server.

**Invariant (non-negotiable):** the extension is the only user-facing application. The Python native-messaging host is an internal backend engine (download, transcode, analysis, library, media serving, optional AI calls). No Electron, Tauri, or standalone desktop app. No telemetry; the only egresses are (a) YouTube via yt-dlp on user-queued tracks, (b) MusicBrainz/CAA when the user enables it (off by default), (c) the opt-in update check (off by default), (d) an AI provider **only** when the user configures and enables one (§9.7).

**Target users:** the existing BMD user (Brave on Windows, personal music library on disk) who wants the downloader to become their local music hub without another app.

## 2. Global principles

1. **Extend verified seams, don't replace them.** NM framing/whitelist, single-worker job engine, `analyse_segments` facade, `bmdfs` deletion boundary, SQLite WAL store, transactional installer — all preserved (Audit §Cross-cutting 1).
2. **Extension is truth for preferences, host DB is truth for library/jobs.** Never duplicate the queue into browser storage (existing `bmdBackoff`/`bmdWatchedStates` are resilience metadata, not data).
3. **Refusal over guessing** (carried from the detectors): analysis and the AI assistant abstain/change-nothing when evidence is insufficient; destructive actions always confirm (carried from clear-history/confirm patterns).
4. **Additive contracts.** Protocol evolves v2-additively (`health.protocol: 2`); job payloads and DB schema grow by optional keys/columns with the verified-backup migration (DB spec §7).
5. **Everything local-first.** New features (library, player, analytics) work offline against the local library; network features degrade to labelled unavailable states.
6. **One app, three surfaces.** Popup, Side Panel, and dashboard are views over one service layer and one design system (UI spec §2); no surface-only data models.

## 3. Modules (the 10 required modules)

| ID | Module | One-line job-to-be-done | Primary surface(s) |
|---|---|---|---|
| MOD-01 | Overview dashboard | "What's the state of my music right now?" | Dashboard home; panel summary card |
| MOD-02 | Download manager | "Queue, watch, retry and control downloads/processing jobs" | All three |
| MOD-03 | Music library | "Find and browse everything I've downloaded" | Dashboard + panel |
| MOD-04 | Music player | "Play my library without leaving Brave" | Playback bar (dashboard/panel) |
| MOD-05 | Audio intelligence | "What are this track's tempo, key and quality — and how sure are we?" | Track detail; library facets |
| MOD-06 | Metadata Studio | "Fix tags/artwork/source attribution, safely" | Track detail editor |
| MOD-07 | Audio Studio | "Re-analyse, normalise, trim, convert — safely" | Track/album actions |
| MOD-08 | AI Music Assistant | "Ask about my library; get confirmed actions, not surprises" | Dashboard page + panel sheet |
| MOD-09 | Analytics | "How has my library/download activity evolved?" (local only) | Dashboard page |
| MOD-10 | Settings & diagnostics | "Configure everything; prove the system is healthy" | Dashboard page; popup-lite |

Per-module functional requirements, states, models, tests and acceptance criteria are specified in §8 (summary contracts) and normatively in ACCEPTANCE_CRITERIA (AC-MODnn-*). Cross-cutting NFRs in §10.

## 4. Entry points & information architecture

- **Toolbar popup** (quick capture): current-track card, format/options-lite, connection state, active queue summary, open Side Panel / dashboard actions. It is a *launcher*, not a destination — it never becomes the only place a feature exists.
- **Brave Side Panel** (persistent companion, NEW — Gap G-01): now-playing + playback controls, queue, mini-library search, connection state. Opens on action click (`sidePanel.setPanelBehavior`) and via `Alt+Shift+P`. Requires `sidePanel` permission and `minimum_chrome_version` 110 → **114** (Side Panel API floor); the bump and its older-Brave impact are a recorded decision (Open Q1, audit).
- **Full-page dashboard** (`options_page`, the **primary application**): all 10 modules, full navigation (UI spec §3): Overview · Downloads · Library · Player (playback bar, not a page) · Intelligence (within track detail + facets) · Metadata/Audio Studio (within track detail) · Assistant · Analytics · Settings & Diagnostics. Track detail is a routed view reachable from every surface's track rows.

Navigation is one shared model (`NAV_ITEMS` in the shared core) rendered three ways: popup = shortcut list, panel = compact icon rail + views, dashboard = sidebar. Deep links: `dashboard.html#library?track=<id>`, `#downloads`, `#assistant`, `#settings/diagnostics` — panel/popup links use the same fragments.

## 5. Shared platform (built once, used by all surfaces)

- **Services (extension):** `HostClient` (the only NM caller path, via SW `BMD_RPC`), `QueueService`, `LibraryService`, `PlayerService`, `AssistantService`, `StatsService`, `SettingsService`, `DiagnosticsService`, `NotificationsService`. Services own caching, error mapping (preserving `ambiguous/sent/answered/retryAfterMs` fields, as today), and surface-agnostic state; surfaces only render.
- **State:** host DB via RPC (jobs/library); `chrome.storage.local` for preferences + player session mirror + SW resilience keys; `chrome.storage.onChanged` is the cross-surface sync bus for settings/player state. Polling stays (visibility-gated `poller.js` pattern, 2–2.2 s, SW jobs coalescing + 2.5 s cache) — no unsolicited host push in 3.0 (API spec §6).
- **Components:** one component inventory, dark-first design system (UI spec §§4–6): buttons, inputs, toggles, selects, cards (track/album), tables/lists, progress, tabs, dialogs, toasts, badges, playback bar, search field, context-menu definitions.
- **SW role unchanged:** sole NM owner, sender-gated (`BMD_RPC` from own pages; panel URL explicitly added to the allowlist — never "any extension page"), backoff/replay policy, alarm watch, notifications, badge.

## 6. Framework decision (compare before prescribing)

Existing estate: zero runtime/build deps; vanilla JS + AP-style ordered scripts/`importScripts`; 181 JS tests with a DOM shim; deterministic release zips; Python stdlib + pinned tools (NumPy shipped).

| Option | Fit | Cost/risk |
|---|---|---|
| **A. Vanilla JS (status quo) + JSDoc-strict** | Zero new deps; tests keep working; deterministic build trivially preserved | Contracts enforced only by tests, not the checker — the exact drift class behind TD-03/TD-05 |
| **B. TypeScript strict + esbuild, no UI framework ✅ RECOMMENDED** | Typed RPC/DB contracts shared by all surfaces (kills TD-03/TD-05 class); one bundle per surface/entry (SW, popup, panel, dashboard, content, worker) from single-source modules; test the *shipped bundles* via the existing Node test harness | Adds two pinned dev-only tools (TypeScript, esbuild) to CI/dev deps (hash-pinned per S-03 fix); bundles must remain byte-reproducible in release zips (pin versions, fixed esbuild flags, verify in release gate). Decision gate at Milestone 0 (Plan §3): if the owner rejects toolchain weight → fall back to A with the same module boundaries |
| C. React/Vite (or Vue/Svelte) | Fast UI iteration, component ecosystem | New runtime deps shipped to users; rewrite of 180-test-validated DOM code; largest deterministic-build and SW/content-script integration risk; disproportionate for 3 surfaces + a worker. Rejected for 3.0 |

**Decision:** **B, gated at M0.** No UI framework; components are typed factory functions/events over the existing DOM-shim-testable style. Python stays stdlib + pinned NumPy (TD-11 comment fix); no new shipped Python deps.

## 7. Architecture

### 7.1 Extension modules (logical; bundles per §6-B)

`core/` (link rules, settings catalog, RPC types, formatters) · `services/` (§5) · `components/` (design-system inventory) · `surfaces/` (popup, panel, dashboard views) · `content/` (YouTube button) · `audio/` (existing portable core + worker, single-sourced) · `player/` (PlayerService + `<audio>` owner logic). SW (`background`) imports core+services-client only.

### 7.2 Python services (host-internal; existing modules preserved)

`native_host` (framing, dispatch — threaded/priority in 3.0, G-03) · `helper` engine (job kinds, §7.5) · `store` (SQLite domains, DB spec) · `audio_core` (decode/analyse/encode/embed — unchanged seams) · `music_metadata` (unchanged) · `bmdfs` (unchanged + safe-replace addition, DB/API specs) · **new:** `library_service` (reconcile/scan, search, stats queries), `media_server` (loopback player streaming, §7.6), `ai_service` (provider abstraction, §7.7), `quality` (report capture during existing passes — functions in `helper`/`audio_core`, no new shipped dep). Research modules stay `RESEARCH_ONLY`-excluded.

### 7.3 Native Messaging protocol

Unchanged framing/1 MiB cap/error taxonomy; existing 10 methods preserved verbatim; new domain methods added (API spec §3): `library.search`, `library.get`, `library.list`, `library.played`, `library.facets`, `tracks.update_metadata`, `tracks.refresh_artwork`, `audio.reanalyse`, `audio.process`, `quality.report`, `stats.overview`, `media.session`, `assistant.status`, `assistant.configure`, `assistant.chat`, `assistant.suggest`. `health` gains `protocol: 2` and feature flags; SW performs host-version gating as today (popup's 2.3-floor precedent → 3.0 requires protocol ≥2 for library/player features, download features degrade gracefully at protocol 1). Whitelist parity JS↔Python remains test-enforced.

### 7.4 SQLite data domains (detail: DB spec)

`jobs` (extended: `kind` in payload) · `tracks` (supersedes `library`: full tag/quality/playback columns + FTS5) · `play_events` (append-only listening history) · quality stored on `tracks` + `quality_reports` history · `assistant_conversations`/`assistant_messages` (local chat history, prunable). Single-writer: the host process only. `user_version 1 → 2` via the existing verified-backup migration pattern.

### 7.5 Background job handling

One worker, job `kind ∈ {download (existing), retag, reanalyse, process}` serialised through the same queue/cancel/watchdog machinery. `cancel`/`retry`/`clear` semantics preserved (clear = finished download jobs; retag/process jobs are clearable the same way). Long operations (convert/encode) reuse the existing subprocess timeouts/watchdog. Progress payloads unchanged in shape (`stage`, `percent`, `message` + kind-specific stages).

### 7.6 Audio processing & playback

- **Processing:** existing decode→analyse→encode→embed pipeline; Audio Studio reuses it against library files with temp-file + validate + atomic-replace commit (never in-place mutation; hardlink backup until commit verifies, API spec §5).
- **Playback (new):** host `media_server` — loopback-only HTTP on an ephemeral port, per-boot 256-bit token, `Range` support, serves **only** paths present in `tracks` (resolved strictly inside OUTPUT), `CORS` limited to the pinned extension origin, no directory listing. Extension `PlayerService` owns the `<audio>` element; the surface that started playback is the *owner*; other surfaces mirror/control via runtime broadcast (UI spec §7). The File System Access API alternative is rejected (per-file pickers, Chrome-only, no library-scale access).

### 7.7 AI provider abstraction (host-internal)

`ai_service` exposes one internal interface (`status/configure/chat/suggest`) over pluggable providers: `disabled` (default), `openai-compatible` (user-configured HTTPS endpoint + key), `ollama` (user-configured local endpoint, default `http://127.0.0.1:11434`). Rules (normative in API spec §8): opt-in + first-use egress disclosure; context minimisation (only user-attached/current-view data, capped); keys write-only via NM, stored host-side, never echoed, log-scrubbed; 30 s timeout, 1 concurrent request; assistant output is *untrusted* — it may render confirmation cards (enqueue/retag suggestions) and can never execute actions itself; chat history stored locally and deletable.

### 7.8 Event synchronisation

Poll-based (existing, proven): surfaces poll via SW (jobs cache 2.5 s/8 shapes); settings/player state syncs via `storage.onChanged`; playback control via ephemeral `BMD_PLAYER` runtime messages relayed by the SW. No host-initiated frames in 3.0.

## 8. Module specifications (summary; normative detail in ACCEPTANCE_CRITERIA)

### MOD-01 Overview dashboard
*Stories:* see connection/library/queue health at a glance; jump to any module in one click. *FR:* stat cards (library tracks, active/done/error counts, disk free — all from existing `diagnostics`/`jobs`/`library` data), recent-downloads list (6), recent-activity feed, quick actions (queue current, open panel), update banner when enabled+available. *States:* loading skeleton → data; disconnected banner with diagnostics link; empty-library onboarding card. *Perf:* first paint ≤1 s after host answers; no polling faster than existing 2.2 s. *Tests:* dashboard suite extensions (stat rendering, empty states, banner gating).

### MOD-02 Download manager
*Stories:* queue single tracks/playlists (existing flows); watch progress; cancel/retry/clear (existing); see retag/reanalyse/process jobs identically. *FR:* queue table w/ state filter + keyset paging (existing), per-kind stage labels, error expansion (`last_error`, `metadata_error`, `analysis_error`), two-step clear-confirm (existing). *Data:* `jobs` (+`kind`). *Perf:* cancel latency ≤1 s even during preview (G-03 threaded dispatch). *Security:* SW sender gates; mutating-call ambiguous-outcome handling preserved.

### MOD-03 Music library
*Stories:* browse/search/filter my downloaded music by artist/album/format/key/BPM; open track detail. *FR:* `library.search` (FTS5 + filters + sort + keyset paging), facets (`library.facets`: artists/albums/formats keys counts), album grouping view (derived, DB spec §4), track rows/cards (UI spec §8), missing-file handling (track exists, file gone → badge + remove-from-library action), reconcile-on-start (existing behaviour extended to tag columns). *States:* empty library, no-results-vs-no-library distinction, stale-index banner when reconcile finds drift. *Perf:* search p95 ≤150 ms at 10k tracks (local SQLite). *Tests:* store/search suites; FTS injection-safety (parameterised queries only).

### MOD-04 Music player
*Stories:* play any library track/album/queue without leaving Brave; control from panel or dashboard. *FR:* playback bar (UI spec §7): play/pause, next/prev, seek, volume, queue context (album/playlist/search results), repeat/shuffle (session-level), `library.played` recording (≥30 s or ended), media-session stream via `media.session`. *States:* buffering, stream-error (file missing/token expired → auto re-session once → error toast), owner-closed (playback stops, state clears — documented limitation). *Security:* media server per §7.6. *Perf:* seek ≤500 ms local. *Non-goal:* cross-device sync, gapless, ReplayGain playback normalisation (candidate post-3.0).

### MOD-05 Audio intelligence
*Stories:* understand each track's BPM/key/quality and trust level; filter library by them. *FR:* track-detail panel rendering existing structured results (primary BPM, alt/contested labels, ambiguity, confidence_detail as *score*, signal quality/coverage) + new quality report (§8 MOD-05 data: source codec/bitrate, duration, LUFS/TP measured, decode coverage, clipping hint); library facets by key/camelot/BPM-range; re-analyse action (MOD-07). *Rules:* rescued BPM never tagged (existing), confidence never rendered as probability (existing honesty rule), HPCP refusal shown as "key: not confident" not a guess. *Tests:* detection suites unchanged; quality-capture unit tests vs golden fixtures.

### MOD-06 Metadata Studio
*Stories:* correct title/artist/album/artwork/BPM/key on a downloaded file, with diff preview, without re-downloading. *FR:* editor over `tracks` tag columns; artwork replace (file/URL — HTTPS only, existing fetch hygiene) or remove; MusicBrainz re-match (existing gates); **apply** = `tracks.update_metadata` job (kind=retag): ffmpeg stream-copy re-tag (FLAC/MP3) or WAV ID3 re-injection (existing embed path), temp→validate→atomic replace; **discard** leaves file+DB untouched. History: previous tag set kept in `quality_reports`-style audit row (`metadata_history`, DB spec) enabling one-click revert-to-previous (re-tag again). *Security:* edits validated host-side (lengths, enums); no path input ever — track_id only.

### MOD-07 Audio Studio
*Stories:* fix the audio itself: trim leading silence, apply loudness normalisation, convert format, re-analyse — on library files, reversibly. *FR:* actions `audio.process` {op: trim|normalise|convert, params} and `audio.reanalyse` as jobs (kind=process/reanalyse) reusing existing filters/encoders; pre-flight summary (estimated output format/size class, loudness before/after when measured); destructive-apply confirmation; original preserved until commit verifies (hardlink backup, then released); converted copy = new track row (new file), in-place ops = same track row updated. *Rules:* no in-place mutation; failure leaves original byte-identical (tested). *Perf:* reuse existing timeouts (encode 1200 s watchdog-safe).

### MOD-08 AI Music Assistant
*Stories:* "find me upbeat tracks in D minor", "why is this track's key uncertain?", "suggest tags for these untagged files" — with every action confirmed by me. *FR:* chat surface (dashboard page + panel sheet); context attach = current track / current library view (capped, shown to user before send); answers may include **action cards** (`enqueue` suggestion with track/url, `retag` suggestion with field diffs, `reanalyse` suggestion) — rendered inert until clicked; `assistant.suggest` proactive suggestions on track detail (opt-in, same gates). *States:* disabled (configure CTA), provider-error (labelled, no fabricated answer), offline. *Security/NFR:* §7.7 rules normative; assistant never receives API keys, file paths, or whole-library dumps; all egress categories disclosed at configure time. *Tests:* provider-stub unit tests (fake provider server), contract tests (no auto-execute path exists in code), key-non-echo test.

### MOD-09 Analytics
*Stories:* see my download/library/playback trends locally. *FR:* range selector (7/30/90d/all); `stats.overview` returns downloads-by-day (+done/error/cancelled), format mix, library growth, plays-by-day/top-tracks, BPM/key distribution histograms; charts are own SVG components (no chart lib). *Privacy:* computed host-side from local tables; nothing leaves the machine (assistant may *describe* stats only if user attaches them). *Perf:* overview ≤300 ms at caps (5000 jobs) via indexed aggregates/rollups.

### MOD-10 Settings & diagnostics
*Stories:* configure downloads/assistant/player/appearance in one place; export a support bundle. *FR:* existing option catalog preserved (`metadata, normalize, musicbrainz, artwork, organize, trim_start, format, notifications, checkForUpdates` + `browserPreview`) extended with: playback (volume persistence), assistant provider config (MOD-08), dashboard density/theme (dark-first; light follows system — UI spec §4), diagnostics page (existing tool cards + deep check + **export bundle**: diagnosis.json + redacted log tail + versions, generated host-side, downloaded via extension page anchor). Settings save/revert semantics preserved (existing Phase-5 behaviour). *Security:* secrets write-only (§7.7); bundle redacts URLs/paths beyond install root same as logs do today.

## 9. Cross-cutting requirements

### 9.1 Permissions
Manifest additions are minimal and exact-set-pinned: `+sidePanel`; no `tabs`, `downloads`, `scripting`, `cookies`, or all-sites. Host permissions unchanged (5 YouTube hosts). Media playback needs no new browser permission (loopback fetch from extension page to `127.0.0.1` — verify in M1 spike; fallback: `http://127.0.0.1/*` host permission, recorded as a decision). Installer/registry model unchanged.

### 9.2 Performance budgets (acceptance-tested, TEST plan)
Panel open → interactive ≤300 ms (cached) / ≤1 s (cold SW); dashboard first content ≤1 s after host answer; library search p95 ≤150 ms @10k tracks; stats overview ≤300 ms; playback seek ≤500 ms; host dispatch cancel ≤1 s during preview; SW memory: reuse jobs-cache caps (8 shapes). Polling overhead unchanged (visibility-gated, non-overlapping).

### 9.3 Security (normative summary — SECURITY_ASSESSMENT carries forward)
Preserve: SW sender gates (+panel URL), whitelist parity, bmdfs boundary, fail-closed pinned tools, header-first frame caps, URL scrubbing, HKCU-only install. New: media-server token/origin rules (§7.6), AI key handling (§7.7), parameterised SQL only, no path inputs in any new method (track_id/job_id hex only — existing `JOB_ID` discipline extended).

### 9.4 Compatibility & migration
Runs against schema v1 DBs via migration (DB spec §7); protocol-1 hosts degrade to download-only features; existing settings keys carry over verbatim; installer upgrade path (smart-reuse) unchanged; extension ID unchanged (`lliokngbogd…`) so NM registration survives upgrade.

## 10. Risks (summary — full register in IMPLEMENTATION_PLAN §6)

Side Panel floor bump loses older-Brave users (decide M0) · media-server loopback surface (mitigated §7.6, spike M1) · TS/esbuild reproducibility (gated M0, release-gate check) · AI provider egress expectations (opt-in/disclosure, §7.7) · library reconcile cost on huge folders (indexed, incremental) · RC-01/RC-05 release evidence still owed from 2.7.2 · local fast-tier golden failure must be resolved before freeze.

## 11. Out of scope for 3.0

Multiple workers/concurrency; cloud sync of library/queue; ReplayGain/gapless playback; non-YouTube sources; non-Windows hosts; research-module promotion (beat tracker/timbre/pooled-HPCP) absent human-labelled evidence (Gap G-07); signed installers unless the M0 decision flips RC-06.
