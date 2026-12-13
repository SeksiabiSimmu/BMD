# BMD Phase 6 — Release Gate Closure & Final Production Readiness Report

Date: 2026-12-13. **No publication, tagging, signing, commits (beyond the
already-authorized Phase 5.2A fix commit `0c30333`), or production installs
occurred in Phase 6.** Documentation edits made during Phase 6 are listed in
§2 and remain uncommitted (commit authorization is a Phase 7/owner action).

## 1. Final recommendation

**D. BLOCKED** (independent reviewer concurs, §11).

RC-02 is now VERIFIED CLOSED on independently checked evidence. RC-03,
RC-04 and RC-06 remain verified closed. RC-07 remains an accepted risk
whose acknowledgement gates publication. Two blockers remain, neither
closable by engineering:

- **RC-01 (technical):** the clean-Windows real-installer validation has
  never been executed — no disposable environment is accessible from this
  session (inventory §4). This is an unexecuted technical requirement, not
  a paperwork formality, which is why the outcome is D rather than B.
- **RC-05 (legal):** FFmpeg confirmation was asserted by the owner via
  questionnaire, but reviewer identity/date/scope/conclusion particulars
  are absent from all evidence; status stays LEGAL REVIEW REQUIRED with a
  concrete checklist (§8) for the confirming authority.

Everything else — candidate integrity, payload equivalence, CI green on the
exact candidate commit, security posture, reproducibility — is verified.

## 2. Initial and final repository state

Initial (verified): HEAD `0c303331c86371065fa998eaa10b05125365dcd4` =
`origin/main`, branch `main`, clean tree except untracked
`PHASE_5_2A_CI_REMEDIATION_REPORT.md`, no tag at HEAD, `dist/` = published
2.7.1 (hashes `93d4fb55…`/`633bfbf1…`), candidate in
`%TEMP%\bmd-p5-candidate\` hash-identical to the Phase 5 record, Serena MCP
still unavailable (no semantic evidence claimed).
Final: HEAD unchanged `0c30333…`; Phase 6 documentation edits uncommitted
(`RELEASE_CONDITION_REGISTER.md`, dashboard, FFmpeg brief checklist — 3 docs
files plus this report untracked); `dist/` untouched; candidate untouched;
no `__pycache__` debris; real Start Menu untouched (sentinel re-verified in
Phase 5.2A; no suite runs in Phase 6 wrote outside temp).

## 3. RC-02 — GitHub CI evidence closure: VERIFIED CLOSED

Run **49037472718** @ `0c30333` (the candidate+fix commit): observed live
during polling (in-progress through the full tier, then completed), CodeQL
("Push on main") completed **success** observed directly, and per-job
conclusions verified via the web UI fallback the brief sanctions:
the run page lists `fast`, `standard`, `security`, `full` each with a
"completed successfully" check icon and zero failure labels, control-validated
against the failed run 49034448536 (whose standard job shows the failed icon
and whose `full` job is absent). The workflow badge for `ci.yml@main` reads
"passing". The unauthenticated REST API remained rate-limited (403, shared-IP
quota) throughout, so per-job API records could not be captured; the HTML
evidence + badge + live poll observation are the recorded chain, and the
independent reviewer reached the same conclusion from his own fetch.
RC-02 closure criteria (recorded run conclusions for the pushed sha) are met.

## 4. RC-01 — Clean-Windows environment investigation: BLOCKED

Read-only inventory this session: Windows 11 Pro 26300 x64, non-admin;
`WindowsSandbox.exe` absent; Hyper-V services stopped/absent (no
`vmcompute`/`vmms`, no `Get-VM` cmdlet, zero VMs registered); no
VirtualBox/VMware installs or VM directories; no `.vhd/.vhdx/.vmx` found;
the only `.wsb` in evidence is the Phase 36 draft
(`evaluations/release/phase36-evidence/bmd-sandbox.wsb`) which requires the
admin-enabled Sandbox feature + reboot and maps a currently-empty
`dist-rc` — unusable as-is. The owner selected "environment available" in
Phase 5.2 but no access mechanism or details are present in the tree or were
supplied. Executing here would mean production-profile installation, which
remains prohibited. **Exactly what is missing:** an approved disposable
Windows environment (snapshot-able VM or Sandbox with network + Brave) and
an access mechanism for this session. The execution package is ready
verbatim (`CLEAN-WINDOWS-EXECUTION-PACKAGE.md`).

## 5. RC-03 / RC-04 / RC-06 / RC-07 re-verification

- **RC-03 VERIFIED CLOSED (stands):** pins present in all harness paths
  (reviewer sink-traced every `Layout` construction and uninstall caller;
  suite-wide pin in `tests/support.py` added Phase 5.1; sentinel runs
  byte-identical post-fix). No harness change since the last sentinel run.
- **RC-04 VERIFIED CLOSED (stands):** acknowledgement recorded verbatim in
  `MR-2_OWNER_ACKNOWLEDGEMENT.md` (questionnaire Q&A quoted, account +
  date 2026-12-13); reviewer concurs at questionnaire provenance standard;
  residual uncertainty is stated in the package, not hidden.
- **RC-06 VERIFIED CLOSED via Option B (stands):** decision recorded;
  artifacts remain unsigned (`signed:false` re-verified); disclosures
  accurate; provenance note honestly records that policy-permission was
  not separately affirmed in the answer text (reviewer: minor gap, not a
  blocker to "decision recorded").
- **RC-07 ACCEPTED RISK (stands, clarified):** register/dashboard now agree
  — acknowledgement is required before publication; the fix is a named
  Phase 6 item (threaded dispatch), not a publication prerequisite.

## 6. Security and integrity audit

Candidate recomputed: Setup `2cef8254…` (352,550 B), extension `c9dd467b…`
(73,767 B), sums `1df15715…`, release.json `3370964e…` — run1 ≡ run2, all
matching the manifest (`4e71c791…`). Payload equivalence proven independently:
container parse of the candidate `Application.zip` yields 37 entries
byte-identical to the committed tree payload — **the Phase 5.2A test-only
fix did not alter any packaged file**, so the Phase 5 candidate remains the
accurate artifact baseline (modulo its dirty-tree diagnostic labeling,
which a publish build must redo clean anyway). Dependency pins: all five
`tools.lock.json` SHA-256s match the verified cache archives. Secrets:
gitleaks working-tree scan clean (95 MB, 2026-12-13); history scan clean in
Phase 4 (history unchanged since — same HEAD ancestry). No new Critical or
High findings in any Phase 6 audit; installer/NM/deletion-boundary posture
is as dispositioned in Phases 3–5.

## 7. Documentation and evidence updates in Phase 6

Register (RC-02 closure + log rows, RC-07 table row + acknowledgement
clarification, `.wsb` wording correction), dashboard (§A/§B/§D/§E refreshed:
RC-02 green, RC-04/RC-06 closed, RC-07 acknowledgement gating publication,
recommendation D), FFmpeg brief (legal-review checklist appended; payload
correction from the Phase 5.2A review already applied), this report.
Historical reports were not modified.

## 8. Legal review checklist (RC-05 closure criteria)

For the confirming legal/maintainer reviewer (`FFMPEG_GPLV3_CONFIRMATION_BRIEF.md`
now carries this as a checkbox list): distribution model confirmed ·
conveyance characterization + §6 subsection named · Corresponding Source
completeness incl. bundled GPL libraries · source-access mechanism +
availability obligation accepted by a named party · offer wording approved
or edits listed · verbatim conclusion recorded. Until evidenced, RC-05
stays LEGAL REVIEW REQUIRED and publication-blocking. No legal conclusion
is asserted by engineering.

## 9. Outstanding owner decisions / actions

1. **RC-01:** provide/approve disposable Windows + access mechanism, then
   authorize execution of the package.
2. **RC-05:** supply confirmation particulars (§8) from the legal/maintainer
   reviewer.
3. **RC-07:** record acknowledgement at publication time.
4. **Publication itself** (Phase 7): clean-tree rebuild from the committed
   tree (never the stale in-repo `dist/`, never the dirty-tree Temp
   candidate), final checksums/manifest, tag + GitHub release under
   Option B unsigned disclosures (or revisit RC-06 if signing is chosen —
   not currently).

## 10. Independent review

Release-engineer challenge review (read-only, recomputed hashes, own HTML
fetch): concurs **D. BLOCKED**; independently verified RC-02 closure on
run-page evidence (stronger than my badge chain), candidate byte-integrity,
payload equivalence, and RC-03/04/06 records; corrected my `.wsb` wording,
RC-07 coherence, and dashboard staleness (all applied above); no Critical/
High product findings. Test-count claims remain implementer-reported where
the reviewer did not re-run suites, labeled as such in §6.

## 11. Condition summary

| ID | Status | One-line basis |
|---|---|---|
| RC-01 | BLOCKED | No accessible disposable Windows; package ready |
| RC-02 | VERIFIED CLOSED | Run 49037472718 green per-job (web evidence) + CodeQL |
| RC-03 | VERIFIED CLOSED | Sentinel byte-identical, pins suite-wide |
| RC-04 | VERIFIED CLOSED | Owner acknowledgement recorded 2026-12-13 |
| RC-05 | LEGAL REVIEW REQUIRED | Confirmation asserted; particulars absent |
| RC-06 | VERIFIED CLOSED (Option B) | Unsigned explicitly accepted 2026-12-13 |
| RC-07 | ACCEPTED RISK | Acknowledgement required at publication |

**Final recommendation: D. BLOCKED** — publish only after RC-01 execution
evidence and RC-05 confirmation particulars exist, RC-07 is acknowledged,
and a clean-tree rebuild is produced. Stopping here; no Phase 7 without
explicit owner authorization.
