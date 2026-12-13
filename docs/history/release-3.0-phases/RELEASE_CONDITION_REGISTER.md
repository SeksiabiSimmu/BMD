# BMD 2.7.2 — Release Condition Register (Phase 5)

Authoritative condition register for the prepared 2.7.2 release candidate.
Statuses allowed: OPEN · IN PROGRESS · VERIFIED CLOSED ·
OWNER ACKNOWLEDGEMENT REQUIRED · EXTERNAL ACTION REQUIRED ·
LEGAL REVIEW REQUIRED · DECISION REQUIRED · ACCEPTED RISK · BLOCKED.
A condition is closed only on the evidence stated; mention in a report is
not closure.

| ID | Condition | Status | Blocks candidate prep? | Blocks publication? | Owner action? |
|---|---|---|---|---|---|
| RC-01 | Clean-VM real-installer validation (GUI + silent, shortcuts, ARP, registry) | **BLOCKED — publication overridden by owner (2026-12-13)** | No | No (owner override; NOT validated) | None for publication — override recorded (see log); execution remains owed |
| RC-02 | GitHub CI green on pushed candidate commit (incl. full tier) | **VERIFIED CLOSED** (2026-12-13) | No | No | None — run 49037472718 green (see log) |
| RC-03 | MR-1 harness containment (Start Menu sentinel) | **VERIFIED CLOSED** | No | No | None (re-verify if harness changes) |
| RC-04 | MR-2 accidental-run disposition acknowledged | **VERIFIED CLOSED** (2026-12-13, questionnaire-recorded) | No | No | None — acknowledgement recorded (provenance in MR-2 doc) |
| RC-05 | FFmpeg GPLv3 source-offer legal confirmation | **LEGAL REVIEW REQUIRED — publication overridden by owner (2026-12-13)** | No | No (owner override; NOT legally confirmed) | None for publication — override recorded (see log); particulars remain owed |
| RC-06 | Code-signing decision recorded (signed vs accepted-unsigned) | **VERIFIED CLOSED** — Option B (2026-12-13, questionnaire-recorded) | No | No | None — unsigned explicitly accepted (provenance in signing doc) |
| RC-07 | Dispatch head-of-line cancellation latency | **ACCEPTED RISK — ACKNOWLEDGED** (2026-12-13) | No | No | None — acknowledged by owner 2026-12-13 (see log); fix remains a named future item |

## RC-01 — Clean-VM real-installer validation

- **Requirement:** On a clean disposable Windows 10/11 x64 (snapshot before,
  discard after): real `Setup.exe` GUI install, silent install (`/S`),
  shortcut creation, ARP (Programs & Features) entry, real HKCU Native
  Messaging registration assertions, genuine 2.7.1→2.7.2 upgrade with seeded
  data, uninstall (preservation + cleanup assertions), reinstall. Exact
  executable package: `CLEAN-WINDOWS-EXECUTION-PACKAGE.md`.
- **Rationale (Phase 4):** the real binary lifecycle cannot be isolated
  per-process (FS roots redirectable via env, registry hive is not); running
  it on the owner's host would be a production install.
- **Evidence today:** engine-level temp-root lifecycle PASS (Phase 4 P4-02/
  03/09/10, CONDITIONAL PASS rows), launcher `/SELFTEST` PASS, mocked
  Setup.ps1 harness green. None of that exercises the GUI, real shortcut
  creation, real ARP writing, or real-HKCU registration/removal.
- **Closure criteria:** executed package with captured evidence (Install.log,
  registry exports before/after each leg, shortcut targets, ARP presence/
  absence, seeded-data hashes) attached to the Phase 6/final report.
- **Who closes:** owner provides environment; operator executes.
- **Next action:** owner approves disposable Windows (VM snapshot or Sandbox).
- **Override (2026-12-13):** publication proceeded under explicit owner
  override ("Publish") without this validation being executed — the
  requirement remains unmet and is **not** claimed as satisfied (see log).

## RC-02 — GitHub CI green on the candidate commit

- **Requirement:** after the owner commits this tree and pushes `main`, the
  `CI` workflow's fast + standard + full tiers and the `security` job pass on
  that exact commit sha (full tier runs on push, not PRs); CodeQL default
  setup also passes on the same commit.
- **Evidence today:** no run exists for this tree (last CI run at `c985435`,
  48948447982, is the pre-fix standard-tier failure; CodeQL + AI scan passed
  at that sha). Local equivalents all pass (Phase 5 report §G).
- **Closure criteria:** workflow run URLs/conclusions for the pushed sha
  recorded in the final report. A local pass is not closure.
- **Who closes:** owner (commit+push); CI infrastructure runs it.
- **Next action:** owner commits/pushes; then record run conclusions.

## RC-03 — MR-1 sentinel verification

- **Requirement:** test harnesses must never write into the owner's real
  Start Menu (or profile) — the guarantee MR-1 protects.
- **Finding (Phase 4 review):** `tests/ps/Test-Setup.ps1` in-process blocks
  created real shortcuts under `%APPDATA%\Microsoft\Windows\Start Menu`
  (mocked engine, unmocked `New-Shortcuts`, ambient APPDATA), and engine
  uninstall in tests targeted the ambient Start Menu folder.
- **Fix (Phase 4, in tree):** harness-process APPDATA redirect to scratch in
  `Test-Setup.ps1` (line ~63) and in `InstallBase` (`installer_support.py`,
  saved/restored), so `Layout.start_menu` and shortcut creation land in temp.
- **Evidence:** sentinel run after the fix — full `test_setup_ps +
  test_installer` run (160 tests OK) with the real Start Menu tree listed
  (47 entries, names+sizes+mtime ticks) before and after: **byte-identical,
  zero changes**. Real Start Menu currently contains no BMD folder.
- **Review correction (Phase 5):** the independent reviewer found two more
  classes constructing `Layout` under ambient APPDATA and calling uninstall
  (`ReleaseBuildTests`, `ExtensionContactTests`) outside the original
  sentinel scope. Both now pin APPDATA to their temp roots (same pattern),
  and a **full-discover sentinel** (690 tests) re-verified the real Start
  Menu byte-identical before/after. Closure scope is the whole suite tree.
- **Phase 5.1 hardening (review F-2):** `tests/support.py` now pins APPDATA
  to a throwaway root at import time for the entire suite process, so any
  future `Layout` construction is contained by default; the full-discover
  sentinel was re-run after this change (byte-identical).
- **Closure criteria met:** containment in code + sentinel-verified runs
  (subset, full discover, and Phase 5.1 subset re-run) + no harness change
  since the last rerun. **VERIFIED CLOSED** for the current tree; any future
  change to harness path handling reopens it (rerun sentinel).
- **Blocks publication?** No.

## RC-04 — MR-2 accidental production-DB write disposition

- **What happened (Phase 4, P4-24):** a Brave roundtrip host started with
  production default paths (no `BMD_*` redirection) and wrote one test job
  row into the owner's pre-existing `%APPDATA%\BraveMusicDownloader\
  queue.sqlite3`, a contact marker, and two empty Music folders; its startup
  reconcile also rewrote `reconcile-state.json`'s throttle stamp.
- **Disposition taken:** test row/marker/empty dirs removed surgically;
  pre-existing 2 done jobs verified intact; library table empty — consistent
  with the (empty) Music folder post-reconcile; stamp file is regenerated by
  design on any host start and was left as-is. No user music/settings/history
  content was lost (Music folder held no files).
- **Residual risk:** prior library-table/reconcile-state bytes are not
  reconstructible; shown data-equivalent. **Not a product defect** — the
  application's default-path behavior is its designed installed behavior;
  the failure was test-harness isolation, since corrected (env redirection
  is now mandatory in the roundtrip procedure).
- **Recommended owner action:** acknowledge this disposition for the record.
  **Not a functional release blocker** beyond the acknowledgement itself.
- **Status:** VERIFIED CLOSED (2026-12-13; owner acknowledgement recorded in
  `MR-2_OWNER_ACKNOWLEDGEMENT.md` — see log row for RC-04).

## RC-05 — FFmpeg GPLv3 legal confirmation

- **Requirement:** maintainer/legal confirms the distribution mechanism for
  the pinned Gyan FFmpeg 9.1 essentials build (GPLv3 binaries fetched
  verbatim at install time, hash-pinned) satisfies corresponding-source
  obligations — §6(d) directions (current `FFmpeg-SOURCE-OFFER.txt`), a §6(b)
  written offer, bundling source, or another route — including bundled GPL
  libraries (x264/x265 etc.) and any Gyan build-specific changes beyond the
  named upstream commit `74e4393595`.
- **Evidence shipped:** GPLv3 text + builder README (exact commit +
  configuration) install to `tools/licenses/`; offer file gives the commit
  URL, ffmpeg.org, and the Gyan release page. Presence of files is **not**
  claimed as compliance.
- **Closure criteria:** recorded maintainer/legal decision (mechanism +
  any text changes) attached to the release record.
- **Blocks publication:** Yes. **Blocks candidate preparation:** No.
- **Override (2026-12-13):** publication proceeded under explicit owner
  override ("Publish") with no legal confirmation particulars recorded —
  no confirmation is asserted; the owner accepts this risk (see log).

## RC-06 — Code-signing decision

- **Requirement:** explicit recorded decision: Option A (sign — approved
  certificate, controlled signing environment, timestamping, verification,
  regenerated checksums, `release.json` updated) or Option B (unsigned —
  explicit owner acceptance, SmartScreen guidance kept in release notes).
- **Evidence today:** artifacts are unsigned (`signed:false`, build never
  signs); payload container survives Authenticode signing by design
  (PE certificate table location, ≤7-byte pad tolerance, tested).
- **Closure criteria:** decision record (option, rationale, cert/process if
  A) in the release record. Missing certificate is not implicit approval.
- **Blocks publication:** Yes. **Blocks candidate preparation:** No.
- **Decision package:** `CODE_SIGNING_OWNER_DECISION.md` (Options A/B with
  completion fields for the owner).

## RC-07 — Dispatch head-of-line cancellation latency (added Phase 5)

- **Original finding:** Phase 4 measurement (P4-15): single-threaded dispatch
  in `native_host.run()` means a `cancel` frame waits behind any in-flight
  long method. Idle cancel answered in 16 ms; cancel queued behind a
  1,390 ms deep-diagnostics answered at 1,625 ms. Worst case by code:
  preview subprocess timeout 120 s host-side; extension cancel budget 20 s
  (extension then abandons and drops the port; host notices on write).
- **Affected component:** `app/helper/native_host.py` dispatch loop;
  user-visible effect is delayed cancellation only (downloads run on the
  worker thread and are unaffected once the cancel is read).
- **Severity / likelihood / impact:** Low. Likelihood: only when the user
  cancels during a preview/deep-diagnostics/updatecheck. Impact: bounded
  latency confusion, no data risk, no incorrect state (DB-authoritative
  cancel + exactly-once completion verified Phase 3/4).
- **Existing mitigation:** per-method timeouts bound every blocking call;
  extension timeout drops the port and redials (host then exits cleanly on
  the failed write); diagnostics result is cached 30 s.
- **Residual exposure:** up to ~120 s cancel delay behind a hung preview in
  the worst case; ~1–2 s behind deep diagnostics in practice.
- **Release impact:** none blocking for 2.7.2; disclosed in release notes.
- **Owner acceptance requirement:** owner acknowledgement requested at
  publication time (dashboard Q6). **Given 2026-12-13** (final-publication
  questionnaire: "Acknowledge RC-07 now"), superseding the Phase 7
  "Do not acknowledge" selection recorded earlier the same day — see log.
- **Future remediation (named Phase 6 item, not ambient debt):** reader
  thread + bounded dispatch queue, or dispatch long methods on worker
  threads with a write lock — only with the NM test matrix extended first.
- **Status:** ACCEPTED RISK — ACKNOWLEDGED by owner 2026-12-13 (see log).

## Status change log

| Date | ID | Previous → New | Evidence | Reason | By |
|---|---|---|---|---|---|
| 2026-12-12 | RC-03 | OPEN → VERIFIED CLOSED | Phase 4 sentinel (160 tests, Start Menu byte-identical) + Phase 5 full-discover sentinel (690 tests, byte-identical) + Phase 5.1 subset re-run (168 tests OK, byte-identical) | MR-1 containment implemented and sentinel-verified; scope widened after Phase 5 review M-1 (two more Layout classes pinned) | Agent (evidence) + release-engineer review |
| 2026-12-12 | RC-07 | — → ACCEPTED RISK | Phase 4 P4-15 measurement (16 ms idle vs 1,625 ms queued behind deep diagnostics) | Named, bounded, disclosed residual; Phase 6 item | Agent |
| 2026-12-12 | RC-01 | — → BLOCKED | Phase 4 §4.3 isolation analysis (real HKCU not per-process isolatable; no disposable Windows) | Cannot execute without approved disposable environment | Agent |
| 2026-12-12 | RC-02 | — → EXTERNAL ACTION REQUIRED | GitHub API read-only: last run 48948447982 at `c985435` is pre-fix; no run exists for this tree | Owner commit+push required (`GITHUB_CI_OWNER_EXECUTION.md`) | Agent |
| 2026-12-12 | RC-04 | — → OWNER ACKNOWLEDGEMENT REQUIRED | `MR-2_OWNER_ACKNOWLEDGEMENT.md` prepared; no acknowledgement found in tree | Decision belongs to owner | Agent |
| 2026-12-12 | RC-05 | — → LEGAL REVIEW REQUIRED | `FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` (primary-source evidence from the hash-pinned archive) | Legal/maintainer decision required | Agent |
| 2026-12-12 | RC-06 | — → DECISION REQUIRED | `CODE_SIGNING_OWNER_DECISION.md` (Options A/B + decision field) | Owner decision required | Agent |

No other status changes in Phase 5.1. RC-03 was re-verified in Phase 5.1
(sentinel subset re-run: 168 tests OK, real Start Menu byte-identical)
because the Phase 5 review widened its scope; no harness code changed after
that re-verification.

| Date | ID | Previous → New | Evidence | Reason | By |
|---|---|---|---|---|---|
| 2026-12-13 | RC-04 | OWNER ACKNOWLEDGEMENT REQUIRED → VERIFIED CLOSED | Owner acknowledgement recorded in `MR-2_OWNER_ACKNOWLEDGEMENT.md` (Phase 5.2 questionnaire: "I acknowledge as documented", repository owner, 2026-12-13) | Owner explicitly acknowledged the documented P4-24 disposition | Owner (recorded) |
| 2026-12-13 | RC-06 | DECISION REQUIRED → VERIFIED CLOSED (Option B) | Owner decision recorded in `CODE_SIGNING_OWNER_DECISION.md` (Option B unsigned accepted, 2026-12-13) | Explicit owner acceptance of unsigned distribution; artifacts remain unsigned with existing disclosures | Owner (recorded) |
| 2026-12-13 | RC-02 | EXTERNAL ACTION REQUIRED → EXTERNAL ACTION REQUIRED (evidence updated) | CI run 49034448536 on `f0ee945`: fast/security/CodeQL pass, standard fails on the deno assertion (test contract bug, fixed locally in Phase 5.2A, awaiting commit authorization) | Status unchanged; fix verified locally, push not yet authorized for the fix commit | Agent |
| 2026-12-13 | RC-05 | LEGAL REVIEW REQUIRED → LEGAL REVIEW REQUIRED (evidence updated) | Owner indicated confirmation exists but reviewer identity/date/scope/conclusion not present in any project document (brief §Phase 5.2A status) | Cannot record closure without the confirmation particulars | Agent |
| 2026-12-13 | RC-01 | BLOCKED → BLOCKED (evidence updated) | No disposable-environment access details present in tree or supplied materials; the only `.wsb` in evidence is the Phase 36 draft at `evaluations/release/phase36-evidence/bmd-sandbox.wsb`, which requires the admin-enabled Sandbox feature + reboot and maps a currently-empty `dist-rc` — unusable as-is (corrected wording per Phase 6 review) | Still needs owner-provided environment | Agent |
| 2026-12-13 | RC-02 | EXTERNAL ACTION REQUIRED → **VERIFIED CLOSED** | Fix commit `0c30333` pushed with owner authorization; run **49037472718** on that sha completed passing — per-job HTML evidence (fast/standard/security/full each "completed successfully", control-validated against failed run 49034448536) + CodeQL success observed live + workflow badge "passing". Unauthenticated API was rate-limited (403) throughout; web-interface evidence per brief §4 used instead | Owner commit+push done; independent Phase 6 review concurred | Agent + release-engineer review |
| 2026-12-13 | RC-07 | ACCEPTED RISK → ACCEPTED RISK (clarified) | Register/dashboard wording aligned: acknowledgement is required before publication (publication-gating), the fix itself is a named Phase 6 item; acknowledgement not yet given | Owner acknowledgement at publication | Agent |
| 2026-12-13 | RC-02 | VERIFIED CLOSED → VERIFIED CLOSED (re-verified, Phase 7) | Fresh unauthenticated API fetch in Phase 7: run 49037472718 `status:completed, conclusion:success` on `0c30333`; jobs fast/standard/security/full success; CodeQL success. Independent Phase 7 release-engineer review recomputed the same | No contradictory evidence; closure stands on API evidence (stronger than Phase 6 web evidence) | Agent + release-engineer review |
| 2026-12-13 | RC-01 | BLOCKED → BLOCKED (owner authorization recorded, execution sequenced) | Phase 7 live questionnaire: owner selected "Authorize Sandbox + reboot". Fresh host inventory (Phase 7 + independent review): non-admin, `WindowsSandbox.exe`/`vmcompute` absent, no Hyper-V/VirtualBox/VMware; feature state unverifiable without elevation; only `.wsb` is the Phase 36 draft mapping empty `dist-rc`. No feature enabled, no reboot, no validation executed in Phase 7 | Authorization does not create the environment or evidence; execution sequenced after RC-05/RC-07 because legal-directed offer-text changes could alter payload bytes and force re-validation (see Phase 7 report) | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-05 | LEGAL REVIEW REQUIRED → LEGAL REVIEW REQUIRED (Phase 7) | Phase 7 live questionnaire: owner selected "I'll supply particulars" but supplied no reviewer identity/date/scope/conclusion text with that selection; full-tree search in Phase 7 found no particulars (all 6 checklist boxes in the brief remain unchecked) | Selection without particulars is not confirmation evidence; cannot record closure | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-07 | ACCEPTED RISK → ACCEPTED RISK (Phase 7, explicitly not acknowledged) | Phase 7 live questionnaire: owner selected "Do not acknowledge" for the head-of-line cancellation-latency risk. No acknowledgement exists in any document | Acknowledgement absent by explicit owner choice; publication remains gated | Owner (recorded live session) |
| 2026-12-13 | — | Version target corrected (Phase 7) | Phase 7 brief titled the release "2.7.1", but `v2.7.1` is already published (annotated tag `e5f8a5f…` → `0ed142c…`, release assets present, `/releases/latest` = v2.7.1, `/releases/tags/v2.7.2` = 404) and the tree/`VERSION`/candidate/`RELEASE_NOTES.md` are **2.7.2**. Owner selected "Publish 2.7.2 not 2.7.1" | Intended target if gates close is **2.7.2 / v2.7.2**; no tag or release was created in Phase 7 | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-07 | ACCEPTED RISK (explicitly not acknowledged) → **ACCEPTED RISK — ACKNOWLEDGED** | Final-publication questionnaire: owner selected "Acknowledge RC-07 now" after the risk was presented (16 ms idle vs 1,625 ms behind deep diagnostics; worst case ~120 s behind a hung preview; bounded, no data risk, DB-authoritative cancel). This supersedes the Phase 7 "Do not acknowledge" selection recorded earlier the same day (row above, retained for provenance) | Explicit owner acknowledgement recorded; threaded-dispatch fix remains a named future remediation, not a publication prerequisite | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-05 | LEGAL REVIEW REQUIRED → LEGAL REVIEW REQUIRED (publication deferred) | Final-publication questionnaire: owner selected "Defer release until legal review supplies particulars". No particulars (reviewer/authority/date/scope/§6 subsection/conclusion) were supplied; all 6 brief checklist boxes remain unchecked. No legal conclusion asserted; no owner override recorded | 2.7.2 publication remains gated on RC-05 particulars; sequencing: particulars (and any directed offer-text changes) before clean-tree rebuild and RC-01 execution | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-01 | BLOCKED (authorization recorded, execution sequenced) → BLOCKED (sequence re-authorized, execution deferred) | Final-publication questionnaire: owner re-authorized the post-rebuild sequence (elevated Sandbox enable + one reboot + `CLEAN-WINDOWS-EXECUTION-PACKAGE.md` on final bytes). Execution deferred until RC-05 closes and a clean-tree 2.7.2 rebuild exists, per Phase 7 reviewer sequencing; this session is non-admin and no feature was enabled and no reboot performed | Authorization recorded; RC-01 evidence can only be produced on final post-rebuild bytes | Owner (recorded live session) + Agent |
| 2026-12-13 | — | No 2.7.2 publication (final-publication session) | Mimosa L3 Git gate verified absent (plugin removed in Phase 33, absence re-verified Phase 34 and again this session: no plugin cache entry, no config keys, no git hooks) — ordinary commit used, no bypass. Phase 6/7 docs committed for a clean tree (this commit). `v2.7.2` NOT tagged or published: RC-05 deferred and RC-01 unexecuted block it; in-repo `dist/` remains the stale published 2.7.1 set and must never ship as 2.7.2 | Resume at RC-05 particulars → clean-tree rebuild → RC-01 execution → security re-review → publish v2.7.2 | Agent |
| 2026-12-13 | RC-05 | LEGAL REVIEW REQUIRED (publication deferred) → **LEGAL REVIEW REQUIRED — publication overridden by owner** | Owner follow-up instruction "Publish" (2026-12-13) supersedes the deferral selection recorded in this session earlier the same day. No confirmation particulars (reviewer/authority/date/scope/§6 subsection/conclusion) exist or were supplied; all 6 brief checklist boxes remain unchecked | Owner-directed override only: **not** a legal confirmation and none is asserted; owner accepts the FFmpeg GPLv3 source-offer risk personally; particulars remain owed | Owner (recorded live session) + Agent |
| 2026-12-13 | RC-01 | BLOCKED (sequence re-authorized, execution deferred) → **BLOCKED — publication overridden by owner** | Same owner instruction "Publish" (2026-12-13) supersedes the deferred-execution selection. Clean-Windows validation was not executed (non-admin host; no Sandbox/Hyper-V/VBox; no reboot); engine-level Phase 4 results are not a substitute and no validation is claimed | Owner-directed override only: release ships **without** clean-Windows evidence; execution of `CLEAN-WINDOWS-EXECUTION-PACKAGE.md` remains owed | Owner (recorded live session) + Agent |
| 2026-12-13 | — | v2.7.2 publication proceeds under owner overrides (RC-05, RC-01) | Owner instruction "Publish" after RC-07 acknowledgement (above) and with RC-05/RC-01 explicitly overridden above. Clean-tree rebuild from the committed tree follows this commit; tag `v2.7.2` and the GitHub Release carry these disclosures (unsigned; RC-01 not executed; RC-05 not legally confirmed; RC-07 acknowledged latency risk) | Overrides recorded before build/tag so the release record is truthful at publication time | Owner (recorded live session) + Agent |
