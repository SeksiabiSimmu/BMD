# BMD 3.0 — Native Messaging Protocol Specification (v2)

Normative wire contract between the extension service worker (`app/extension/background.js`, sole NM client) and the Python host (`app/helper/native_host.py`), via the C# launcher (`app/bridge/NativeLauncher.cs`, byte-forwarder, unchanged). Refines `BMD_3_API_CONTRACTS.md` §§1–4 with the as-implemented v2 behaviour; where they differ, this document is the implemented truth.

## 1. Framing (unchanged from v1)

Frame = 4-byte little-endian unsigned length + UTF-8 JSON body. `MAX_MESSAGE = 1 MiB`, enforced from the header alone (size 0 or > cap → fatal `ProtocolError`, body never read). Truncated body → `ProtocolError`. Complete frame with invalid JSON (incl. deep nesting raising `RecursionError`) → recoverable `BadMessage`, stream stays in sync. Replies are encoded before writing; an over-cap reply is refused whole and answered with a small per-request error. Host stdout carries frames only; all logging → stderr/file.

## 2. Handshake & protocol negotiation

There is no pre-flight handshake frame (NM connects are expensive; `health` is the handshake and has always been the SW's first call on dial/startup). Negotiation rides `health` params:

- Client may send `{protocol_min:int, protocol_max:int, client_version?:str}`. Our SW always sends `{1, 2}` (+ `client_version` from `chrome.runtime.getManifest()` when available).
- No range sent → negotiated = **1**, reply byte-compatible with v1 (`protocol: 1`, v1 feature list). Old extensions keep working untouched.
- Range offered → negotiated = `min(client_max, 2)`, provided ranges overlap `[1, 2]`. Client max above 2 clamps (forward tolerance); no overlap (`protocol_min > 2`) → error answer `code: "protocol_incompatible"`, never a silent downgrade.
- Invalid range (bool, non-int, `min < 1`, `max < min`) → `code: "invalid_params"`.
- `health` data: `{ok, version, protocol, protocols_supported:[1,2], transport:'nativeMessaging', boot_id, format, output, formats, features[], client_version}`. v2 features added when negotiated ≥ 2: `protocol_negotiation, idempotent_requests, structured_errors, concurrent_dispatch`. `boot_id` (per-process uuid hex) lets the client detect host restarts that keep the same port illusion.

## 3. Commands, correlation, responses

Request: `{"id": int (0 ≤ id < 2^31, non-bool), "method": str ∈ METHODS, "params": obj (default {})}`.
Success: `{"id": <echoed>, "ok": true, "data": <method result>}`.
Failure: `{"id": <echoed|null>, "ok": false, "code": <stable code>, "error": <scrubbed text ≤400>}`.
Malformed-JSON frame: `{"id": null, "ok": false, "code": "malformed_json", "error": "Malformed JSON"}`.
Oversized reply: `code: "reply_too_large"`. Internal failure: `code: "internal"`, generic text to client, traceback to log only.

**Error codes (closed set):** `malformed_request` (bad id/shape), `unknown_method`, `invalid_params` (validation, incl. bad protocol range / invalid request_id), `invalid_job_id`, `unknown_job`, `not_found` (KeyError), `request_id_conflict`, `protocol_incompatible`, `reply_too_large`, `malformed_json`, `internal`.

**Dispatch order:** reader validates envelope (id, method ∈ whitelist) → fast lane inline, slow lane threaded (§5) → `dispatch_idempotent` (§4) → registry handler (§6). Responses correlate by `id`; fast-lane ordering is preserved, slow-lane replies may land out of order (client correlates, never assumes order).

## 4. Idempotency (`request_id`)

Mutating methods (`enqueue, cancel, retry, clear`) accept optional `params.request_id` matching `^[A-Za-z0-9_-]{16,64}$`. The SW mints one per *logical* operation (crypto random hex, counter fallback) before its retry loop and reuses it on every replay of that operation.

Host: cache keyed `(method, request_id)` → (params-fingerprint, successful result), bounded 256 entries (LRU eviction), per-process memory only (a new host boot re-executes — safe because the underlying operations are themselves idempotent/deduped in the store). Duplicate delivery within a boot returns a deep copy of the cached success without re-executing. Same `request_id` + different params → `request_id_conflict`. Invalid format → `invalid_params`. Only successes are cached (validation errors replay deterministically; transient failures must stay retryable). Read-only methods ignore `request_id` entirely.

## 5. Concurrency lanes

- **Fast lane (reader thread, inline):** `health, jobs, status, enqueue, cancel, retry, clear` — reply ordering preserved exactly as v1.
- **Slow lane (daemon threads):** `preview, diagnostics, updatecheck` — seconds-to-minutes network/subprocess work. A `cancel` during a preview is now answered immediately (closes RC-07's user-visible latency; the preview thread itself, a yt-dlp subprocess capture, is not killable host-side in this iteration — its reply is simply discarded by a timed-out client).
- Frame writes serialised by a lock; threaded replies use the same sender (oversized/broken-pipe handling identical).
- On peer EOF/framing-error/broken-pipe the reader stops and joins in-flight threaded replies up to a 5 s grace deadline, then ends the session (main() then reaps the worker as before). Fast-lane replies are never dropped by this join because they complete inline before the next read.

## 6. Method registry (service boundaries)

`HANDLERS: method -> handler(params) -> data` in `native_host.py`, asserted at import to equal `METHODS`; JS↔Python whitelist parity remains test-pinned (`test_quality_gates`). Handlers: `_health` (negotiation), `_diagnostics`, `_jobs`, `_status`, `_preview`, `_enqueue`, `_cancel`/`_retry` (shared `_cancel_retry`), `_clear_completed`, `_updatecheck`. `dispatch(method, params)` remains the public entry (existing tests patch it; `dispatch_idempotent` wraps it — patched dispatch is honoured by both lanes).

Methods, params, results: STATUS QUO from v1 (see AUDIT §7 / API_CONTRACTS §2) except: `health` (§2), mutating methods accept `request_id` (§4, ignored by v1 handlers), `jobs` payloads may carry additive keys. New 3.0 domain methods (`library.*`, `tracks.*`, `audio.*`, `stats.*`, `media.*`, `assistant.*`) are specified in `BMD_3_API_CONTRACTS.md` §3 and are **not** in this implementation — they land with their milestones, each as a new registry entry.

## 7. Timeouts, cancellation, reconnection, reconciliation

- **SW timeouts (unchanged):** 20 s default, `preview` 140 s, `diagnostics`/`updatecheck` 45 s; 20 s keep-alive ticks while in flight (vs ~30 s SW idle kill); hung port dropped on timeout so the next request redials.
- **Retry semantics (unchanged, now idempotency-backed):** read-only = one replay; mutating = replay bounded by answered/unanswered rules; timeout-after-send on an answered connection ⇒ `ambiguous` (never blind-replay); `request_id` makes any replay that does reach a live (or lock-waiting) helper execute-at-most-once per boot.
- **Reconnection:** SW dial backoff ladder `[0,1,2,5,15,30]s` persisted in `storage.local`; host singleton lock waits up to 14 s for the previous host's exit. `reconnect` synthetic (SW-only) resets backoff and re-healths (now negotiating).
- **State reconciliation:** durable truth is host-side SQLite `jobs` (WAL/FULL). After any reconnect the client re-reads `jobs`/`status` — nothing about job state lives only in the SW (its `bmdWatchedStates` is notification bookkeeping, trimmed to 500). A disconnect mid-operation never implies failure: outcomes are `ok` / validation-error / `ambiguous` ("check the queue") only.
- **Version incompatibility:** `hostAcceptable()` (common.js) version floor 2.3.0 + integer protocol ≥1 (unchanged); negotiation failure surfaces as `code: protocol_incompatible` in the health reply error path. New-feature gating by negotiated protocol is future-milestone work (API_CONTRACTS §9).

## 8. Event notifications & progress

No host-initiated frames (would break response correlation; deferred to a future protocol-3 design). Progress/events flow through the existing poll channel: host updates `jobs` payloads (≥1 s throttled ticks, state changes unthrottled); SW coalesces identical `jobs` reads (2.5 s TTL, ≤8 shapes); surfaces poll visibility-gated every 2–2.2 s; the 1-minute alarm watch drives notifications/badge. This is the complete event architecture for 3.0.

## 9. Validation & security rules (normative)

Envelope: dict, int non-bool id in range, method in whitelist, params dict. Params: per-handler typed validation (bool options are bool, format enum, item caps 200, page limit 1–200, 32-hex job ids). No method accepts filesystem paths (ids only; host resolves under OUTPUT via `bmdfs`). Message cap enforced pre-body-read. Error strings scrubbed of URL queries before leaving the host; internal exception text never crosses. NM registration (`allowed_origins` = pinned extension id) remains the browser-enforced caller authenticator; SW sender gates unchanged. No HTTP server introduced by this protocol (media streaming is a separate, later, specifically-justified surface — API_CONTRACTS §7).

## 10. Compatibility matrix

| Client \ Host | v1 host | v2 host (this change) |
|---|---|---|
| v1 extension (no range, no request_id) | status quo | protocol 1 answers, identical shapes + additive `code` on errors (ignored by old SW) |
| v2 SW (this change) | protocol 1 (range offered, v1 host ignores unknown health params — its `_health` read no params), `protocol` field absent→floor logic; request_id param ignored by v1 mutating handlers, dedup still applies | negotiated 2, idempotency + codes active |
