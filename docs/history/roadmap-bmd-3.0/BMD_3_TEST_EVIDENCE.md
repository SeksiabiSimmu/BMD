# BMD 3.0 — Prompt 4 Test Evidence

Environment: Windows, uv CPython 3.12.16 (repo pins 3.12.10 in CI — suites below are the same commands CI runs; the one pre-existing local golden discrepancy from the Prompt 1 audit is a fast-tier phase test, untouched by this change and still to be re-checked in the pinned environment). `PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=tests` unless noted. Node: `node --test`.

## New tests (this change)

| Suite | Tests | Result |
|---|---|---|
| `tests/test_protocol_v2.py` | 17 — negotiation ×5 (v1 default, v2 capabilities, clamp, incompatible, invalid ranges), error codes ×4, idempotency ×5 (duplicate-executes-once, dispatch-counted-once, request_id conflict, invalid id, read-only uncached), threaded-lane cancel-during-preview ×1, store-reopen reconciliation ×1, **real subprocess kill/restart over pipes** ×1 | **17/17 OK** (4.1 s) |
| `tests/js/background.test.js` additions | +3 — health offers protocol 1–2; one request_id per logical op reused on replay + fresh id for next op; structured `code` reaches page reply | included below |

## Regression suites run

| Command | Result |
|---|---|
| `python -m unittest test_app` (155 tests: engine, store, NM framing/dispatch, cancel races, watchdog) | **155/155 OK** (65 s) |
| `python -m unittest test_quality_gates test_app.NativeHostTests` | **13/13 OK** (whitelist parity incl. new registry, doc/import gates) |
| `node --test tests/js/*.test.js` (full JS suite) | **184/184 pass** (181 baseline + 3 new), 60 s |
| `node --test tests/js/background.test.js tests/js/shared.test.js` (subset re-run during development) | 54/54 pass |
| `ruff check app/helper/native_host.py tests/test_protocol_v2.py` (ruff 0.17.7 via uvx, CI-pinned version) | **All checks passed** (4 × E701 one-liners in the new test file fixed) |
| `python scripts/check_extension.py app/extension` | no findings |
| `python scripts/check_import_cycles.py` | no import cycles |

## Contract-test highlights (what each proves)

- **Negotiation:** no-range ⇒ `protocol: 1` with v1 features (back-compat); `{1,2}` ⇒ 2 + `idempotent_requests`/`structured_errors`; max=99 clamps to 2; min=3 ⇒ `code: protocol_incompatible`; bool/0/inverted/non-int ranges ⇒ `invalid_params`.
- **Malformed:** bool id ⇒ `malformed_request`; unknown method ⇒ `unknown_method`; bad job id ⇒ `invalid_job_id`; internal exception ⇒ `internal` with generic text (no leak). Pre-existing malformed-frame/oversized-header/deep-nesting coverage in `test_app.NativeHostTests` still green (155/155 above); one assertion updated for the additive `code: malformed_json` field.
- **Duplicate command:** two identical `enqueue` frames with one `request_id` ⇒ identical replies, one `dispatch` execution (counted), one queued job. Same id + different params ⇒ `request_id_conflict`. Read-only methods never cached.
- **Cancellation during slow op:** patched slow `preview` (1.5 s) + `cancel` ⇒ cancel reply lands first (`[2, 1]` wire order), both `ok` — RC-07 user-visible latency closed.
- **Reconnect/restart:** store close/reopen ⇒ `status` returns the job; **real subprocess**: spawn host → negotiate v2 → enqueue → terminate → respawn → negotiate v2 with a *different* `boot_id` → `status` returns the same job. State is reconstructed from the host DB, as after any browser/SW/host restart.

## Not run / not claimed

Full CI tiers (fast module list beyond the suites above, standard ffmpeg integration, full Playwright/launcher tier) were **not** executed locally this session; `test_protocol_v2` is registered in the fast tier for CI. The pre-existing fast-tier golden failure (`key-ext-ambiguous-C-Am`, Prompt 1) is unaffected by this change and remains open for the pinned environment. No live-Brave SW suspension test was performed (covered by unit-level disconnect/backoff suites, unchanged).
