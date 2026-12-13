# BMD 3.0.0 — Final Polish Report (Prompt 14)

**Status: POLISH COMPLETE — READY WITH EXPLICITLY ACCEPTED RISKS**
**Mode:** polish only — no new features, no commits/pushes/tags (all changes uncommitted in the working tree for owner review), no dependency or protocol/schema changes.

## 1. Executive summary

A full-surface pass (Brave probes, four independent reviewers A–D, own audits) found **no P0 defects** and one genuine P1 (assistant text fields squeezed to 18px by a checkbox CSS rule). That P1 and a cluster of P2 UX/reliability items are fixed and regression-tested; everything else is either verified sound, fixed cheaply, or explicitly accepted below. The product remains a complete Brave extension with the Python host as internal engine; `audio_core.py` detector logic changed by exactly one logging line.

## 2. Starting state

Branch `release/3.0.0` @ `64e0ca6`, clean tree, RC artifacts from `3768d92` verified in Prompt 13. Baseline recorded in `FINAL_POLISH_BASELINE.md` before edits.

## 3. Tools actually used

GitHub MCP (Prompt 13 state), Context7 (Prompt 13), Python/Node/uv Playwright in Chromium + actual Brave, `uvx ruff`, gitleaks (hash-pinned, Prompt 13), skills `security-engineering` + `typescript-browser-engineering` (+ repo `bmd-engineering-workflow` read directly), agents: Explore/code-reviewer/security-auditor/release-engineer (Prompt 13) and fresh Reviewers A–D this stage. Serena MCP: **unavailable** (connection failure at session start, as in Prompt 1) — fallback direct reads, stated wherever relevant. Sentry: authenticated, but BMD ships no Sentry instrumentation (local-only product) — nothing to query.

## 4. Areas inspected

Every extension surface (popup, dashboard ×8 pages, content script, SW, player bar, mini-player), NM protocol + dispatcher, downloads/queue/recovery, library/playlists, intelligence pipeline, studios, AI service, analytics, SQLite migrations, installer engine, packaging/SBOM, docs (README/SECURITY/RELEASE_NOTES/shipped README).

## 5. UX/visual improvements (Reviewer A + Brave probe)

- **P1 fixed:** assistant Endpoint/Model/API-key inputs rendered ~18px wide (`.setting input` checkbox rule). Scoped the 18px rule to checkboxes; text inputs now full-width/36px. Verified by layout tests + Brave re-probe.
- **Destructive confirms:** playlist delete, conversation delete, artwork remove, rename, backup-restore now use the established two-step arm pattern.
- **Busy states:** studio Process/Convert/Restore/Save buttons disable while their job polls (no duplicate submissions).
- **Focus:** selecting a track moves focus to the detail heading; close/remove return focus to search (previously lost to `<body>`; list rebuilds no longer strand keyboard users silently).
- **Assistant:** chat thread is `role=log`/`aria-live`; action cards show their parameters and disable after applying ("Applied ✓").
- **Empty states:** library distinguishes no-match vs empty library with recovery guidance; analytics sections show "No data yet." instead of blank panels.
- **Search:** debounced live search (300 ms) + "Searching…" status. (Correction 2026-12-13: the artist facet filter was already wired before this polish stage, at HEAD `64e0ca6`; verified by independent review — see §6 correction.)
- **Playback bar:** Space no longer hijacks focused buttons; Shuffle/Repeat gained `aria-label`s; toggle label follows state; bar wraps at narrow widths.
- **Popup:** connection panel moved above the fold (it was below the experimental preview section); overview gains a visible "Open Diagnostics" button when disconnected.
- **Inputs:** batch/artwork fields gained `aria-label`s (probe-verified unnamed → clean); settings inputs get comfortable heights on every page; popup toggle target ≥28px; track/playlist rows wrap long titles safely.
- Verified good and untouched: contrast (all sampled pairs ≥6.8:1 in-browser), `:focus-visible` outlines, roving-tabindex tabs, honest loading-vs-unavailable queue states. Remaining P3s (error colouring uniformity, hover affordances beyond rows, developer-register wording in a few hints) are documented in the matrix as accepted polish debt, not blockers.

## 6. Functional improvements

- **Correction (2026-12-13, independent Reviewer C + B, verified by AST count of both whitelists):** this polish diff removed **no** methods — the count remains **49→49** with host ≡ service-worker exactly, and every method has a real UI caller. The earlier draft of this bullet ("49→47", `library.list`/`playlists.set` removed, facets/suggest wired here) misattributed Prompt-13/integration-stage work already committed at HEAD (`64e0ca6`) to this diff; those removals (51→49) and wirings predate the polish. This polish stage's only `native_host.py` method-set-adjacent changes are moving `dj.*` to the threaded lane and bounding that lane with a semaphore. `FINAL_VERIFICATION_MATRIX.md`'s "49 methods host≡SW" was correct.
- Threaded slow lane bounded by a semaphore (4); DJ methods moved off the inline lane; per-track analysis locks striped (bounded memory).
- Chat history windowing (client sends last 10, host keeps last 20) — the >20-message wedge is gone.
- `library.remove` no longer resurrects via reconcile, and crash-displaced files re-index correctly (snapshot-before-upsert ordering bug found by the new regression test).
- Player: stale-owner normalization on init, volume as a control action, honest `play()` rejection, ownership lease check before resuming.
- Metadata Studio Key field now reads the `key_sig` column (was always blank/unable to clear), plus Publisher/Disc inputs added.

## 7. Native Messaging improvements

Cursor keys type-validated (list keys were a `ProgrammingError`); capture outputs tail-capped with honest downstream-only semantics; intelligence sections have a streaming deadline; audio_core + intelligence loggers now reach `helper.log` (`bmd.audio_core`, `bmd.intelligence`); dynamic `rpc(method)` call sites pinned by a new quality-gate test.

## 8. Security & privacy findings

Independent security review (Reviewer B + Prompt 13 auditor): **no critical/high**. Fixed this stage: unbounded AI response (1 MiB cap, Prompt 13), artwork-URL private-host refusal (Prompt 13), Range digit caps + 416 (Prompt 13), cursor validation, capture caps, conversation-id validated before egress. Accepted residuals: DNS-rebinding TOCTOU on artwork fetch (bounded by TLS + redirect allowlist), plaintext AI key at rest in the user profile, same-user local races — all documented in the defect register. No new network surface; media stays loopback-token-only; manifest unchanged.

## 9. Performance findings

Existing baseline re-run: spawn→health 151 ms, store page 0.39 ms, update 0.92 ms, loudnorm 5.0 s/180 s song, FLAC encode 162 ms — all within thresholds. New-surface measurements (Prompt 10, still valid): 10k-track search 0.3–4 ms, facets ~15 ms, stats ~31 ms, media 5 MB loopback GET 15 ms. No perf regressions from polish edits (CSS/JS-only); threaded-lane semaphore bounds worst-case ffmpeg concurrency at 4.

## 10. Code-quality improvements

Store shape-guards switched to subset checks (future additive columns can't trigger history drops); `_test` export removed from the shipped bundle; `FORMATS` single-sourced in the SW; band-table and shipped-audio-copy drift pins added; CI tier-registration pin added (a new suite file now fails a test until registered in exactly one tier). Accepted debt (documented, no refactor in release scope): `helper.py` god-module internals, duplicated loudnorm/capture seams, twin canonicalisers.

## 11. Documentation & licensing findings

README stale size claim removed; SECURITY.md now lists NumPy + correctly describes the loopback media service and AI egress; third-party notices unchanged and complete (all 5 tools at locked versions); **no licence clearance is claimed for FFmpeg GPLv3 (RC-05 still owed)** — Reviewer D's correction stands: the prior audit's CI condition (§9.1) is amended here — pushing `release/3.0.0` runs **no** CI (push trigger is `main`-only); publication must use workflow dispatch or merge-first, then watch tiers green.

## 12. Files changed (22 modified + this report set; uncommitted)

`README.md`, `SECURITY.md`, `app/extension/{background,common,panel-css…}` — full list via `git diff --stat` (+271/−54 at polish completion; final-reconciliation fixes of 2026-12-13 add a few lines/tests, accounted in the final audit): CSS width/label fixes (dashboard/popup), dashboard JS (confirms, busy, focus, live regions), common.js (player lease/labels), popup reorder/size gate (incl. the 50 MB preview-file gate, an undocumented-in-this-report benign hardening found by Reviewer B), `helper.py` (reconcile snapshot-before-upsert), `intelligence.py` (capture caps, striped locks, stream deadline, logger), `library_service.py` (cursor guard only — "kind-filtered stats, fingerprint validation" in an earlier draft of this paragraph were not in this diff), `native_host.py` (smart-query validation, threaded semaphore — **no** dead-method removal in this diff; see §6 correction), `store.py` (subset guards), `audio_core.py` (1-line logger rename only), tests (+band pin, +capture cap, +tier pin, +audio-copy pin, +regression tests), docs baseline (this report set). Items in an earlier draft of this list that are in fact committed at HEAD (artwork SSRF guard, control-char rejection, `user_tags` null fix, `track_delete` relatives) belong to the Prompt-13 baseline, not this diff.

## 13. Tests executed (exact)

- Python combined (fresh tree): **277 OK** (app/library/protocol/media/intelligence/studio/ai/hardening/quality/paths incl. new pins).
- Installer suite at 3.0.0: **97 OK**; setup/manage: **54 OK** (Prompt 11/12 runs, unchanged code paths since).
- JS: **204/204** (full suite after polish edits).
- Browser: Chromium + Brave suites **14 ok / 4 helper-state skips / 0 fail each**; layout subset re-run after CSS changes OK; Brave a11y probe re-run (unnamed inputs 0 everywhere; remaining small targets are native checkboxes inside full-row labels).
- Gates: release gate READY (Prompt 12 build), Ruff clean, check_extension/doc-links/import-cycles clean.
- Count reconciliation (Reviewer D H3): the 277/270 combined figure covers the named modules only; total `def test_` across all suites is 743+ (phase/stage suites run in the Prompt 11 fast-tier pass: 280 tests, same single pre-existing golden failure). The 263-vs-270 delta is inherited-test reruns via `RangeAbuseTests` (+7), verified.

## 14. Brave validation evidence

Actual Brave binary (159.x) via Playwright: §13 browser rows + a11y probe (contrast ≥6.8:1 sampled, focus outlines visible, no overflow at 1280/640/375, all 8 pages). Not exercised: audible playback and live 3.0-host happy path (installed host here is 2.7.2/protocol-1 — correctly reported incompatible; a 3.0-host Brave listen-through remains a manual beta item).

## 15. Windows validation evidence

Temp-root engine suites green; real 3.0.0 build `/SELFTEST` rc=0 and `/EXTRACT` inspected (Prompt 12). No clean-VM or real-profile install performed (policy + no VM on this host) — RC-01 remains the publication gate.

## 16. Independent reviewer findings

A (UX): P1 width bug + P2 cluster — fixed (§5). B (security/reliability): no critical/high; M1/M2 + lows — fixed or accepted (§8). C (architecture): player ownership (mitigated), Key-field bug (**fixed**, was user-visible), capture-seam divergence (documented), shape-guard drops (fixed to subset), dynamic-rpc pin (added). D (testing/release): count reconciliation (§13), CI-trigger correction (§11/§18), Wine-suite + golden-float acceptances (§18), browser-claim precision (§14) — all carried into the matrix honestly. No reviewer finding was closed by assertion; each fixed item has a regression test or a named accepted-risk entry.

## 17. Remaining defects

See `BMD_3_BETA_DEFECT_REGISTER.md` lineage + Prompt 13 F-01…F-08, updated: F-01 (RC-01) open, F-02 (RC-05) open, F-03 (remote CI) open-by-design until push/dispatch, F-04 (golden) open pending pinned CI, F-06 Side Panel absent (scope), F-08 dist rebuild at publication. No new defects found this stage beyond those fixed above.

## 18. Accepted risks

R-1 clean-VM evidence owed · R-2 FFmpeg legal particulars owed · R-3 remote CI not yet run (branch unpushed; local tier equivalents green) · R-4 golden failure pinned-CI confirmation · R-5 Side Panel absence · R-6 unsigned artifacts · player single-owner race window · fingerprint heuristic limits · DNS-rebinding TOCTOU residual. Each has an owner/action in the defect register.

## 19. Unverified items

Audible Brave playback with the 3.0 host; clean-machine install/upgrade; pinned-CI execution of the full matrix (incl. Wine lane, which cannot run on windows-latest); Safari/Firefox (unsupported targets); performance on low-end hardware.

## 20. Release blockers

**None open for beta acceptance.** For *public publication*: F-01/F-02 evidence or recorded owner overrides, F-03 remote CI green, F-04 pinned-CI disposition, dist rebuild from the tagged commit (F-08).

## 21. Final recommendation

**POLISH COMPLETE — READY WITH EXPLICITLY ACCEPTED RISKS.** The polish stage fixed its P1 and the safe P2 cluster, verified no regressions across 277 Python + 204 JS + both browser suites, and leaves the accepted risks above explicit for the owner's publication decision. Recommended next step remains the Prompt 13 §9 sequence: push branch → dispatch/merge CI → RC-01/RC-05 evidence or overrides → rebuild dist → tag v3.0.0.
