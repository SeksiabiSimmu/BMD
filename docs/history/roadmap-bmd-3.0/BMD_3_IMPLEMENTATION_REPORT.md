# BMD 3.0 — Prompt 4 Implementation Report: Native Host & Service Integration

**Scope:** versioned NM protocol (handshake/negotiation/capabilities), centralised extension messaging client, separated backend dispatcher, reliability hardening. **No new NM methods, no schema change, no new dependencies, no HTTP server.** Companion docs: `BMD_3_PROTOCOL_SPECIFICATION.md` (normative), `BMD_3_SERVICE_ARCHITECTURE.md`, `BMD_3_HOST_SECURITY_ASSESSMENT.md`, `BMD_3_TEST_EVIDENCE.md`.

## 1. What changed

### `app/helper/native_host.py`
- **Registry dispatcher:** the monolithic `dispatch()` if-chain became named handlers (`_health`, `_enqueue`, `_cancel`/`_retry` over `_cancel_retry`, …) in a `HANDLERS` registry, import-asserted equal to `METHODS`. `dispatch(method, params)` kept as the public entry (existing tests patch it).
- **Protocol negotiation:** `_negotiate_protocol()` — absent range ⇒ protocol 1 byte-compatible answers; `{protocol_min, protocol_max}` intersects `[1,2]` (future max clamps); no overlap ⇒ `ProtocolIncompatible` (`code: protocol_incompatible`); invalid shapes ⇒ `invalid_params`. `health` adds `protocols_supported`, `client_version` echo, and v2 features when negotiated ≥ 2.
- **Structured error codes:** every failure answer now carries `code` (closed set, PROTOCOL §3); client-visible `error` text unchanged (scrubbed, generic internal text).
- **Idempotency:** `dispatch_idempotent()` wraps mutating methods when `params.request_id` present: regex-validated, params-fingerprinted (SHA-256 of canonical JSON sans request_id), success-only cache, ≤256 entries LRU, deep-copied in/out. Reuse-with-different-params ⇒ `request_id_conflict`.
- **Two-lane session loop:** `run()` rewritten — fast methods inline on the reader (v1 ordering preserved), slow methods (`preview`, `diagnostics`, `updatecheck`) on daemon threads with lock-serialised writes; oversized-reply and broken-pipe handling preserved per-request; peer-EOF joins in-flight threaded replies ≤5 s grace. This closes the user-visible half of RC-07 (cancel during preview answers immediately; the preview subprocess itself is not host-killable in this iteration).

### `app/extension/background.js` + `common.js`
- Every `health` call offers `{protocol_min:1, protocol_max:2, client_version}` (startup, reconnect, and page-initiated alike).
- Every logical mutating operation mints **one** `request_id` in `nativeWithRetry()` before the retry loop — all replays of that operation reuse it; caller-supplied ids respected.
- Host `code` fields flow: wire → SW rejection `Error.code` → page reply `code` → `common.js rpc()` thrown `error.code` (pages can branch on codes, not message text).

### Tests & CI
- New `tests/test_protocol_v2.py` (17 tests) registered in the CI **fast** tier (`.github/workflows/ci.yml`).
- `tests/js/background.test.js`: +3 tests (negotiation params, request_id stability/uniqueness, error-code passthrough).
- `tests/test_app.py`: one assertion updated for the intentional `code: "malformed_json"` field on BadMessage replies.

## 2. Deliberately not done (and why)

- **No push/event frames:** host-initiated messages would break the id-correlated response model; polling-through-SW is the proven channel (PROTOCOL §8). Revisit only as protocol 3.
- **No new domain methods** (`library.*` etc.): those are MASTER milestones M1+; this prompt hardens the transport they will ride.
- **No persistence of the idempotency cache:** per-boot memory is sufficient because the store operations are themselves deduped/idempotent across boots; persisting request ids would need a schema decision (DB spec v2) — flagged as follow-up if cross-boot exact-once is ever required.
- **No app VERSION bump:** protocol v2 ≠ release 3.0.0; version literals move atomically at release freeze (existing `check_versions` machinery).

## 3. Compatibility

Old extension ↔ new host: protocol 1, identical shapes (+ignored `code` fields). New SW ↔ old host: negotiation params ignored by old `_health`, `request_id` ignored by old handlers, codes absent (pages treat missing code as undefined — all existing branching is on text/flags, unchanged). Verified by the unchanged 2.7.x suites (TEST_EVIDENCE).

## 4. Exit-criteria mapping

Handshake/negotiation/capabilities ✓ (§2) · commands/responses/correlation ✓ (unchanged+fenced) · events/progress ✓ via poll channel (§8, documented) · cancellation ✓ (fast lane during slow ops, three-layer job cancel) · timeouts ✓ (unchanged budgets) · error codes ✓ (§3 closed set) · reconnection ✓ (backoff+lock+boot_id) · state reconciliation ✓ (host DB truth, re-read on reconnect; subprocess restart test) · incompatibility reporting ✓ (`protocol_incompatible` + hostAcceptable floor) · duplicate commands ✓ (`request_id` + store dedup) · SW suspension/browser/host restart ✓.

## 5. Known residuals

Preview/diagnostics threads are not host-cancellable (their yt-dlp work runs to its own timeout; clients time out and discard). Idempotency is per-boot. Threaded-lane reply reordering is safe by correlation id but any future client assuming order would break — PROTOCOL §3 states the rule. Serena MCP remained unavailable this session (same `ERA_NEGOTIATION_FAILED` as Prompt 1); navigation was by direct reads + the registry refactor was compile/test-verified.
