# BMD 3.0 — Architecture Audit (existing system, evidence-based)

**Repo:** `BMD-main-final` · **Tree version:** 2.7.2 (`VERSION`, tag `v2.7.2` → `2dbf1f0`, 2026-12-13) · **Remote:** `github.com/SeksiabiSimmu/BMD`
**Status of this document:** read-only audit. No production code was modified, installed, or released.
**Method:** filesystem/git inventory, direct reads of `ARCHITECTURE.md`/`SECURITY.md`/manifest/lockfiles/CI, four parallel subsystem audits (extension, native host/queue/DB, audio pipeline, installer/supply-chain), test-count and grep verification. Tooling notes: the Serena MCP server **failed to connect** this session (`ERA_NEGOTIATION_FAILED`); the on-disk `.serena/` project cache (python/typescript/csharp/powershell/cpp symbol pickles) was inspected instead and semantic navigation was approximated by targeted reads/greps — a Serena-live pass remains a follow-up. Sentry MCP was not applicable (no server, no telemetry — see §21) and Playwright MCP was not run against a live browser; browser evidence comes from the repo's own Playwright suites and Phase 19–22 harnesses. Chrome MV3 platform facts (Side Panel, SW idle kill, `connectNative`) were verified via Context7 (`/websites/developer_chrome_extensions`).

**Evidence key:** ✅ verified by test/code read · ⚠️ implemented but untested/partially tested · 🧪 experimental, not in production path · ❌ absent.

---

## 0. System in one paragraph

Windows-only, per-user, Manifest V3 extension + Python native-messaging helper on the same PC. `app/extension/background.js` (service worker) is the **only** code allowed to talk to the helper; a C# byte-forwarder (`app/bridge/NativeLauncher.cs`, Job Object) sits between browser and Python; `app/helper/native_host.py` verifies a 10-method whitelist and dispatches to a single-threaded download engine (`helper.py`) backed by SQLite (`store.py`). Downloads run yt-dlp → optional silence-trim → MusicBrainz (opt-in) → loudnorm → BPM/key analysis → FFmpeg encode → atomic commit with embedded tags/artwork, formats WAV/FLAC/MP3 defined once in `audio_core.FORMATS` (`audio_core.py:38`). A Zig-built C setup launcher verifies a `BMDPKG` payload container, extracts `Setup.ps1`+`Application.zip`, and delegates all risky work to a transactional Python installer engine. No server, account, or telemetry except an off-by-default GitHub update check (`helper.py` `check_for_update`).

---

## 1–23. Subsystem findings

### 1. Manifest V3 extension ✅
`app/extension/manifest.json` (60 lines): MV3, `minimum_chrome_version:110`, permissions exactly `storage, contextMenus, notifications, alarms, nativeMessaging`; host permissions = five YouTube hosts; SW `background.js`; one content script; `action.default_popup=popup.html`; `options_page=dashboard.html`; command `Alt+Shift+M`; pinned `key` fixing extension ID `lliokngbogdlnnjffdfgdjabpmjpobab` (`extension_id.txt` must match — enforced by `scripts/build_release.py check_identity`). **No `side_panel`, no `web_accessible_resources`, no `offscreen`, no `downloads`/`scripting`/`tabs`.** `scripts/check_extension.py` pins the exact permission/host sets but does not check commands semantically, `importScripts`, audio files, JS syntax, or CSP (see Debt TD-08).

### 2. Popup / dashboard / Side Panel ✅ / ❌
Popup (`popup.js` 392 lines): Track/Playlist/Queue tabs, settings, connection check, 2 s polling, two-step clear-confirm. Dashboard (`dashboard.js` 390 lines, options page): 5 pages (Overview, Queue with keyset paging, Playlist import, Audio settings, Diagnostics), 2.2 s polling, opt-in update check. Shared `common.js` (278) + `poller.js` (20, visibility-aware, no-overlap). **Side Panel: absent** — zero `sidePanel` hits anywhere; the two surfaces that exist are popup + options page. For 3.0 this is the single largest UI gap (see Proposed §2).

### 3. Background service worker ✅ (deepest-tested JS)
`background.js` 444 lines. Sole NM owner via `chrome.runtime.connectNative('com.bravemusic.downloader')`; id-correlated request map; per-request 20 s keep-alive (`getPlatformInfo`) against the ~30 s idle kill; timeouts 20 s / 140 s preview / 45 s diagnostics; failed-connect backoff ladder `[0,1,2,5,15,30]s` persisted in `storage.local:bmdBackoff`; read-only = 1 replay, mutating = idempotence-justified replay with `ambiguous` outcome reporting (never blind-replay after send); `jobs` coalescing + 2.5 s/8-shape cache; 1-min alarm queue-watch with notifications + badge (`99+` cap); context menus, keyboard command. Sender gates: `BMD_RPC` only from own popup/dashboard URLs, `BMD_ENQUEUE_CURRENT` only from YouTube tabs (`background.js:43-49,428-440`). 35 JS tests. Weaknesses: per-request keep-alive intervals (N requests ⇒ N intervals); head-of-line blocking lives in the host, not the SW (§11).

### 4. Content scripts & permissions ✅
`content.js` 242 lines: light-DOM "↓ Save" button on watch/Shorts; **shadow-DOM floating host** on YouTube Music (fix `c985435` — previous in-bar placement crushed the volume slider 100→32 px). SPA-aware (`yt-navigate-finish`, MutationObserver + 280 ms debounce + 2.5 s backstop), 120 s send race, orphaned-after-reload detection. No `tabs` permission by design (only active-tab url/title read, `popup.js:309-310`). `youtu.be` is in host permissions but not content-script matches (redirects make this moot). Duplicated URL-validity check vs `common.js videoUrl()` — intentional isolation, minor drift risk (TD-09).

### 5. JS/TS modules ✅ / ❌ TypeScript
All shipped extension JS is plain JS with JSDoc-style contracts; **no TypeScript, no bundler, no `package.json`** anywhere in `app/`. Shared code via `importScripts('common.js')` in the SW and ordered `<script>` tags in pages; test copies of the audio modules live in `tests/js/` (currently byte-identical, drift guarded only by a Python SHA test `test_phase21.py:51-58`). Contracts that TS would normally enforce are instead pinned by tests (method-whitelist parity `test_quality_gates.py:55-72`, worker contract v3).

### 6. Python native host ✅
`native_host.py` 380 lines: length-prefixed JSON framing (4-byte LE + UTF-8, 1 MiB cap enforced from header), `BadMessage` (recoverable) vs `ProtocolError` (fatal), singleton file lock with 14 s poll-wait (fits the SW's 20 s timeout), installer-busy pre-check (exit 3, 4 h window), 15 s-throttled contact marker, stdout = frames only. Main thread dispatches **sequentially** — one slow method (e.g. `preview`, up to 120 s) blocks `cancel` behind it (RC-07, accepted risk; see §11).

### 7. Native Messaging protocol ✅
Request `{id:int, method, params}` → `{id, ok:true, data}` / `{id, ok:false, error≤400 chars}`. `METHODS` (native_host.py:31): `health, diagnostics, jobs, status, preview, enqueue, cancel, retry, clear, updatecheck` — token-for-token parity with the SW whitelist is test-pinned. `status` is whitelisted but has **no caller** in popup/dashboard/common (dead surface, TD-03). Bridge (`NativeLauncher.cs`) does zero JSON parsing: 64 KiB chunk forwarding, flush-per-chunk, `KILL_ON_JOB_CLOSE` Job Object (best-effort — failure logs and continues), env scrub (`PYTHON*` stripped, `PYTHONUTF8=1`, tools-first PATH), `host-paths.txt` indirection. **Job-Object kill semantics have no runtime test** (only source-text assertions) — TD-01.

### 8. Download engine ✅
`helper.py` 1690 lines, single worker thread (`wav-native-worker`): claim → prepare → yt-dlp download (progress streamed, ≥1 s store throttle, `--retries 3`, 1200 s timeout, `--continue` resume) → cached-download replay (SHA-verified marker) → trim → metadata → loudnorm → analyse → encode → validate → atomic commit. Transient failures retry ×3 with 5/15 s delays; permanent-classified failures (private/removed/404/low-disk/…) fail fast. Watchdog (60 s tick, kills only jobs silent >1250 s). Crash recovery requeues `running` jobs. Cancellation is three-layer (DB state + in-memory Event + subprocess `taskkill /T /F`).

### 9. yt-dlp integration ✅
Pinned exe 2026.11.23 (`tools.lock.json`), invoked `--ignore-config --no-playlist --no-overwrites --continue -f bestaudio/best --write-info-json`, URL after `--`, `--ffmpeg-location` pointed at the app tools dir. Fail-closed tool resolution: app-managed or installer-recorded system path, SHA-256 verified against the install manifest, **never bare PATH** (since 2.7.2); `.bat` shims test-only. Deno 2.9.8 pinned as the JS-challenge solver (degraded-tier in diagnostics, excluded from `requirements_ok`). Fragility is inherent: YouTube changes break extraction until a new setup refreshes pins (documented, `SECURITY.md`).

### 10. FFmpeg integration ✅
Pinned Gyan essentials 9.1 (ffmpeg+ffprobe). One encode pass per format (`audio_core.encode_command:161`): WAV `pcm_s24le`/RF64, FLAC level 5, MP3 `libmp3lame 320k`; `-map_metadata -1` then canonical tag set; two-pass linear loudnorm (−16 LUFS/−1.5 dBTP/LRA 11) with single-pass fallback on unparseable measurement; leading-silence trim as a *separate pre-pass* (deliberately before loudness to avoid combined-filter bugs). Decode-for-analysis: mono 8 kHz `f32le`, ≤150 s → one 120 s stretch, longer → 3–4×30 s windows.

### 11. Queue & cancellation ✅ (one accepted wart)
`Store.enqueue`: dedup order = in-batch → library `existing` → active `duplicate`; caps 200 items/enqueue, 5000 history rows (checked pre-dedup). Keyset cursor paging over `(rank, ord, id)`. `cancel` kills the live subprocess; `retry` resets attempts and refuses if output exists. **RC-07:** because dispatch is sequential on the NM pipe, a cancel issued during a long `preview`/`diagnostics` waits (measured 1.625 s behind 1.39 s diagnostics; worst case ~120 s behind a hung preview). Acknowledged as accepted risk at 2.7.2 publication; threaded dispatch is the named future fix — carried into 3.0 as a P0 design item, not a surprise.

### 12. SQLite schema & migrations ✅
`store.py` 544 lines, `SCHEMA_VERSION=1`, WAL + `synchronous=FULL` + `busy_timeout=10000`, single connection behind an `RLock`. Tables: `jobs(id, video_id, state, created, updated, payload JSON, rank, ord)` + `library(video_id, path, size, added)`; indexes `jobs_page/jobs_state_ord/jobs_video`. Migration v0→v1: verified `conn.backup()` to `.bak` (quick_check must pass or migration refuses to touch the only copy) inside one `BEGIN IMMEDIATE` transaction. Corruption → quarantine-by-rename (bytes preserved, never deleted) + fresh DB; unreadable per-row payloads → visible error placeholders, never poison startup. `MAX_HISTORY` cap has no boundary test found (TD-06).

### 13. Metadata & artwork ✅
Canonical tag set from yt-dlp info + optional MusicBrainz enrichment (conservative gates: title ≥0.90, artist ≥0.80, confidence ≥0.85, tie <0.03 → unmatched; HTTPS-only, 30-day cache, off by default). Per-format embedding verified by ffprobe/mutagen read-back (`test_metadata_embed.py`): WAV = RIFF INFO + injected ID3 chunk (some DAWs ignore it — FLAC is most portable), FLAC = Vorbis + picture block, MP3 = ID3v2.4. Artwork: CAA front-cover first, YouTube thumbnail fallback, unusable covers probed and dropped (never fails the job). Source URL embedded as comment (query-stripped) and used to recover library IDs after DB loss. WAV embed failure → `metadata_error` on the job, audio preserved; recovery = delete + re-queue (no partial rewrites).

### 14. Audio conversion & normalization ✅
As §10. Loudness is measured on the *trimmed* source; linear two-pass when measurement parses. No true-peak safety beyond −1.5 dBTP target; no per-format loudness presets; no RMS/dialogue modes. Adequate for 2.7.x; 3.0 should expose measured-vs-applied values in job detail (currently only in logs).

### 15. BPM & key detection ✅ production / 🧪 experiments
Production (`audio_core.py`): tempogram BPM (Goertzel 0.5 BPM grid 50–300, swing/double-time/subdivision/subharmonic arbitrations, E1 prior-swap integrated at `:390`), HPCP+EDMA key primary with Goertzel/KK fallback, refusal-over-guess gates (tonic margin 0.05, mode gap 0.015, fit ≥0.45), rescued BPM never tagged. Measured (human-adjacent): HPCP+EDMA key exact 43.0%/precision 57.6%/coverage 74.7% vs KK 21.8%/48.1%/45.4% on holdout-284; **0 human-labelled tracks exist** (`evaluations/stage9…json: pending_human_annotations`) — accuracy claims are synthetic/GiantSteps-derived, confidence is an uncalibrated score. Experiments (`beat_tracker.py`, `timbre.py`, `key_experiment.py`, `bpm_experiment.py`): **excluded from payload** (`RESEARCH_ONLY`, `build_release.py:59`), never imported by production; Stage 5/6 measured and rejected ("neither beats production").

### 16. Audio quality analysis ⚠️
There is loudness measurement and decode validation (`validate_wav` codec/duration/truncation gate), but **no source-quality analysis** (no bitrate/codec provenance surface in job payload, no clipping/true-peak report, no "why does this sound worse" diagnostics). `analysis_error` records detector failure only. This is a genuine feature gap for a "Complete Browser Extension" 3.0 (Gap G-06).

### 17. C/Zig components ✅
Setup launcher: `setup_launcher.c` 641 + `launcher_core.c` 516 + header 108, freestanding `-nostdlib`, Zig 0.14.1 exact-pinned, hand-rolled SHA-256, `BMDPKG` container mirror of `payload_container.py` (byte-compat test-pinned). Args `/S,/CONSOLE,/GUI,/UNINSTALL,/REPAIR,/DIAGNOSE,/MANAGE,/SELFTEST,/EXTRACT=` etc. The C# bridge (§7) is compiled at install time by `csc.exe`. Native C tests exist (`test_launcher_native.py`, Wine lane) for the *installer* launcher — not for the bridge.

### 18. Installer & uninstaller ✅ (engine) / ⚠️ evidence
Chain: `Setup.exe` → verify/extract bootstrap → in-box PowerShell (`Setup.ps1` 1576 lines, UI/provisioning only) → `installer_core.py` 2263 lines (all risky logic: staged transactional install with journal `staging→swapping→swapped→registered→committed`, registry journaling with allowlist+shape validation, rollback, smart-update component reuse, live NM round-trip gate). Install/Repair share one path (repair = reinstall what's broken); uninstall removes only manifest-owned entries, keeps music/settings/history unless typed `DELETE HISTORY`. Exit codes 0–12 shared across all three layers. **RC-01: clean-VM real-installer validation was never executed** — publication of 2.7.2 proceeded under recorded owner override; execution remains owed. In-tree `dist/` is the stale 2.7.1 set and must never ship as 2.7.2.

### 19. Dependency management ✅ (one soft spot)
Full inventory in DEPENDENCY_INVENTORY.md. Summary: shipped tools SHA-256-pinned with publisher-evidence cross-checks (Python via Sigstore/Rekor, others via publisher checksums); CI actions SHA-pinned; Zig/Gitleaks binary hashes pinned inline. Soft spot: `requirements-dev.txt` pins versions but **no hashes** — pip transitives resolve unhashed in CI; pip-audit is advisory-only; Playwright browser fetched unhashed. Sigstore verifier at lock-refresh time is itself unpinned.

### 20. Diagnostics & logging ✅
Helper: rotating file log (512 KiB×3), URL-query scrubbing on every sink, generic client errors with full tracebacks server-side only. `diagnostics` method: tool versions/hashes (deep), DB info, disk/cache, install manifest; 30 s cache (deep supersets shallow). Installer `diagnose`/`manage-status` produce `diagnosis.txt/json`. Extension surfaces connection state, backoff, and (dashboard) tool cards. DLL: no structured/JSON logging, no log export bundle, no Sentry (deliberate — local-only product).

### 21. Security & privacy ✅ (see SECURITY_ASSESSMENT.md)
No server/account/telemetry; MusicBrainz off by default (2.7.2) and is the only metadata egress besides YouTube itself; update check off by default. Minimal MV3 permissions, pinned extension ID gating NM registration (browser-enforced `allowed_origins`), SW sender checks, host whitelist + typed param validation, `bmdfs` deletion boundary (never follows links/junctions, `commit_new_file` never overwrites), hash-before-rename downloads, 1 MiB frame cap from header, recursive-JSON DoS guard. Installers **unsigned by recorded owner decision (RC-06 Option B)**; FFmpeg GPLv3 legal confirmation outstanding (RC-05, owner override). No `TODO/FIXME` debt markers in shipped extension code.

### 22. Tests & CI ✅ (see TEST_COVERAGE_ASSESSMENT.md)
642 Python `def test` methods + 36 test modules, 181 JS tests across 9 suites, PowerShell harness, native launcher tests, golden audio fixtures (64 cases + 18 MB wav corpus). CI tiers: fast (26 pure modules + Ruff blocking) and standard (ffmpeg integration + JS + extension gate) on every push/PR in parallel; full (browser E2E + PS harness + launcher + release builds) on main-push/dispatch only; security job independent (blocking Gitleaks). Local spot-checks this audit: `test_quality_gates + test_paths_overrides` = 10/10 OK (0.9 s); full fast tier (226 tests, local uv Python 3.12.16 ≠ pinned 3.12.10) = **FAILED (failures=1, skipped=6)** on a golden-document assertion (`key-ext-ambiguous-C-Am`) — environment-suspect but unproven; must be resolved in the pinned environment before freeze (see TEST_COVERAGE_ASSESSMENT.md).

### 23. Documentation & release engineering ✅/⚠️
`ARCHITECTURE.md` is accurate and current (verified against code during this audit); `BPM_KEY_AUDIT.md` (108 KB) preserves measurement history honestly. Release: deterministic builds (fixed zip timestamps, forced `SOURCE_DATE_EPOCH`, exact Zig), `release_gate.py` artifact allowlist (Setup.exe + extension zip + sums + release.json; **any offline installer = FAIL**), `signed:false` hard-coded, version-literal coupling enforced across 10+ files by `build_release.check_versions`. Residuals: RC-01 clean-VM evidence owed, RC-05 legal particulars owed, public-repo final pass owed per Phase 7 report.

---

## Cross-cutting conclusions

1. **The 2.7.x seams are unusually clean for a 3.0 base**: pure detectors behind `analyse_segments`, injectable `job_command` decode, byte-compatible NM contract, payload-container symmetry Python↔C, single-source `common.js`/`bmdfs.py`/`FORMATS`. 3.0 should *extend* these seams, not replace the product (§Proposed).
2. **Verified vs assumed:** queue/DB/NM/installer/bmdfs paths are test-backed to an uncommon depth. Browser-preview audio flow, Job-Object kill, real-Brave SW-idle behaviour, clean-VM install, and all human accuracy claims are **implemented-but-unverified or explicitly unmeasured** — the audit tracks below keep those labels attached.
3. **Experimental estate is well-fenced** (`RESEARCH_ONLY` exclusion + frozen-oracle status for `bpm_experiment.py`); nothing experimental silently ships except the flag-gated, popup-only browser preview.
4. **No Electron/Tauri/standalone-app pressure exists in the code** — every boundary already assumes "extension is the product, Python host is an internal engine". Proposed architecture preserves exactly that.

*Companion documents: EXISTING_FEATURE_INVENTORY · FEATURE_GAP_ANALYSIS · TECHNICAL_DEBT_REGISTER · SECURITY_ASSESSMENT · DEPENDENCY_INVENTORY · TEST_COVERAGE_ASSESSMENT · PROPOSED_ARCHITECTURE (all in this folder).*
