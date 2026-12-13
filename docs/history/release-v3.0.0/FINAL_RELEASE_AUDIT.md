# BMD 3.0.0 — Final Independent Release Audit

**Auditor role:** independent principal release auditor (did not implement the release candidate)
**Date:** 2026-12-13 · **Branch:** `release/3.0.0` · **Code commit:** `3768d92737805bb44eda4e6bc38db67e36464ee9` (on `293a0e3`, base `2dbf1f0` v2.7.2)
**Restrictions honoured:** no production code modified by this audit, no tag created, nothing published, no GitHub settings changed.

## DECISION: APPROVED WITH EXPLICITLY ACCEPTED RISKS

BMD 3.0.0 is approved to advance to publication **only after** the conditions in §9 are met and the release owner signs the accepted risks in the decision record (§10). No blocker or critical defect is open. This is not a plain APPROVED: clean-machine install evidence (RC-01), FFmpeg legal particulars (RC-05), remote-CI confirmation, and one environment-suspect test failure remain open items that a plain approval would conceal.

---

## 1. Source — PASS

- Branch `release/3.0.0` exists locally, 3 commits over `main` (`293a0e3` code, `3768d92` audit fixes, docs commits); tree clean at audit time except this audit file itself.
- All 15 gate version literals + setup numerics read **3.0.0** (independently executed `check_versions`/`check_identity`/`check_extension`/`check_lock(require_pinned=True)` — pass); zero `2.7.2` strings in shipped `app/` payload (zip scan).
- `audio_core.py` diff vs `2dbf1f0` is **empty** — production BPM/key behaviour provably preserved.
- No TODO/FIXME/NotImplemented stubs in shipped code (only benign placeholder-artist/unreadable-row handling). No secrets in tracked files (pattern scan + gitleaks over 76 commits: no leaks). Research modules present in tree but excluded from payload by `RESEARCH_ONLY`.
- Manifest decoded from the shipped zip: MV3, version 3.0.0, permissions exactly `{storage, contextMenus, notifications, alarms, nativeMessaging}`, YouTube-only host permissions — no creep.

## 2. Functionality — PASS with one documented scope gap

- All 8 dashboard pages wired (nav ↔ sections ↔ router); popup, content script (watch + YouTube-Music shadow host), SW, player (dashboard bar + popup mini), library, studios, intelligence, assistant, DJ, analytics all reachable with live call sites. Programmatic cross-reference: **49 host methods = 49 SW-whitelisted**, every method has a UI caller (after Prompt 10 dead-method removal), import-time registry invariant holds.
- **Side Panel is absent** (no permission, key, or code anywhere) — honestly disclosed in release notes; classified scope gap F-06, not a hidden incompleteness.
- No placeholder functionality is represented as complete; experimental surfaces are labelled (browser preview, cleanup op, fingerprint heuristic).

## 3. Testing — PASS (local evidence), one confirmation owed

| Layer | Evidence (recomputed/observed this audit) |
|---|---|
| Python unit/integration (fresh checkout) | 424 tests OK incl. launcher-native (673 internal checks) |
| Installer/setup/manage | 97 + 54 OK at 3.0.0 |
| JavaScript | 203/203 across 9 suites |
| Browser (Chromium + actual Brave) | 14 ok / 4 helper-state skips / 0 fail in **each**; all 8 pages × 3 widths; SW restart recovery; zero console errors |
| NM/database/security | protocol contract, migration, quarantine, media-token, AI-privacy suites green |
| Detector preservation | 82 detector tests green; empty `audio_core` diff |

Count note: a def-count sums to 263 for the combined Python run vs 270 reported by the runner — fully explained by `RangeAbuseTests(MediaServerTests)` re-running 7 inherited tests; not a discrepancy of substance.

## 4. Installation — PASS at engine level; clean-machine evidence accepted as risk

Temp-root transactional install/repair/uninstall/upgrade suites green; built installer `/SELFTEST` rc=0; `/EXTRACT` payload inspected (41 files, correct modules, no leaks). **Not executed:** GUI/silent install on a clean Windows, real-HKCU registration, in-place upgrade of this machine's 2.7.2 install (declined: everyday-config policy). → Risk R-1.

## 5. Security & legal — PASS with accepted lows

Independent security pass: **no critical/high/medium findings open.** Two mediums from Prompt 10 (unbounded AI response read; artwork-URL private-host fetch) verified fixed with regression tests. Remaining LOWs (DNS-rebinding TOCTOU residual, gate-phrase blind spot, orphan-row hygiene now fixed, AI https-to-private-endpoint by design) are dispositioned in the defect register. Verified safe: argv-only subprocesses via pinned tools, parameterised SQL (formatted SQL only from whitelists), `bmdfs` boundaries on every file op, loopback token media server (wrong-token/unknown-track both 404), AI key write-only and never logged/returned, confirm-only AI actions, no `innerHTML` anywhere in extension JS.
Licences: `THIRD-PARTY-NOTICES.txt` covers all 5 pinned tools at exact versions; NO new shipped dependencies in 3.0 (stdlib + first-party only; `tools.lock.json` byte-identical to baseline). FFmpeg GPLv3 source offer ships; **legal confirmation particulars remain owed (RC-05)** — no clearance is claimed anywhere in the release docs. Signing: artifacts are **NotSigned** (verified via Authenticode + `signed:false`), consistent with RC-06 Option B and disclosed in README/SECURITY/release notes. → Risks R-2, R-6.

## 6. Release assets — PASS (independently recomputed)

| Artifact | Bytes | SHA-256 (recomputed this audit) |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 419,626 | `7fae38cf049859f0bd7c44acb239b99b3627b2c4991675e4a2c21f71678498aa` |
| `BraveMusicDownloader-extension-3.0.0.zip` | 93,708 | `5e6086aaf9f0f95591133cb330abf89305652c33643a62fd88030391b7b7cccc` |
| `SHA256SUMS.txt` | 206 | `bdf22f097285b571ba96ee802b2cb110b2ee2a04b909d78b86cd673bcabc3891` |
| `release.json` | 1,882 | `cd1c7cf3fa3424cbca76b8260792cf49975da3d933da8b66eba4ac758b32078f` |

All match `SHA256SUMS.txt` and `evaluations/release-3.0.0/provenance.json`; `release.json` records `source_commit 3768d92…` lineage via `293a0e3`, `source_dirty: false`, `signed: false`. Two independent builds from the same commit were byte-identical. SBOM (`sbom.spdx.json`): all 5 lock components at exact versions/hashes + build-only Zig; comment/licence fields corrected after independent review. Release gate in a fresh checkout: **RELEASE READY** (8 pass, 0 blocking, 1 unsigned warning).

## 7. GitHub — VERIFIED via MCP (this audit session)

- Remote branches: `main` @ `2dbf1f0` (protected), dependabot branches, one autofix branch. **`release/3.0.0` is not pushed** — no remote RC branch exists.
- Tags: only `v2.7.2`, `v2.7.1`. **No v3.0.0 tag.** Releases: v2.7.2 + v2.7.1 only. **Nothing has been published.**
- CI: **unverifiable from this session** (gh CLI unauthenticated locally; MCP surface has no Actions reader). No CI run exists for the RC commit (branch unpushed). Local equivalents of every CI tier were executed green in a fresh checkout. → Risk R-3: owner must push the branch, watch CI to green (incl. confirming F-04), *then* tag.

## 8. Findings register

| ID | Sev | Finding | Owner | Required action | Status |
|---|---|---|---|---|---|
| F-01 | High | No clean-machine install evidence (RC-01) | Release Owner | Execute `CLEAN-WINDOWS-EXECUTION-PACKAGE.md` on disposable Windows, or record explicit override at publication | Open → R-1 |
| F-02 | High | FFmpeg GPLv3 legal particulars unrecorded (RC-05) | Release Owner | Record reviewer/date/scope/conclusion, change posture, or explicit override | Open → R-2 |
| F-03 | High | Remote CI never run on RC commit (branch unpushed) | Release Owner | Push `release/3.0.0`, require all tiers green before tagging | Open → R-3 |
| F-04 | Medium | One fast-tier golden failure locally (`key-ext-ambiguous-C-Am`), environment-suspect, unchanged since Prompt 1 | QA Lead | Confirm green in pinned CI (Python 3.12.10 + NumPy); if red there, file detector bug | Open → R-4 |
| F-05 | Medium | Root README prose drift (fixed during audit: release-page label + current-release lines) | — | Done in `3768d92` lineage (README prose) | Closed |
| F-06 | Medium | Side Panel absent (scope gap vs Prompt 2 design) | Product | Schedule own milestone; interim: dashboard-primary documented in release notes | Accepted → R-5 |
| F-07 | Low | Security LOWs: DNS-rebinding TOCTOU residual, stale-phrase gate blind spot, AI https-to-private endpoint by design | Security | Accept; revisit if artwork/AI surfaces grow | Accepted → R-6 |
| F-08 | Low | Stale 2.7.1 artifacts in local `dist/` (gitignored) would fail the artifact gate if published as-is | Release Owner | Rebuild `dist/` from clean tree at publication (procedure verified in Prompt 12) | Open → pre-publication checklist |

## 9. Conditions to advance to publication

1. Push `release/3.0.0`; CI (fast/standard/full/security) green on `3768d92` or its successor — including F-04 disposition.
2. Owner signs §10 accepted risks (R-1…R-6), or closes F-01/F-02 with evidence.
3. Rebuild release artifacts from the exact tagged commit in a clean tree; re-verify SHA256SUMS + `/SELFTEST`; update provenance SBOM commit if the tag commit differs.
4. Tag `v3.0.0` only after 1–3; publish with the prepared notes/guide set.

## 10. Decision record & sign-off

**Decision: APPROVED WITH EXPLICITLY ACCEPTED RISKS** (option 2 of 3). The candidate is reproducible, fully tested locally across every tier, secret-scanned, and honestly documented; the open items are evidence-of-environment and legal-process items, not code defects.

Accepted risks requiring owner signature at publication:
- R-1 Clean-machine install/upgrade/uninstall not yet executed on disposable Windows (RC-01).
- R-2 FFmpeg GPLv3 legal confirmation particulars not yet recorded (RC-05); source offer ships, clearance not claimed.
- R-3 Remote CI has not run on this branch (unpushed); local tier equivalents are green.
- R-4 One environment-suspect golden-test failure to confirm in pinned CI.
- R-5 No Side Panel in 3.0.0; player persistence requires an open dashboard tab.
- R-6 Unsigned artifacts (SmartScreen caveat) per RC-06 Option B.

| Role | Name / signature | Date |
|---|---|---|
| Independent Release Auditor (this audit) | *(signed)* — evidence above recomputed 2026-12-13 | 2026-12-13 |
| Release Owner (accepts R-1…R-6) | ______________________ | __________ |
| QA Lead (F-04 CI confirmation) | ______________________ | __________ |

## Evidence index

- Source: `293a0e3`→`3768d92` on `release/3.0.0`; `git log/diff` vs `2dbf1f0` (114 files, +10,419/−296).
- Artifacts: Temp `bmd-rc2-out1/` (hashes §6); `evaluations/release-3.0.0/{sbom.spdx.json,provenance.json}`.
- Gates: `release_gate.py` READY (main tree + fresh checkout); `build_release.py --gate-only`; gitleaks 8.30.1 clean (76 commits).
- Tests: Prompt 12 fresh-checkout runs (424 Python incl. launcher, 203 JS, browser 18) + this audit's spot reruns (gate, quality/protocol suites, 2 browser tests) — all green at the audited commits.
- Prior independent passes: Prompt 12 release-engineer verification (hashes/SBOM/payload/licences), Prompt 13 source + security agents (this audit) — findings dispositioned in §8.
- GitHub (MCP, this session): branches/tags/releases as §7; `gh` CLI unauthenticated locally (CI status unverifiable here → R-3).

## Addendum 2026-12-13 — final publication audit update

This addendum supersedes §9/§10 conditions where they referred to the pre-polish candidate
(`3768d92`). Final source: polish committed as `a12db55`, test-harness/budget fixes `6de4cfb`,
release-notes completion `f3b2d23`, integrated to `main` by PR #5 merge `6a24024` (tree identical
to `f3b2d23`, verified empty diff). Independent Reviewer D (release-engineering, at `6de4cfb`):
**APPROVED WITH EXPLICITLY ACCEPTED RISKS**, conditional on CI green on the tagged commit and a
clean rebuild with regenerated SBOM/provenance. Both conditions discharged: main CI run
49073471698 (fast/standard/security/full) all success on `6a24024`; clean-checkout build
byte-identical across two runs; `release_gate.py` RELEASE READY; SBOM/provenance regenerated
for `6a24024` and published as release assets. R-3/R-4 closed with evidence; R-1/R-2/R-5/R-6
accepted per `RELEASE_OWNER_DECISION.md`. Annotated tag `v3.0.0` → `6a24024`; public release
verified by re-download (see `PUBLICATION_REPORT.md`).
