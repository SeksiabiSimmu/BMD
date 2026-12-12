# Release Gate (Phase 22 WP5) — five separate readiness decisions

*Each row judged on its own evidence. Success above never compensates below.*

| Gate | Verdict | Evidence |
|---|---|---|
| 1. Internal development readiness | ✅ READY | Suites green (Python 569, JS 159 at Phase 21 close; Phase 22 additions tested), parity harnesses reproducible, detectors frozen |
| 2. Internal experimental preview readiness | ✅ READY (off by default) | Chromium E2E proven; flag default-off + labelled (test-pinned); rollback = uncheck; no tag writes possible |
| 3. Controlled external testing readiness | ⚠️ CONDITIONAL | Needs: WebKit/Safari evidence (currently blocked/unavailable), Firefox key-path parity (decode measured; full key pipeline in Firefox unmeasured), span-fix release note shipped (CHANGELOG done) |
| 4. Broader extension distribution readiness | ❌ NOT READY | Requires gate 3 evidence + human-labelled accuracy (0/200 today) + span-churn communication tested with real users; parity alone is insufficient by policy |
| 5. Human accuracy evaluation readiness | ❌ BLOCKED (external) | Workflow dry-run green and contamination-proof; recruitment requires a human coordinator to send briefs — 0 sent, 0 qualified |

## Preview safety checklist (verified Phase 22)

- [x] Default off: checkbox unchecked in shipped HTML; controls hidden; run disabled (pinned by test)
- [x] Explicit opt-in persists only the flag, never results as tags
- [x] Results labelled "Browser preview (experimental, not written to file)"
- [x] Unsupported/malformed inputs fail honestly (typed worker errors; decode errors surfaced)
- [x] Cancellation cooperative (window/stage boundaries; documented granularity)
- [x] Repeated selection/analysis: lifecycle tests (sequential jobs, recovery after cancel)
- [x] No source-file modification: preview reads a user-picked File only; no write path exists in preview code
- [x] No silent fallback/switching: flag off ⇒ preview code inert; Python path untouched
- [x] Rollback: uncheck → controls hide, worker terminates at job end; no persisted result state

## Gate 3 conditions to clear (in order)

1. Safari (actual macOS) harness run recorded per browser-test-instructions.
2. Firefox full-pipeline (BPM+key) parity run on the 200-track bench.
3. Span-fix release note reviewed by coordinator; tag-churn expectation set.

## Gate 4 conditions (after gate 3)

1. Human-labelled accuracy on adjudicated set (both runtimes).
2. No unexplained refusal/coverage regressions vs gate-3 baseline.
3. Distribution only with preview still default-off unless separately decided.
