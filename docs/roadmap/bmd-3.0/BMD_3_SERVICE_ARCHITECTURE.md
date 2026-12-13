# BMD 3.0 — Updated Service Architecture (Prompt 4)

Supersedes the service-boundary sections of `PROPOSED_ARCHITECTURE.md`/`BMD_3_MASTER_SPECIFICATION.md` §7 where they differ; the implemented system is described here. Spec: `BMD_3_PROTOCOL_SPECIFICATION.md`.

## 1. Extension tier

```
Popup ─┐
Dashboard ─┼─ chrome.runtime.sendMessage(BMD_RPC) ─► Service Worker ─connectNative─► Bridge ─► Python host
Panel(future) ┘        sender-gated (own pages)      sole NM client        C# forwarder     (10 methods)
Content script ─BMD_ENQUEUE_CURRENT─► SW ─► enqueueTrack ─► native('enqueue')
```

- **Centralised messaging client:** `background.js` (`send()`/`native()`/`nativeWithRetry()`/`pageRequest()`) is the single NM client for the whole extension — pages never dial directly. It now owns: protocol negotiation params on every `health`, one `request_id` per logical mutating operation (stable across replays), structured-code passthrough (`Error.code` → page reply `code` → `common.js rpc()` `error.code`), plus the pre-existing correlation map, timeouts, keep-alive, backoff persistence, jobs coalescing, alarm watch, notifications/badge.
- **Boundaries:** SW validates *callers* (sender id + own-page URL for `BMD_RPC`; YouTube tab for `BMD_ENQUEUE_CURRENT`) and *operations* (READ_ONLY/MUTATING whitelist duplicated in SW and host, parity-tested). Pages validate user input shape only; all authoritative validation is host-side.

## 2. Bridge tier (unchanged)

`NativeLauncher.cs`: byte-for-word forwarding, 64 KiB chunks flushed, Job Object `KILL_ON_JOB_CLOSE` (best-effort), env scrub (`PYTHON*` removed, `PYTHONUTF8=1`), `host-paths.txt` indirection. No protocol knowledge — deliberately.

## 3. Host tier — dispatcher & services

```
native_host.run()          reader/envelope/lanes/write-lock (session owner)
  ├─ fast lane (reader thread): health jobs status enqueue cancel retry clear
  └─ slow lane (daemon threads): preview diagnostics updatecheck
dispatch_idempotent()      request_id cache (mutating only) → dispatch()
dispatch()                 params-dict check → HANDLERS registry
  ├─ _health          negotiation + capabilities + boot_id
  ├─ _jobs / _status  store reads (keyset paging)
  ├─ _enqueue         validation → store.enqueue → WAKE
  ├─ _cancel/_retry   store + cancel-event + process kill (via helper)
  ├─ _clear_completed store.clear_finished + cache sweep
  ├─ _preview         helper.preview_playlist (yt-dlp flat, 120 s)
  ├─ _diagnostics     cached (30 s) helper.diagnostics
  └─ _updatecheck     helper.check_for_update (24 h cached)
helper.py engine           single worker thread, watchdog, maintenance
store.py                   SQLite WAL/FULL, sole queue truth
bmdfs.py                   deletion boundary + atomic commits
```

Service-boundary rules now enforced in code: handlers are pure `params -> data` functions registered in `HANDLERS` (import-time asserted equal to `METHODS`); idempotency wraps dispatch, never handlers; the session loop owns framing/lanes/writes and knows no method semantics beyond the lane table; `helper`/`store` know nothing of the wire. Future domain services (library/media/AI per MASTER §7.2) slot in as new registry entries + handler modules without touching `run()`.

## 4. Job ownership & lifecycle (unchanged core, now lane-aware)

Jobs are owned/persisted by the host (`store.py`, WAL) from enqueue to terminal state; the single worker thread owns execution; cancel is three-layer (DB state, in-memory Event, subprocess taskkill). The extension is a *view*: it reconstructs all job state from `jobs`/`status` after any SW/browser/host restart. Node-states: `queued → running → done|error|canceled` (+`retrying`), crash-recovery requeues `running` at startup. Threaded slow-lane requests never touch job state (preview is read-only yt-dlp; diagnostics/updatecheck read-only) — the single-writer invariant is untouched.

## 5. Reliability model (what tolerates what)

| Interruption | Behaviour |
|---|---|
| SW suspension (30 s idle) | in-flight keep-alive ticks; on death, port drops, pending reject with sent/answered flags; pages re-read state on wake |
| Browser restart | SW restarts, backoff restored from storage, health re-negotiates, queue re-read from host |
| Host restart | new `boot_id` visible in health; singleton lock hands over (≤14 s wait); `running` jobs requeue; request_id cache resets (store-level dedup/idempotence still protects enqueue) |
| Interrupted communication | broken pipe on write → clean session end (host exit 0); partial frame → EOF/ProtocolError handling as v1 |
| Duplicate commands | same-boot: `request_id` cache (mutating); cross-boot: store dedup (enqueue), state-machine no-ops (cancel/retry/clear on known states) |
| Delayed responses | timeouts per method class; slow lane prevents head-of-line blocking of control methods |
| Partial operations | job stages are transactional at commit (`commit_new_file` + store commit under lock); temp files swept; a half-finished job is `running→queued` on restart, never presented done |
| Unexpected process termination | OS file lock dies with process; WAL recovery; corrupt DB → quarantine-by-rename + rebuild (v1 machinery, untouched) |

## 6. Explicit non-changes

No HTTP server. No unsolicited host frames/push. No new shipped dependencies. No schema change (v2 DB domains remain MASTER/DB-spec future work). No version bump (release-time step). No new NM methods in this iteration.
