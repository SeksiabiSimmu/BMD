# BMD 2.7.2 — Owner Decision Dashboard (Phase 5.1)

One-page control document. Detail lives in `RELEASE_CONDITION_REGISTER.md`
and the briefs it references. **Updated 2026-12-13 (Phase 5.2):** the §B
questions below carry the owner's recorded answers where given; unanswered
items remain genuinely open.

## A. Current candidate status

- Version **2.7.2** (committed `f0ee945` + fix `0c30333` on `main`, pushed;
  CI run 49037472718 passing — see register RC-02 log).
- Candidate (outside the repo, preserved): `C:\Users\Simon\AppData\Local\Temp\bmd-p5-candidate\`
  — `run1`/`run2` byte-identical, manifest `RELEASE-CANDIDATE-MANIFEST.json`.
  - Setup.exe 352,550 B · `2cef82549edb20bb3b0844073f381d60938ee3e528219e0b77bc5f3912ad38ea`
  - Extension zip 73,767 B · `c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48`
  - `SHA256SUMS.txt` `1df15715…` · `release.json` `3370964e…` (signed:false, dirty:true — honest diagnostic labels)
- Reproducibility: two builds byte-identical; also identical to Phase 3/4 diagnostic builds.
- Independent review (Phase 5): **RELEASE CANDIDATE PREPARED — CONDITIONS OPEN**; hashes recomputed, no Critical/High.

## B. Decisions requiring the owner's input

1. **MR-2 (RC-04):** Do you acknowledge the documented P4-24 disposition?
   (`MR-2_OWNER_ACKNOWLEDGEMENT.md` — facts, removals, residual uncertainty,
   recommended wording, decision box.) → **Recorded 2026-12-13: acknowledged
   as documented** (owner questionnaire); RC-04 VERIFIED CLOSED in the
   register, pending Phase 5.2A independent review.
2. **FFmpeg (RC-05):** Has the source-offer arrangement been reviewed and
   confirmed by the appropriate legal/maintainer authority?
   (`FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` — primary-source evidence, open
   questions listed.) → Owner indicated confirmation exists (2026-12-13
   questionnaire) but reviewer identity/date/scope/conclusion particulars
   are **not in evidence**; RC-05 remains **LEGAL REVIEW REQUIRED** until
   they are recorded (brief §Phase 5.2A status).
3. **Signing (RC-06):** Choose signed distribution (Option A) or explicitly
   accepted unsigned distribution (Option B).
   (`CODE_SIGNING_OWNER_DECISION.md` — decision field ready.) → **Decided
   2026-12-13: Option B (unsigned, explicitly accepted)**; RC-06 VERIFIED
   CLOSED in the register, pending Phase 5.2A independent review.
4. **Clean Windows (RC-01):** Is an approved disposable Windows environment
   available? (`CLEAN-WINDOWS-EXECUTION-PACKAGE.md` is ready to execute
   verbatim.) → Owner indicated availability (2026-12-13) but no access
   mechanism/details are in evidence; Phase 6 host inventory found no
   Sandbox/VirtualBox/VMware/Hyper-V VM reachable from this session →
   remains **BLOCKED** until access is provided.
5. **CI (RC-02):** When will you authorize the candidate commit and push?
   (`GITHUB_CI_OWNER_EXECUTION.md` — steps, required green checks, evidence
   to capture.) → **Done 2026-12-13**: candidate committed (`f0ee945`) and
   fix committed (`0c30333`), both pushed; run 49037472718 completed
   passing (badge + per-job web evidence) — see register log.
6. **RC-07:** Owner acknowledgement is requested for the accepted
   head-of-line cancellation-latency risk at publication time
   (register RC-07; disclosed in release notes). Has it been given?
   → **Recorded 2026-12-13: ACCEPTED RISK — ACKNOWLEDGED** by the owner
   (final-publication questionnaire, superseding the Phase 7
   "Do not acknowledge" selection earlier the same day; see register log).

## C. External actions (cannot be performed by the coding agent)

Committing/pushing (RC-02 trigger), providing a disposable Windows
environment (RC-01), legal confirmation (RC-05), certificate procurement
and signing (RC-06 Option A), and the final publication authorization
itself. No agent action in Phase 5.1 performed any of these.

## D. Phase 6 prerequisites (publication gate)

All of: RC-01 executed with evidence · RC-05 confirmed with recorded
particulars · RC-07 risk acknowledged (acknowledgement gates publication;
the fix itself is a named Phase 6 item, not a publication prerequisite) ·
clean-tree rebuild with regenerated checksums/manifest (never the stale
in-repo `dist/`, never the dirty-tree diagnostic candidate in Temp).
(RC-02 closed 2026-12-13 on run 49037472718 evidence; RC-04 and RC-06
closed 2026-12-13 by owner decision — see register log.)

## E. Current recommendation

**D. BLOCKED — PHASE 6 PUBLICATION NOT READY** (Phase 6 gate review,
2026-12-13)

RC-03, RC-02, RC-04 and RC-06 are verified closed and everything locally
closable is evidenced, but RC-01 (clean-Windows execution environment
unavailable — a technical requirement, not a formality) and RC-05 (legal
particulars absent) block publication. Phase 6 (publication execution)
should begin only when RC-01 is executed with evidence and RC-05 is
confirmed with recorded particulars.
