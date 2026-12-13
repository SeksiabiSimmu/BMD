# BMD Phase 7 — Final Release Execution & GitHub Publication Report

Date: 2026-12-13. Repository: `C:\Users\Simon\Documents\Antigravity\BMD-main-final`
(remote `https://github.com/SeksiabiSimmu/BMD.git`, public, default branch `main`).

**No publication, tagging, signing, commit, push, Windows-feature enablement, or
reboot occurred in Phase 7.** This report is the explicit BLOCKED outcome the
Phase 7 brief requires when mandatory gates cannot be closed: completed work
preserved, no gate bypassed, no evidence invented.

Labels used throughout: **[verified]** = independently recomputed in Phase 7;
**[owner decision]** = recorded live-session questionnaire selection 2026-12-13
(agent-recorded, no separate signed statement — same provenance caveat as
RC-04/RC-06); **[reviewer]** = independent release-engineer conclusion;
**[doc-reported]** = taken from prior phase reports, not re-run in Phase 7.

## 1. Executive summary

Phase 7 stopped at its Phase 2 gate. Three publication gates remain open —
RC-01 (clean-Windows validation never executed), RC-05 (FFmpeg GPLv3 legal
particulars absent), RC-07 (accepted risk explicitly **not** acknowledged by
the owner today **[owner decision]**). Any one of RC-01/RC-05 alone blocks
publication. **[reviewer]** concurs BLOCKED (§15).

The Phase 7 brief's version target was also wrong and was corrected with the
owner: `v2.7.1` is already the live published release **[verified]**; the
candidate tree is **2.7.2**. The intended target, if and when gates close, is
**Brave Music Downloader 2.7.2 / `v2.7.2`** **[owner decision]** — not created
in Phase 7.

Everything locally verifiable checked out: candidate integrity and payload
equivalence were recomputed byte-for-byte, CI on the exact candidate commit is
green by direct API evidence, and the working-tree secrets scan is clean.
None of that substitutes for the unexecuted Windows validation or the missing
legal particulars.

## 2. Final release decision

**BLOCKED — DO NOT PUBLISH.** Publication is conditional on all of: RC-01
executed with evidence on the final clean-tree build, RC-05 confirmed with
recorded particulars, RC-07 acknowledged (or the named fix landed and
re-verified), a clean-tree rebuild with regenerated checksums, and fixing the
documentation inconsistencies in §16. Phases 3–8 of the brief were therefore
**not executed** (cleanup/commit, rebuild, publication, post-publication
verification); §13 records each phase's disposition explicitly so nothing is
silently skipped.

## 3. RC-01 … RC-07 outcomes

| ID | Status after Phase 7 | Blocks publication? | Basis |
|---|---|---|---|
| RC-01 Clean-Windows validation | **BLOCKED** | **Yes** | §4 |
| RC-02 CI green on pushed commit | **VERIFIED CLOSED** | No | §5 (fresh API evidence) |
| RC-03 MR-1 harness containment | **VERIFIED CLOSED** (stands) | No | §6 |
| RC-04 MR-2 disposition acknowledged | **VERIFIED CLOSED** (stands; doc inconsistency §16) | No | §6 |
| RC-05 FFmpeg GPLv3 confirmation | **LEGAL REVIEW REQUIRED** | **Yes** | §7 |
| RC-06 Code-signing decision (Option B unsigned) | **VERIFIED CLOSED** (stands; minor provenance gap §16) | No | §6 |
| RC-07 Cancellation-latency risk | **ACCEPTED RISK — explicitly not acknowledged** | **Yes, until acknowledged** | §8 |

## 4. Windows testing evidence (RC-01) — none exists; BLOCKED

**[verified]** Fresh host inventory (this session and independently by the
reviewer): Windows 11 Pro 10.0.26300 x64, session **non-admin** (`IsAdmin=False`);
`WindowsSandbox.exe`, `vmwp.exe`, `vmcompute.exe` absent; `vmcompute`/`vmms`
services absent, no Hyper-V enumerable; no VirtualBox/VMware binaries; WSL not
installed. Feature *state* cannot be queried without elevation
(`Get-WindowsOptionalFeature` requires admin), so "disabled" vs "unverifiable"
is honestly recorded as present-but-unreachable. The only `.wsb` in evidence,
`evaluations/release/phase36-evidence/bmd-sandbox.wsb`, requires the
admin-enabled `Containers-DisposableClientVM` feature + reboot and maps
`evaluations/release/dist-rc`, which is **empty** — unusable as-is.

**[owner decision]** The owner selected "Authorize Sandbox + reboot" for RC-01.
Phase 7 did **not** enable the feature or reboot, for the sequencing reasons in
§14 (reviewer-concurred): it cannot clear BLOCKED while RC-05/RC-07 stand, and
legal-directed offer-text changes could change payload bytes, forcing any
validation done now to be repeated on the final build. The authorization is
recorded in the register log; the enablement step itself is an elevated owner
action in any case (this session is non-admin — no agent self-elevation/UAC
bypass was attempted).

No clean-environment test logs exist for 2.7.2. The engine-level temp-root
lifecycle results from Phase 4 are **[doc-reported]** and are not a substitute:
they never exercised GUI install, real shortcut/ARP creation, or real HKCU
Native Messaging registration. The ready-to-execute package is
`CLEAN-WINDOWS-EXECUTION-PACKAGE.md` (9 steps: GUI install, extension/first
use, seeding, genuine 2.7.1→2.7.2 upgrade, silent/idempotent install,
preserve-uninstall, reinstall, failure capture, cleanup).

## 5. CI evidence (RC-02) — VERIFIED CLOSED, re-verified fresh

**[verified]** Unauthenticated GitHub API, Phase 7 (no longer rate-limited):
run **49037472718** on `0c303331c86371065fa998eaa10b05125365dcd4` →
`status: completed, conclusion: success`; jobs `fast`/`standard`/`security`/
`full` all `completed/success` **[reviewer]** (own API fetch); CodeQL "Push on
main" success. This strengthens Phase 6's web-evidence chain (§3 of
`PHASE_6_RELEASE_GATE_CLOSURE_REPORT.md`) to direct API evidence. No local test
counts are claimed in Phase 7; prior local counts (690 discover / 181 JS) are
**[doc-reported]**.

## 6. RC-03 / RC-04 / RC-06 preservation checks

- **RC-03 [verified code presence; sentinel doc-reported]:** APPDATA pins
  present (`tests/support.py` suite-wide pin, `tests/ps/Test-Setup.ps1`,
  `tests/installer_support.py`) **[reviewer]**; no harness file changed since
  `0c30333` (empty `git diff HEAD -- tests/`) **[verified]**. Byte-identical
  sentinel runs remain **[doc-reported]** (reviewer did not re-run suites).
- **RC-04 [doc-reported, reviewer-concurred]:** acknowledgement recorded in
  `MR-2_OWNER_ACKNOWLEDGEMENT.md` (account `SeksiabiSimmu`, 2026-12-13,
  questionnaire provenance caveat stated). No contradictory evidence found.
  Internal inconsistency noted in §16.
- **RC-06 [verified unsigned; doc-reported decision]:** candidate `Setup.exe`
  recomputed **NotSigned** **[reviewer]** via `Get-AuthenticodeSignature`,
  consistent with `signed:false` and Option B. No certificate was bought,
  generated, accessed, or used in Phase 7. SmartScreen/AV-warning absence is
  **not** claimed anywhere.

## 7. Legal review evidence (RC-05) — LEGAL REVIEW REQUIRED

**[verified]** `FFMPEG_GPLV3_CONFIRMATION_BRIEF.md`: §Phase 5.2A status states
no confirmation particulars reached the record; all six Phase 6 checklist
boxes remain **unchecked** (distribution model vs reality; conveyance
characterization + GPLv3 §6 subsection; Corresponding Source completeness
incl. bundled GPL libraries and any Gyan-specific changes beyond upstream
commit `74e4393595`; source-access mechanism + availability obligation accepted
by a named party; offer wording approved or edits listed; verbatim conclusion).

**[owner decision]** The owner selected "I'll supply particulars" in the
Phase 7 questionnaire but supplied **no** reviewer identity, authority, date,
scope, §6 subsection, or conclusion text with that selection, and a full-tree
search found no particulars anywhere **[verified]**. A selection without
particulars is not confirmation evidence. **No legal conclusion is asserted by
engineering, and no details have been invented.** Presence of license files
(`FFmpeg-SOURCE-OFFER.txt`, GPLv3 text, builder README) is not claimed as
compliance. RC-05 remains publication-blocking exactly as in Phases 5.1–6.

## 8. Owner risk acknowledgement (RC-07) — explicitly NOT given

**[owner decision]** The owner selected **"Do not acknowledge"** for RC-07 in
the Phase 7 questionnaire. The documented risk (register §RC-07): single-
threaded NM dispatch means `cancel` waits behind in-flight long methods —
16 ms idle vs 1,625 ms behind deep diagnostics measured (Phase 4 P4-15,
**[doc-reported]**); worst case ~120 s behind a hung preview (host-side
timeout); bounded, no data risk, DB-authoritative cancel. It is disclosed in
`RELEASE_NOTES.md`. Per the register (Phase 6 clarification), acknowledgement
gates publication; the threaded-dispatch fix is a named remediation item, not
a publication prerequisite. **Acknowledgement was not inferred from the
instruction to execute Phase 7, and is recorded here as explicitly declined
for this phase.** This alone would block publication even if RC-01/RC-05
closed.

## 9. Git commit and push details

None in Phase 7. **[verified]** `HEAD = origin/main =
0c303331c86371065fa998eaa10b05125365dcd4` ("fix(tests): correct deno-missing
diagnostics assertion for CI runners"), branch `main`. Remote
`https://github.com/SeksiabiSimmu/BMD.git` (public, MIT detected by GitHub).
Working tree final state: the three Phase 6 modified docs
(`FFMPEG_GPLV3_CONFIRMATION_BRIEF.md`, `PHASE_5_1_OWNER_DECISION_DASHBOARD.md`,
`RELEASE_CONDITION_REGISTER.md` — the last with Phase 7 log rows appended,
§17), two untracked Phase 6 reports (`PHASE_5_2A_CI_REMEDIATION_REPORT.md`,
`PHASE_6_RELEASE_GATE_CLOSURE_REPORT.md`), plus this new untracked report.
`dist/` untouched (ignored by git). No history rewritten, no force-push, no
visibility change — these remain standing prohibitions.

## 10. Release tag

**None created.** **[verified]** No `v2.7.2` tag exists locally or on origin
(`/releases/tags/v2.7.2` → 404). `v2.7.1` is an annotated tag
(`e5f8a5fec3739c142310471abade26fa2d6bcc0c` → commit `0ed142cb…`) and is
already published — it must not be overwritten, and no second "2.7.1" release
may be created. `git describe` at HEAD reads `v2.7.1-3-g0c30333` (no tag at
HEAD).

## 11. GitHub Release URL / downloadable artifacts

**None — no release was created, so there is no release URL or new downloadable
artifact.** The only live release remains
<https://github.com/SeksiabiSimmu/BMD/releases/tag/v2.7.1> with assets
`BraveMusicDownloader-Setup.exe`, `BraveMusicDownloader-extension-2.7.1.zip`,
`release.json`, `SHA256SUMS.txt` **[verified]**. Nothing was uploaded,
replaced, or silently changed.

## 12. SHA-256 checksums (verified facts, not a new release manifest)

Phase 7 created **no** final distribution artifacts and **no** new manifest
(Phase 4 of the brief is gated behind §2). For the record, recomputed hashes:

| Artifact | Bytes | SHA-256 | State |
|---|---|---|---|
| Temp candidate `BraveMusicDownloader-Setup.exe` (run1≡run2) | 352,550 | `2cef82549edb20bb3b0844073f381d60938ee3e528219e0b77bc5f3912ad38ea` | diagnostic, dirty-tree label — **do not publish as-is** |
| Temp candidate extension `…-extension-2.7.2.zip` | 73,767 | `c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48` | diagnostic |
| Temp candidate `SHA256SUMS.txt` | 206 | `1df15715f3a2dbb53d8f3648f09e65ae3adb5d986a3ccb8cbe3ec014a4825850` | diagnostic |
| Temp candidate `release.json` | 1,881 | `3370964ef481d848610b07874dfa5d9b198f2cddca08049ef87a7ea6bc1cfe87` | `signed:false, source_dirty:true` |
| In-repo `dist/BraveMusicDownloader-Setup.exe` | 337,818 | `93d4fb5586b550f9ff7534758f42d144e923f6efe15d2022ea68d750b61323c8` | **stale published 2.7.1 — never publish as 2.7.2** |
| In-repo `dist/…-extension-2.7.1.zip` | 70,896 | `633bfbf1de8630d279dc8f8d24237cae6a1d7bdfe42e4a9e1ddf3ce0b4b86a5a` | stale 2.7.1 |

Payload equivalence **[verified]** (this session + **[reviewer]** independently):
the candidate container parses to `Setup.ps1` + `Application.zip`; the zip
holds **37 entries, every one byte-identical to the committed `HEAD` tree**
(reviewer also matched committed blobs via `git show HEAD:…` and all 20
extension-zip entries). Formal provenance caveat stands: the candidate
manifest binds to `c985435…`, `source_dirty:true`, and requires a publish
build re-run from the committed tree — content equivalence mitigates risk but
does not satisfy that rule, and its `ci_state` field is now obsolete.

## 13. Build environment; Phases 3–6 & 8 dispositions

No build was run in Phase 7. The candidate's recorded build environment
(**[doc-reported]** from `RELEASE-CANDIDATE-MANIFEST.json`): Windows 11
10.0.26300, Python 3.12.10, Zig 0.14.1 (present at
`%TEMP%\bmd-p2-env\zig-x86_64-windows-0.14.1\zig.exe` **[verified]**),
`SOURCE_DATE_EPOCH=1577836800`, command
`python scripts/build_release.py --out <isolated-dir> --require-pinned --zig <zig-0.14.1>`;
dependency pins in `tools.lock.json` (hashes previously verified against the
`.release-cache` archives **[doc-reported]** Phase 6).

| Brief phase | Disposition in Phase 7 |
|---|---|
| 3 — Cleanup & baseline | **Not executed** (gated). Baseline verified read-only (§1, §9); Phase 6 docs preserved uncommitted; no commit authorized/performed. Inventory noted for later: no `.editorconfig`, no `CODE_OF_CONDUCT.md`, no `.github/ISSUE_TEMPLATE/`, no PR template exist — create-or-document decision belongs to the gated Phase 6 doc prep. |
| 4 — Final build & revalidation | **Not executed** (gated). Candidate integrity re-verified instead (§12); a clean-tree rebuild from committed `HEAD` remains mandatory before any publication (`VERSION` is 2.7.2 — do not renumber). |
| 5 — Final security review | **Partial, read-only:** gitleaks working-tree scan clean (95,298,921 bytes scanned, no leaks, 2026-12-13, this session); tracked-file names contain no credential/secret paths; reviewer found no new Critical/High product defects in scope. Full Phase 5 checklist (installer/NM/deletion-boundary re-audit on final bytes) remains **[doc-reported]** from Phases 3–5 and must be re-run on the publish build. |
| 6 — Final documentation | **Not executed** (gated), except this report + register log rows (§17). `README.md`/`RELEASE_NOTES.md` already describe 2.7.2 and unsigned distribution **[verified by inspection]**; final public-repo pass still owed. |
| 7 — GitHub publication | **Not executed** — gates (§2). No commit, push, tag, release, or asset upload. |
| 8 — Post-publication verification | **Not applicable** — nothing published. Existing `v2.7.1` release verified present/accessible via API (§11) [verified]. |

## 14. Security audit results

- Gitleaks (working tree, `--no-git --redact`): **clean**, exit 0 **[verified]**.
- No tracked credential-shaped filenames; `.gitignore` already excludes
  `*.pem/*.key/*.pfx/*.p12`, `.env*`, credential files **[verified by inspection]**.
- Signing: artifacts unsigned by design (Option B, RC-06); candidate PE
  recomputed NotSigned **[reviewer]**. No SmartScreen/AV-absence claim is made.
- No new Critical/High **product** findings **[reviewer]**. The Critical items
  are release-gate/process findings (unexecuted RC-01, unconfirmed RC-05,
  unacknowledged RC-07, dirty-tree candidate provenance, stale `dist/`) —
  publishing now would ship an unvalidated installer under an unconfirmed
  GPLv3 mechanism carrying an unaccepted known risk. Severity not downgraded.

## 15. Independent review

Independent release-engineer review (read-only; own API fetches, hash
recomputation, container parse, host inventory; no files modified by the
reviewer): **CONCUR — BLOCKED (do-not-publish) is correct.** Independently
recomputed: HEAD/origin/tags/version, live `v2.7.1` release + absent `v2.7.2`,
CI run + 4 jobs + CodeQL success on `0c30333`, candidate hashes/run1≡run2,
37-entry payload equivalence vs working tree **and** committed blobs, host
inventory, unsigned state, RC-05 unchecked checklist, RC-07 unacknowledged.
Reviewer sequencing advice (adopted in §4/§14): supply RC-05 particulars and
record RC-07's disposition first; commit Phase 6 docs for a clean tree;
clean-tree rebuild; **then** elevated-owner Sandbox enable + single reboot +
execute the package against the final bytes — validating now risks a wasted
reboot and double validation if legal review directs offer-text changes.
Reviewer did not re-run test suites (read-only); CI API green on the exact sha
is the independent test evidence. Taken-from-docs/premise items are labeled as
such in §§4–8 above.

## 16. Remaining known limitations & documentation inconsistencies

Product/release limitations (unchanged, disclosed in `RELEASE_NOTES.md`):
unsigned distribution (SmartScreen friction; verify SHA-256 from the release
page); RC-07 cancel latency; BPM/key accuracy not human-validated (0 human
labels); online installer requires network for pinned tool downloads.
Process/doc items found in Phase 7 (fix when committing Phase 6 docs — none
is a product defect):
1. Register body §RC-04 (line ~105) still reads "OWNER ACKNOWLEDGEMENT
   REQUIRED" while its table/log say VERIFIED CLOSED **[reviewer]**.
2. At committed `HEAD` the register still shows RC-02 as EXTERNAL ACTION
   REQUIRED; the closure text exists only in the uncommitted working-tree
   diff — commit it (with the Phase 7 rows, §17) before treating the tree as
   the release record **[reviewer]**.
3. Candidate manifest `ci_state`/signing fields are obsolete (pre-RC-02/
   RC-06); superseded by a clean publish build + new manifest. Never publish
   the Temp candidate or the stale in-repo `dist/` set.
4. Missing repo niceties for the eventual public pass: `.editorconfig`,
   `CODE_OF_CONDUCT.md`, issue/PR templates (§13).

## 17. Final repository state & exact unblock checklist

**Final state [verified]:** `main` @ `0c30333…` = `origin/main`; no new commits,
tags, or releases; no feature enabled, no reboot, nothing signed; `dist/`
untouched; Temp candidate untouched. Uncommitted: 3 Phase 6 docs modified
(register additionally carries Phase 7 log rows recording today's RC-01
authorization, RC-05 selection-without-particulars, RC-07 explicit
non-acknowledgement, RC-02 API re-verification, and the 2.7.2 version
correction), 2 untracked Phase 6 reports, and this report
(`docs/release/PHASE_7_FINAL_RELEASE_PUBLICATION_REPORT.md`, untracked).

**To unblock — in order, no step skippable:**
1. **RC-05:** supply the confirmation particulars (reviewer identity/authority,
   date, exact scope per the brief's 6-box checklist, §6 subsection,
   Corresponding-Source completeness incl. bundled GPL libs, verbatim
   conclusion + any conditions) for the record. Any directed offer-text
   change lands **before** the rebuild/validation.
2. **RC-07:** record acknowledgement — or direct the threaded-dispatch fix
   (with extended NM test matrix) — replacing today's explicit
   non-acknowledgement.
3. Commit the Phase 6+7 docs (fixing §16 items 1–2) for a clean tree;
   push only under explicit authorization; confirm CI green on the new sha.
4. Clean-tree rebuild from committed `HEAD` (VERSION stays 2.7.2) → new
   artifacts, checksums, manifest; diff vs the §12 candidate and investigate
   every difference. **Never** the Temp diagnostic candidate, never `dist/`.
5. **RC-01:** elevated owner enables `Containers-DisposableClientVM`, reboot
   once, execute `CLEAN-WINDOWS-EXECUTION-PACKAGE.md` verbatim against the
   final bytes (incl. genuine 2.7.1→2.7.2 upgrade leg); attach logs/exports/
   hashes as evidence. Failure at any step = stop and report FAIL.
6. Re-run the full Phase 5 security review on the final bytes + final
   documentation pass (§13 inventory), then — and only then — tag `v2.7.2`,
   create the GitHub Release "Brave Music Downloader 2.7.2" with unsigned/
   SmartScreen disclosures and SHA-256 checksums, and independently verify
   the published assets (hash-download comparison) before claiming success.

**Final objective status: NOT achieved. Phase 7 outcome is BLOCKED, by gate
evidence and explicit owner decisions recorded above — not by a manufactured
success.** All completed Phase 7 work (fresh verification, register rows, this
report, independent review) is preserved above for whichever session resumes
at step 1.
