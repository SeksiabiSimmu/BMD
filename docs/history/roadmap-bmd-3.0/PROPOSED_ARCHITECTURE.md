# BMD 3.0 — Proposed Architecture (Complete Browser Extension)

**Invariant (from the brief):** the extension is the only user-facing application. The Python native host remains an internal local processing engine. No Electron, Tauri, or standalone desktop app. This proposal extends the verified 2.7.x seams; it does not replace the product (see ARCHITECTURE_AUDIT.md cross-cutting conclusions).

## 1. Boundaries

```
┌─ Browser (Brave target, Chrome-compatible) ─────────────────────────┐
│ Content script (isolated world, YouTube only)                        │
│   └─ BMD_ENQUEUE_CURRENT ─┐                                          │
│ Popup ─┐                  │                                          │
│ Dashboard (options) ──────┼─► Service Worker (sole NM client)        │
│ Side Panel (NEW, G-01) ───┘      │  sender-gated RPC, backoff,       │
│                                  │  jobs coalescing, alarm watch     │
└──────────────────────────────────┼───────────────────────────────────┘
                          connectNative('com.bravemusic.downloader')
                                   │ 4-byte LE + JSON, ≤1 MiB
┌─ Bridge: NativeLauncher.exe (C#, Job Object, byte forwarder) ───────┐
│ Python host: native_host.py (10-method whitelist, threaded dispatch │
│   in 3.0 — G-03) → helper.py single worker → yt-dlp/FFmpeg/Deno      │
│   store.py SQLite (sole DB owner) · bmdfs (sole deleter)             │
└──────────────────────────────────────────────────────────────────────┘
Installer (offline user action, not a runtime): Zig C launcher →
  Setup.ps1 (UI/provisioning) → installer_core.py (transactional)
```

## 2. Extension tier (user-facing)

- **Surfaces:** Side Panel (new primary surface: current-track card, queue-lite, format/settings-lite, connection state) + popup (quick actions, deprecates to launcher) + dashboard/options (full queue, playlist import, settings, diagnostics). All three are thin views over the same SW RPC (`BMD_RPC`); no surface talks to the host directly.
- **Service Worker:** sole NM owner (unchanged). Sender gate extended explicitly to the panel URL. Keep verified machinery: id-correlated requests, persisted backoff, ambiguous-outcome reporting, jobs coalescing/cache, 20 s in-flight keep-alive (shared interval, TD-10). Add: panel-open triggers `health` re-check (cheap, SW already wakes).
- **Content script:** unchanged placement strategy (shadow host on Music, light DOM elsewhere). No new host permissions; `sidePanel` permission added atomically with manifest+checker+release-gate updates (TD-08). Raise `minimum_chrome_version` only as far as Side Panel requires (114+) and document the Brave-support implication.
- **Module system:** move to single-source modules (shipped paths imported by tests; TD-05). TypeScript adopted incrementally for SW/panel boundary types (request/response/payload shapes) with JS emit checked into the release zip deterministically — *or* JSDoc-strict if the reproducible-build cost of a bundler is judged too high. Decision recorded before implementation (G-05).
- **Browser audio preview (G-04):** promoted only after TD-02/TD-05 fixes, with size/duration caps (S-04), Worker-based, labelled experimental, and contractually never a tag source.

## 3. Communication contracts (preserved + additive-only)

Wire format unchanged: `{id, method, params}` → `{id, ok, data|error}`; 1 MiB header-first cap; `BadMessage` recoverable / `ProtocolError` fatal. Methods: the current 10, with `status` **wired** for panel single-job views (TD-03) — additive use, no shape change. Job payload additions only as new optional keys (precedent: `metadata_error`, `analysis_error`); quality-report fields (G-06) arrive the same way. Any breaking change requires `protocol: 2` in `health` + dual-accept window (SW accepts v1/v2 replies during upgrade), mirroring the audio worker's v1/v2/v3 contract discipline.

## 4. Host tier (internal engine)

- **Dispatch:** threaded/priority (G-03): control methods (`health`, `cancel`, `status`) served from a separate lane so a 120 s `preview` cannot block cancel (RC-07 closure). Store remains single-writer via existing `RLock`; frame writes serialised by a write lock (host already flushes per packet).
- **Worker:** single download worker unchanged (streamed yt-dlp → trim → tags/MB → loudnorm → analyse → encode → validate → atomic commit), watchdog + heartbeat + three-layer cancel unchanged. Concurrency >1 is explicitly **not** a 3.0 goal (yt-dlp/FFmpeg are subprocess-bound; queue is not the bottleneck — dispatch latency was).
- **Experiments fence:** `RESEARCH_ONLY` exclusion stays. Promotion of any experiment (e.g. pooled HPCP) requires: human-labelled evidence (G-07) + frozen-harness parity + recorded integration decision in `BPM_KEY_AUDIT.md` style. `bpm_experiment.py` remains frozen oracle.

## 5. Data ownership

- **SQLite (`queue.sqlite3`, host-owned, sole writer):** jobs + library index. Schema evolution = additive columns/defaults inside the existing verified-backup migration pattern; `user_version` bumps only with backup+rollback tests mirroring v0→v1. Extension `storage.local` holds *preferences and SW resilience state only* (`bmdBackoff`, watched states) — never queue truth. Optional `storage.sync` for the small option keys (G-12) is preference-tier, host DB unaffected.
- **Files:** music output owned by user; host writes only via atomic commit into `OUTPUT`; caches under install root; deletions only via `bmdfs`. Library index is a cache — rebuildable from the music folder + embedded Source comments (existing reconcile).

## 6. Job lifecycle (unchanged states, explicit)

`queued → running(preparing→downloading→…→encoding) → done | error | canceled`, with `retrying` sub-state (attempts<3, transient only) and startup `running→queued` recovery. Panel/popup/dashboard all render from the same `jobs` paging endpoint; state changes are never throttled (progress ticks ≥1 s are). Manual retry = error/canceled only, refused when output exists — unchanged.

## 7. Error handling & reconnection

- SW: never-answered ⇒ not-sent (safe replay per idempotence rules); answered-then-timeout ⇒ `ambiguous` surfaced to the user ("check the queue"), never silently retried. Panel shows connection state from the same health/backoff signals.
- Host: validation errors verbatim-scrubbed (≤400); internal errors generic to client, full traceback in log (unchanged).
- Lifecycle: SW death is normal (30 s idle). All durable state lives in host DB + `storage.local` backoff; panel/popup rehydrate from `jobs` on open. Reconnect = backoff-ladder + `reconnect` synthetic (SW-only) — unchanged, now also exercised at panel open.

## 8. Audio processing (unchanged core, one addition)

`analyse_segments` facade + segment contract stay. Decode via injectable `job_command` stays. Addition (G-06): quality report captured during existing passes (source codec/bitrate from yt-dlp info, measured LUFS/TP, decode coverage, clipping hint from decoded peaks) → additive payload keys → job-detail UI. No new FFmpeg passes required beyond probes already run.

## 9. Security boundaries (carried, see SECURITY_ASSESSMENT)

Sender gates (panel URL explicitly added), whitelist parity test extended to any new method, bmdfs sole-deleter, fail-closed pinned tools (never PATH), header-first frame caps, URL scrubbing on all sinks, HKCU-only registration, `allowed_origins` = pinned ID. New in 3.0: hash-pinned CI dependencies (S-03), preview caps (S-04), runtime Job-Object test (TD-01). Signing (S-02) and FFmpeg licence (S-01) are recorded owner decisions required before release — not defaults.

## 10. Release engineering (carried)

Online-only pinned tools (`tools.lock.json`, deliberate refresh), deterministic builds, `BMDPKG` sign-last-compatible container, transactional installer with journal/rollback, artifact allowlist gate. 3.0 release blockers: clean-VM execution (RC-01/G-08), FFmpeg particulars (RC-05/G-09), fast-tier green in pinned environment (see TEST_COVERAGE_ASSESSMENT local-failure note — resolve before freeze).

## 11. Migration sequence (each step reversible, test-gated)

1. **Resolve local fast-tier discrepancy** in pinned env; land TD-06/TD-15 boundary tests. *(no behaviour change)*
2. **Host threaded dispatch** (G-03) behind existing protocol; cancel-latency test. *(host-only)*
3. **Single-source JS modules** (TD-05) + checker extension (TD-07/G-14). *(build-only)*
4. **Side Panel** (G-01): manifest+checker+SW gate+panel view over existing RPC; `status` wired (TD-03). *(additive surface)*
5. **Quality report** (G-06): additive payload keys + job-detail rendering.
6. **Preview hardening/promotion decision** (G-04) after TD-02 coverage.
7. **Evidence track (parallel):** annotation campaign (G-07), clean-VM run (G-08), licence/signing decisions (G-09/G-10).
8. **Freeze:** pin refresh (`refresh_tool_lock.py`), full CI tiers, release gate, then publish under the same disclosure rules as 2.7.2 unless G-09/G-10 close differently.

## 12. Unresolved questions (for owner/architect decision before implementation)

1. Side Panel minimum Chrome/Brave version floor — accept 114+ (drops the 110 floor & any older-Brave users)?
2. TypeScript + bundler vs JSDoc-strict — who owns the reproducible-zip validation?
3. NumPy: keep pinned (accuracy) or drop (≈half key accuracy measured)? (TD-11)
4. Signing for 3.0: pursue certificate (RC-06 Option A) or renew Option B with eyes open?
5. FFmpeg posture if legal confirmation stalls: change build/source-offer packaging, or accept again under recorded override?
6. Browser preview: promote, keep experimental-but-tested, or remove? (Must not stay untested-shipped.)
7. `storage.sync` (G-12): worth the account-surface change for preference roaming, or local-only forever?
