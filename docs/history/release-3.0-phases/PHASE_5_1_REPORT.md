# BMD Phase 5.1 — Owner Decisions, External Conditions & Release Authorization Preparation

Date: 2026-12-12. **No commits, pushes, tags, signing, releases, production
installs, or system changes were made.** Every condition below remains in
exactly the state its authorized closer left it; this phase manufactured no
approvals.

## 1. Outcome

The Phase 5 candidate was re-verified intact, the condition register was
completed (RC-07 risk record + status-change log), and every owner/external
decision is packaged for action: MR-2 acknowledgement (RC-04), FFmpeg legal
brief (RC-05), signing decision (RC-06), clean-Windows execution package
(RC-01, unchanged in substance, hashes refreshed), GitHub CI owner execution
(RC-02). The independent reviewer found one Medium documentation defect
(FFmpeg brief §8 overstated payload contents) — corrected with primary-source
evidence before this report — and confirmed the dashboard recommendation.

**Recommendation: CONDITIONS STILL OPEN — PHASE 6 NOT READY**
(identical to the dashboard §E and the independent reviewer).

## 2. Verified starting state

HEAD `c98543593330ee6c10c07af0f5d873c685034cc9`, branch `main`, working-tree
`VERSION` 2.7.2, 0 staged, 51 modified, 8 untracked at phase start (11 by
report time with the Phase 5.1 documents). Remote unchanged, no tag at HEAD,
repo `dist/` still only published 2.7.1 (hashes re-verified). Candidate in
`%TEMP%\bmd-p5-candidate\` re-verified at phase start and end: both run dirs
byte-identical, all hashes equal to the Phase 5 record, manifest consistent
(regenerated once in Phase 5.1 only to split its license field per review
L-2 — artifact hashes unchanged: manifest `4e71c791…`). Nothing in the
candidate was overwritten.

## 3. RC-03 — MR-1 final verification (VERIFIED CLOSED, retained)

Re-inspected against current code: `Test-Setup.ps1` redirects `$env:APPDATA`
to scratch before dot-sourcing Setup.ps1 (line ~66); `InstallBase`,
`ReleaseBuildTests`, and `ExtensionContactTests` each pin APPDATA to temp
(sink-traced by the reviewer: `Layout.start_menu` is only deleted by
uninstall, read-only elsewhere); **Phase 5.1 additionally pins APPDATA
suite-wide in `tests/support.py`** at import (review F-2). Sentinel evidence,
all on this tree: subset run 160 OK with byte-identical real Start Menu
(Phase 4); full-discover sentinel 690 OK (Phase 5); Phase 5.1 subset re-run
168 OK byte-identical; Phase 5.1 **full-discover sentinel 690 OK
(skipped=3), Start Menu byte-identical before/after** (47 entries).
One environmental note: the extracted temp Zig toolchain vanished between
Phase 5 and 5.1 (cause undetermined; zip intact) — restored from the
hash-verified archive (SHA-256 re-checked) before the final sentinel run;
this affected only this workstation's test environment, never the candidate.
No harness change has occurred since the last sentinel run.

## 4. RC-04 — MR-2 acknowledgement package

`MR-2_OWNER_ACKNOWLEDGEMENT.md` separates verified facts (what was written,
where, when), agent conclusions (removals and intact-state checks), reviewer
position, and residual uncertainty (unreconstructible stamp/library bytes,
shown data-equivalent). It contains a bounded, adoptable acknowledgement
wording with an unfilled decision field. Independent review: faithful, no
minimization found; no acknowledgement exists anywhere in the tree.
Status: **OWNER ACKNOWLEDGEMENT REQUIRED**. Blocks publication (policy);
not a functional defect.

## 5. RC-05 — FFmpeg confirmation brief (LEGAL REVIEW REQUIRED)

`FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` is built on primary sources inspected
in Phase 5.1: the hash-pinned Gyan archive itself (SHA-256 re-verified
`b9bbbb3a…`), its GPLv3 text §6(a)–(e), and its README (GPLv3 line, commit
`74e4393595`, full essentials configuration incl. GPL libraries). Review
correction applied: FFmpeg LICENSE/README are **not** payload entries —
they install from the pinned archive; only the notices + source-offer ship
in `Application.zip` (brief §7/§8 rewritten accordingly, matching the
reviewer's container parse). The brief asserts no compliance conclusion and
lists the four confirmations a legal/maintainer reviewer must record.
Package contents were re-verified against the candidate container.

## 6. RC-06 — Signing decision package (DECISION REQUIRED)

`CODE_SIGNING_OWNER_DECISION.md` presents Option A (signed: certificate,
controlled environment, timestamping, verification, regenerated sums +
both `signed` fields, restated reproducibility) and Option B (unsigned:
explicit acceptance + existing disclosure), with an unfilled decision
field. Reviewer verified the mechanics against `build_release.py`
(hard-coded `signed:False`, pre-signed-PE flagging, manual post-signing
regeneration) and the container's certificate-table survival; two wording
imprecisions (per-installer field, refusal attribution) corrected.
Nothing was signed; no certificate was accessed.

## 7. RC-01 — Clean-Windows readiness (BLOCKED)

`CLEAN-WINDOWS-EXECUTION-PACKAGE.md` reviewed against the Phase 4 results
and refreshed hashes; it remains the exact, executable procedure (GUI +
silent, shortcuts/ARP/registry assertions, genuine-baseline upgrade,
uninstall/reinstall, evidence list). No disposable Windows environment
exists on this host and none was created or enabled. RC-01 stays **BLOCKED**
until the owner provides/approves one — package readiness is not closure.

## 8. RC-02 — GitHub CI readiness (EXTERNAL ACTION REQUIRED)

`GITHUB_CI_OWNER_EXECUTION.md` records: current sha/tree state, the four
jobs and exact pins, why run 48948447982 (pre-fix, at `c985435`) is not
candidate evidence, the owner's commit/push steps, how to verify green
(incl. full tier on push/dispatch only, security tier, CodeQL), and failure
handling. Read-only GitHub API confirms no run exists for this tree and
CodeQL/AI-scan succeeded at the old sha. No push was made.

## 9. RC-07 + accepted-risk reconciliation

RC-07 now has a complete risk record (finding, component, severity,
likelihood, impact, mitigation, evidence, residual exposure, release impact,
owner-acceptance requirement, Phase 6 remediation) and a summary-table row;
sections reordered RC-06 → RC-07. **Acknowledgement stance, stated plainly:**
RC-07 acknowledgement is required before *publication*; it does not gate
Phase 6 preparation (which is publication execution). Dashboard §D now
says so explicitly. No other accepted risk changed status; no new risk was
introduced by Phase 5.1 documentation/harness changes (the suite-wide
APPDATA pin was re-validated by the sentinel full run).

## 10. Independent review

Security-auditor challenge review of the complete Phase 5.1 package:
**CONDITIONS STILL OPEN — PHASE 6 NOT READY** (concurs with dashboard).
Candidate hashes independently recomputed — all match; run1/run2 identical;
version consistency PASS; package contents PASS (incl. the F-1 correction
above); RC-03 chain verified with the F-2 latent-trap LOW (fixed by the
suite-wide pin + sentinel re-run); RC-04/05/06 statuses confirmed correct;
signing mechanics PASS with two wording LOWs (fixed). No Critical/High
findings in the candidate; the Medium was documentation accuracy in my own
brief, corrected before this report. Unlisted sidecars `run1.sha`/`run2.sha`
in the candidate parent dir are noted here (benign, created by the Phase 5
comparison step; not part of the release artifact set).

## 11. Deliverables

`PHASE_5_1_OWNER_DECISION_DASHBOARD.md` ·
`MR-2_OWNER_ACKNOWLEDGEMENT.md` · `FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` ·
`CODE_SIGNING_OWNER_DECISION.md` · `GITHUB_CI_OWNER_EXECUTION.md` ·
updated `RELEASE_CONDITION_REGISTER.md` (+ status-change log) ·
this report. Candidate and Phase 5 artifacts preserved untouched.

## 12. Final recommendation

**CONDITIONS STILL OPEN — PHASE 6 NOT READY.** RC-01, RC-02, RC-04, RC-05
and RC-06 each independently block publication and none is closable by
engineering. Phase 6 may begin (as publication execution) only after the
owner records the §B dashboard decisions and supplies the external actions
in `GITHUB_CI_OWNER_EXECUTION.md` / `CLEAN-WINDOWS-EXECUTION-PACKAGE.md`.
