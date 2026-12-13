# BMD 3.0 — Implementation Plan

Order, estimates, risks, test/migration/release strategy. Estimates assume **1 senior dev + review capacity** (scale linearly for 2 devs on parallelisable milestones M2/M4). All ranges carry ±50% uncertainty unless stated; re-estimate at each milestone gate with measured velocity.

## 1. Feature dependency graph

```
M0 Foundations (decision gates, toolchain, harness fixes — TD-05/06/07/13/15, golden discrepancy)
 └─► M1 Host platform (threaded dispatch G-03 · schema v2 + migration · library/search/facets · stats · media server spike+build)
      ├─► M2 Extension platform (TS/esbuild bundles, shared services/components, design tokens, panel surface shell)
      │    ├─► M3 Download manager + Overview on new platform (MOD-01/02 port)
      │    ├─► M4 Library + Player + Intelligence (MOD-03/04/05)      [needs M1 media+library, M2]
      │    ├─► M5 Studios (MOD-06/07: retag/process/reanalyse jobs)   [needs M1 jobs, M4 track detail]
      │    ├─► M6 Assistant (MOD-08: ai_service + chat UI + cards)    [needs M4 context attach; parallelisable with M5]
      │    └─► M7 Analytics + Settings/diagnostics/export (MOD-09/10) [needs M1 stats; parallelisable earlier]
      └─► Release hardening (RC-01 clean-VM, RC-05 record, pins refresh, AC-X gates)
Evidence track (parallel, gates claims not code): G-07 annotation campaign → any accuracy/promotion claim.
```

## 2. Milestones & effort (person-weeks, ±50%)

| MS | Scope (exit gate) | Estimate | Depends |
|---|---|---|---|
| M0 | Decisions (framework §6-B gate, Chrome floor, signing/licence posture); resolve fast-tier golden failure in pinned env; hash-pin dev deps (TD-13); single-source audio tests (TD-05); checker extension (TD-07). *Gate: decisions recorded in this folder.* | 1–2 wks | — |
| M1 | Threaded/priority dispatch + tests (AC-02.2); schema v2 migration + reconcile-extended (AC-03.5/6); `library.*`/`stats.overview`/`quality` capture (AC-03.x, 05.3, 09.1); media server + token tests (AC-04.3/X.4); Job-Object runtime test (TD-01/AC-X.3) | 4–6 wks | M0 |
| M2 | TS strict + esbuild deterministic bundles (release-gate verified); shared services/components/tokens (UI spec); Side Panel shell + popup/dashboard ports onto services (existing JS suites green against bundles) | 4–6 wks | M0 (M1 in parallel for host contracts) |
| M3 | MOD-01 Overview + MOD-02 Downloads on new platform incl. new job kinds display | 2–3 wks | M1, M2 |
| M4 | MOD-03 Library (search/facets/albums/track detail+intelligence card), MOD-04 Player (owner model, bar, panel controls), MOD-05 quality rendering | 4–6 wks | M1, M2 |
| M5 | MOD-06 Metadata Studio + MOD-07 Audio Studio (jobs, confirm flows, history/revert) | 3–5 wks | M4 |
| M6 | MOD-08 Assistant: `ai_service` (3 providers), configure/status/chat/suggest, action cards, disclosure UX, contract tests (AC-08.x) | 3–5 wks | M4 (M5 parallel) |
| M7 | MOD-09 Analytics charts, MOD-10 settings completion + diagnostics export bundle (AC-10.2) | 2–3 wks | M1 (stats), M2 |
| Release | Freeze: pin refresh (`refresh_tool_lock.py`), full CI, release gate; RC-01 clean-VM run; RC-05 record; docs/CHANGELOG bump (10+ version literals via `check_versions`) | 2–4 wks (elapsed mostly evidence) | M3–M7 |

**Total: ~25–40 person-weeks** (single-dev elapsed with review/evidence ≈ 7–10 months; two devs ≈ 4–6 months). Uncertainty drivers: media-server browser behaviour (spike inside M1, +1–2 wks if loopback-fetch host-permission needed), TS migration surface (M2), AI provider variance (M6 — stub-tested, providers are commodities).

## 3. Decision gates (M0, blocking)

D1 Framework: TS+esbuild zero-framework (recommended, MASTER §6) vs JSDoc-strict fallback — bundles must pass deterministic-zip release gate either way.
D2 Chrome floor 110→114 for Side Panel (any older-Brave users cut off knowingly?).
D3 Signing: pursue RC-06 Option A certificate, or renew Option B for 3.0 (container is sign-last compatible).
D4 FFmpeg: close RC-05 with reviewer particulars, or change posture, or recorded override (again, explicitly).
D5 Media loopback: accept possible `http://127.0.0.1/*` host permission if the M1 spike requires it, or descope player to panel-only `<audio>` via `blob:` (degraded).

## 4. Migration strategy

- **Data:** schema v1→v2 verified-backup migration (DB §7); rollback = restore `.bak` + previous app (installer smart-reuse makes app rollback the existing transactional path). Settings keys verbatim; `bmd.player`/recent-searches are new local keys (no migration).
- **Protocol:** v2-additive (API §9); host-first or extension-first manual upgrades degrade to download-only, never corrupt.
- **Users:** extension ID unchanged → NM registration survives; library files untouched by migration (index rebuild only); assistant config starts empty/disabled.

## 5. Test strategy

| Layer | Where | Gate |
|---|---|---|
| Python unit/integration | existing tiers (fast/standard) + new suites `library/search/stats/media/ai` joining exactly one tier each | CI fast+standard green, pinned env (AC-X.1) |
| JS unit | Node `node --test`, DOM-shim, **against shipped bundles** (TD-05); service-layer tests per surface | CI standard |
| Contract | whitelist parity (extended), AMBIGUOUS-class mutating tests, assistant no-auto-execute grep+runtime tests, media token/oracle tests | CI standard |
| Native | Job-Object runtime reaping (AC-X.3), launcher suites (existing full tier) | CI full |
| Browser E2E | Playwright: panel open, queue→play, studio apply-confirm flows (fake host or real hostcheck) | CI full |
| Evidence | clean-VM package (RC-01), golden parity (existing), search/perf fixtures (10k tracks) | Release gate |

No suite count regression vs 2.7.2 (642 py methods / 181 JS tests baseline, AC-X.7); every new module ships with its suites in the same milestone.

## 6. Risk register

| ID | Risk | P×I | Mitigation (milestone) |
|---|---|---|---|
| R1 | Chrome-floor bump (114) strands older-Brave users | M×M | D2 explicit; document in release notes; floor is Brave's own ~current |
| R2 | Loopback media fetch blocked by browser policy → permission or descope | M×H | Spike first thing in M1; D5 fallback pre-agreed |
| R3 | TS/esbuild breaks deterministic release zip | M×M | Pin tools, fixed flags, release-gate byte-diff check in M2; JSDoc fallback (D1) |
| R4 | Media server becomes local attack surface | L×H | Token+origin+allowlist design (API §7), oracle tests, loopback-only assertion |
| R5 | AI egress surprises users / provider data practices | M×H | Opt-in, first-use disclosure, minimisation, write-only keys (AC-08.x tests) |
| R6 | Assistant action-card path becomes an injection hole | L×H | `requires_confirm` by construction + contract greps; provider output never typed as params without host validation |
| R7 | Library reconcile cost on huge folders stalls startup | M×M | Incremental (size/mtime) reconcile; budgeted maintenance loop (existing hourly pattern) |
| R8 | Scope creep from 10 modules in one release | H×M | Milestone gates; M3→M7 each shippable-behind-feature-presence (health flags) if schedule forces a 3.0.0/3.1 split |
| R9 | RC-01/RC-05 evidence again waived without record | M×M | AC-X.5/X.6 make waivers explicit recorded decisions, default = block |
| R10 | yt-dlp/YouTube drift mid-programme | H×M | Pin refresh at freeze (existing runbook); diagnostics hints already guide repair |

## 7. Release strategy

Unchanged machinery (online-only installer, pinned tools, deterministic build, artifact allowlist, `signed:false` unless D3 flips): freeze → refresh pins → full CI (all tiers + CodeQL) → release gate (`--require-pinned`, clean tree) → RC-01 clean-VM + RC-05 record → tag + GitHub Release with SHA256SUMS → in-tree `dist/` rebuilt (never stale, TD-14). Version bump touches the 10+ literals via the existing checklist/`check_versions` enforcement. Rollback: GitHub release remains; installer downgrade-guard requires `--allow-downgrade` (existing) — communicate in notes.

## 8. Explicit non-goals (3.0)

No desktop shell; no accounts/server/sync; no multi-worker concurrency; no non-YouTube sources; no research-module promotion without human labels (G-07); no gapless/ReplayGain playback; no in-app shortcut remapper; no offline installer.
