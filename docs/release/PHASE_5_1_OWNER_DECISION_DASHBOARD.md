# BMD 2.7.2 — Owner Decision Dashboard (Phase 5.1)

One-page control document. Detail lives in `RELEASE_CONDITION_REGISTER.md`
and the briefs it references. **Nothing below is pre-answered.**

## A. Current candidate status

- Version **2.7.2** (working tree on `main` @ `c985435…`; uncommitted by design).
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
   recommended wording, decision box.) → currently **OWNER ACKNOWLEDGEMENT REQUIRED**.
2. **FFmpeg (RC-05):** Has the source-offer arrangement been reviewed and
   confirmed by the appropriate legal/maintainer authority?
   (`FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` — primary-source evidence, open
   questions listed.) → currently **LEGAL REVIEW REQUIRED**.
3. **Signing (RC-06):** Choose signed distribution (Option A) or explicitly
   accepted unsigned distribution (Option B).
   (`CODE_SIGNING_OWNER_DECISION.md` — decision field ready.) → currently
   **DECISION REQUIRED**.
4. **Clean Windows (RC-01):** Is an approved disposable Windows environment
   available? (`CLEAN-WINDOWS-EXECUTION-PACKAGE.md` is ready to execute
   verbatim.) → currently **BLOCKED**.
5. **CI (RC-02):** When will you authorize the candidate commit and push?
   (`GITHUB_CI_OWNER_EXECUTION.md` — steps, required green checks, evidence
   to capture.) → currently **EXTERNAL ACTION REQUIRED**.
6. **RC-07:** Owner acknowledgement is requested for the accepted
   head-of-line cancellation-latency risk at publication time
   (register RC-07; disclosed in release notes). Has it been given?
   → currently **ACCEPTED RISK**, acknowledgement outstanding.

## C. External actions (cannot be performed by the coding agent)

Committing/pushing (RC-02 trigger), providing a disposable Windows
environment (RC-01), legal confirmation (RC-05), certificate procurement
and signing (RC-06 Option A), and the final publication authorization
itself. No agent action in Phase 5.1 performed any of these.

## D. Phase 6 prerequisites (publication gate)

All of: RC-01 executed with evidence · RC-02 green on the exact pushed
commit (incl. full tier) · RC-04 acknowledged · RC-05 confirmed ·
RC-06 decided (and executed if Option A) · RC-07 risk acknowledged
(publication-gating acknowledgement; the fix itself is a named Phase 6
item, not a publication prerequisite) · clean-tree rebuild with
regenerated checksums/manifest (never the stale in-repo `dist/`, never the
dirty-tree diagnostic candidate in Temp).

## E. Current recommendation

**CONDITIONS STILL OPEN — PHASE 6 NOT READY**

RC-03 is verified closed and everything locally closable is evidenced, but
RC-01, RC-02, RC-04, RC-05 and RC-06 each block publication and none can be
closed by engineering alone. Phase 6 (publication execution) should begin
only when the owner records the §B decisions and supplies the §C actions.
