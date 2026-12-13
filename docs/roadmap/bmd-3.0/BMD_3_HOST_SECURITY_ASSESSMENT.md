# BMD 3.0 — Host & Protocol Security Assessment (Prompt 4 delta)

Scope: the delta introduced by protocol v2 (negotiation, error codes, request_id, threaded lane, handler registry) against the carried-forward baseline in `SECURITY_ASSESSMENT.md`. No live penetration testing was performed; findings are code-review + contract-test based.

## Baseline (unchanged, re-verified in code)

NM `allowed_origins` = pinned extension id (browser-enforced caller auth); SW sender gates (own pages / YouTube tab); 1 MiB cap from header; deep-JSON guard; typed param validation per handler; ids-only (no path params anywhere); `bmdfs` boundary for all file effects; fail-closed pinned tools; URL-query scrubbing on every error/log sink; internal exception text never crosses the wire. No HTTP server was introduced.

## Delta analysis

| Change | New surface | Assessment |
|---|---|---|
| Protocol negotiation in `health` | Client-supplied ints parsed host-side | Strictly validated (non-bool int, ≥1, max≥min) before any use; no reflection of unvalidated values (client_version echoed only if `str`). No filesystem/network effect reachable from negotiation. **Acceptable.** |
| Structured `code` on errors | New output field | Codes come from a closed host-side mapping; messages pass the same `_strip_url_queries` scrub. No new info leak vs v1 text (code is strictly less informative than the message). Internal errors stay generic (`internal`). **Acceptable.** |
| `request_id` idempotency | Client-controlled cache key + fingerprint | Key regex-bounded (`^[A-Za-z0-9_-]{16,64}$`); fingerprint is SHA-256 over canonical params — collision would require SHA-256 break or same-params (harmless). Cache stores *successful results only*, ≤256 entries, per-boot memory; a malicious local caller already needs the pinned extension id to speak NM at all, so the threat model vs other local processes is unchanged (they cannot dial NM without browser registration). Conflict path errors closed (`request_id_conflict`). **Acceptable.** |
| Threaded slow lane | Concurrent dispatch threads | Shared mutable state audit: store behind `RLock` (unchanged), `ACTIVE`/`WORKER_STATE` behind `ACTIVE_LOCK` (unchanged), diagnostics cache benign under GIL, idempotency cache behind its own lock, frame writes behind `write_lock`. Threaded methods are read-only w.r.t. jobs (preview = yt-dlp capture, diagnostics/updatecheck = reads) — no new write races. Unbounded thread creation is bounded in practice by the single browser client (one SW port); a flooded pipe spawns threads that each die on their own timeouts. **Residual:** a pathological local client could pile up preview threads/subprocesses — same class as v1's sequential blocking, arguably better (host stays responsive). No cap added in this iteration; noted for M1 hardening if a second client type ever appears. |
| Handler registry | Refactor | `HANDLERS` asserted == `METHODS` at import; whitelist parity still test-pinned JS↔Python. No new dispatch surface. **Acceptable.** |

## Findings

- **S4-01 (Info):** Threaded-lane thread count has no explicit cap (see above). Mitigated by single-client NM architecture; revisit if multi-client dialling ever becomes possible.
- **S4-02 (Info):** Idempotency cache is per-boot memory — cross-boot duplicate suppression relies on store-level dedup/idempotence (enqueue dedup, state-machine no-ops), which is the pre-existing guarantee. Documented in PROTOCOL §4; not a regression.
- **S4-03 (Info):** `health` now echoes `client_version` (extension-supplied string, length unbounded by schema but frame-capped at 1 MiB and str-type-checked; it is only placed in the reply object, never logged verbatim by the host). Pages should keep it a version string (SW takes it from `getManifest().version`).

No PATH/command execution surface added: all subprocess calls remain the pre-existing list-argv invocations in `helper.py` with scrubbed env; the registry dispatches only to fixed handler functions (no eval/dynamic import from wire data). No secrets exist in this protocol (no tokens/keys); `request_id` is an opaque dedup key, logged nowhere.

**Verdict:** the v2 delta does not weaken the documented security model; two Info residuals recorded. Baseline findings S-01…S-08 from `SECURITY_ASSESSMENT.md` (FFmpeg licence RC-05, unsigned RC-06, CI dep hashes trip — partially addressed for Python tests by fast-tier registration only) are unchanged by this work.
