# BMD Phase 5 — Release Candidate Engineering, Final Artifact Assurance & Conditional Release Gate

Date: 2026-12-12. **This phase prepared and verified a diagnostic release
candidate. Nothing was published, pushed, tagged, signed, or installed.**
Recommendation (§L): **RELEASE CANDIDATE PREPARED — CONDITIONS OPEN**
(RC-01, RC-02, RC-04, RC-05, RC-06 open; RC-03 verified closed; RC-07
accepted risk). Companion documents:
`RELEASE_CONDITION_REGISTER.md` (authoritative conditions),
`CLEAN-WINDOWS-EXECUTION-PACKAGE.md` (RC-01 executable procedure),
candidate manifest (§E).

## A. Executive summary

- Candidate prepared in an isolated temp directory (repo `dist/` untouched,
  still holds only published 2.7.1): two builds, byte-identical, and
  hash-identical to the Phase 3/4 diagnostic builds — `Setup.exe` 352,550 B
  `2cef8254…`, extension zip 73,767 B `c9dd467b…`.
- All locally closable conditions are closed or evidenced: RC-03 (MR-1
  sentinel) **VERIFIED CLOSED** after widening it following the reviewer's
  M-1 finding (two more test classes pinned; full-discover sentinel
  byte-identical). Version consistency, package contents, license documents,
  and `release.json` honesty independently verified by the release-engineer
  (recomputed hashes, container parse).
- Open by design (owner/external/legal): RC-01 clean-VM real-installer run,
  RC-02 GitHub CI on the pushed commit, RC-04 MR-2 owner acknowledgement,
  RC-05 FFmpeg legal confirmation, RC-06 signing decision. RC-07
  (head-of-line cancel latency, measured Phase 4) is an explicitly accepted
  risk carried as a named Phase 6 item.
- Independent release-gate review: **RELEASE CANDIDATE PREPARED — CONDITIONS
  OPEN** (§K). No Critical/High findings; one Medium (M-1, harness scope)
  fixed before this report; three LOWs dispositioned below.

## B. Verified source state

Branch `main`, HEAD `c98543593330ee6c10c07af0f5d873c685034cc9`, working-tree
`VERSION` 2.7.2, **0 staged, 51 modified tracked, 8 untracked** (registry,
execution package, and this report join the Phase 2–4 files) at phase start;
Phase 5 edits since: `tests/test_release.py`, `tests/test_setup_flow.py`,
`tests/installer_support.py`, `tests/ps/Test-Setup.ps1` (suites re-run after),
`RELEASE_NOTES.md` (one limitation line), docs under `docs/release/`.
Remote unchanged; no tag at HEAD; `dist/` hashes re-verified unchanged at
start and end (`93d4fb55…`/`633bfbf1…`). No `__pycache__` debris at handover
(suites regenerate it despite `PYTHONDONTWRITEBYTECODE=1` in some subprocess
paths; removed after the final runs — builds/gates always ran from a clean
payload state, verified by the payload-debris gate itself).

## C. Condition register

See `RELEASE_CONDITION_REGISTER.md` (authoritative). Summary: RC-01 BLOCKED
(publication-blocking), RC-02 EXTERNAL ACTION REQUIRED (publication-blocking),
RC-03 VERIFIED CLOSED, RC-04 OWNER ACKNOWLEDGEMENT REQUIRED
(publication-blocking by policy), RC-05 LEGAL REVIEW REQUIRED
(publication-blocking), RC-06 DECISION REQUIRED (publication-blocking),
RC-07 ACCEPTED RISK (not blocking, named Phase 6 item, disclosed in release
notes).

## D. Source audit

Version consistency independently re-verified by the reviewer against every
canonical literal (gate-enforced set): all read 2.7.2; remaining `2.7.1`
strings are historical/example/test-corpus references only. Source inventory
matches the payload manifest: 37 payload files (runtime + notices + lock);
tests/scripts/docs/evaluations are never shipped; no secrets or absolute
local paths in payload text (inspection §E). Phase 4 incidents
re-dispositioned: MR-1 containment now covers the whole suite tree
(`Test-Setup.ps1` process-level APPDATA redirect + `InstallBase` +
`ReleaseBuildTests` + `ExtensionContactTests` pins); MR-2 remains pending
owner acknowledgement (RC-04) with no new production-path writes since
(verified: Roaming/Music/Start Menu state unchanged through Phase 5 runs
except the documented WAL sidecars from the read-only inspection open).
No new default-path behavior was introduced in Phase 5 (edits are tests/docs).

## E. Candidate artifact inventory

Isolated output: `%TEMP%\bmd-p5-candidate\run1` and `run2` (outside repo and
outside `dist/`); manifest `RELEASE-CANDIDATE-MANIFEST.json` beside them
(sha256 `4e71c791…`, generated from the files, license fields split into
in-payload vs installed-by-setup per review L-2).

| File | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 352,550 | `2cef82549edb20bb3b0844073f381d60938ee3e528219e0b77bc5f3912ad38ea` |
| `BraveMusicDownloader-extension-2.7.2.zip` | 73,767 | `c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48` |
| `SHA256SUMS.txt` | 206 | `1df15715f3a2dbb53d8f3648f09e65ae3adb5d986a3ccb8cbe3ec014a4825850` |
| `release.json` | 1,881 | `3370964ef481d848610b07874dfa5d9b198f2cddca08049ef87a7ea6bc1cfe87` |

Build: `python scripts/build_release.py --out <dir> --require-pinned --zig
<zig-0.14.1>` from the repo root; venv Python 3.12.10; Windows 11 Pro x64;
`SOURCE_DATE_EPOCH` pinned internally to 1577836800; `release.json` records
`source_commit=c985435…`, `source_dirty=true`, `signed:false`,
`payload_files=37`, extension 20 files. Container parse (reviewer-verified):
`Setup.ps1` + `Application.zip` bootstrap entries hash-valid; PE version
2.7.2; no stray executables/fixtures.

## F. Reproducibility

Build 1 and Build 2 from the same tree state: all four files byte-identical
(`diff` empty, recomputed by both implementer and reviewer). Cross-phase:
Setup/extension hashes also equal the Phase 3-final and Phase 4 diagnostic
builds (payload sources unchanged since; the Phase 4 `release.json` delta
the reviewer noted is fully explained by the journal-fix being inside both
Phase 3-final and Phase 4/5 builds). No nondeterminism observed; nothing was
altered to manufacture matching hashes.

## G. Validation results

| Check | Result (this tree) |
|---|---|
| Python discover (strict) | **690 ran, OK, skipped=3** (Wine class; helper-state browser case), 275 s |
| JavaScript glob | **181/181 pass** |
| Browser (Chromium via discover strict) | included above, 18 incl. restart recovery |
| Browser (real Brave) | **18/18 OK** (Phase 4 run; no browser/helper code changed since) |
| Ruff 0.17.7 | clean |
| Gitleaks 8.30.1 | clean — working tree; git-history scan clean in Phase 4 (67 commits; history unchanged since, HEAD same) |
| Release gates `--gate-only --require-pinned` | PASS (2.7.2) |
| `release_gate.py` on candidate | 7 PASS, git-state FAIL (uncommitted — expected), signing WARN |
| Full-discover Start Menu sentinel | **byte-identical before/after** (47 entries) |
| Artifact inspection (container/zip/manifest/versions) | PASS all checks (§E) |

Not run/blocked here: GitHub-hosted CI (RC-02), clean-VM installer lifecycle
(RC-01). CodeQL evidence at old sha is not candidate evidence (§J).

## H. Installer validation readiness

Already validated (Phase 4): genuine 2.7.1→2.7.2 temp-root engine lifecycle
with seeded preservation, launcher `/SELFTEST`, real Brave NM roundtrip with
a completed real download. Remaining exactly as packaged in
`CLEAN-WINDOWS-EXECUTION-PACKAGE.md`: GUI + silent real-binary install on a
clean disposable Windows, shortcut/ARP/real-registry assertions, genuine
baseline upgrade, uninstall/reinstall on that machine. The package is
ready to execute as-is once an environment is approved; RC-01 stays BLOCKED
until then.

## I. Licensing and signing

**FFmpeg (RC-05, LEGAL REVIEW REQUIRED — no legal conclusion asserted).**
Distributed: `ffmpeg.exe`/`ffprobe.exe` from the GyanD 9.1 essentials zip,
fetched verbatim at install time from the publisher's GitHub release URL and
SHA-256-pinned in `tools.lock.json` (`b9bbbb3a…`); GPLv3 per the bundled
LICENSE (installed to `tools/licenses/`). Source availability: builder README
names upstream commit `74e4393595`, ffmpeg.org downloads, and the Gyan
release page (build configuration + bundled library versions incl. GPL
x264/x265). Delivery today: license+README picks plus BMD-authored
`FFmpeg-SOURCE-OFFER.txt` (§6(d)-style directions next to the binaries) and
the consolidated notices. Uncertain: conveyance characterization for the
download-at-install model; §6 subsection sufficiency; completeness for
bundled GPL libraries and any Gyan-specific build changes (no patches/build
scripts are published beyond the README configuration). Closure evidence
needed: a recorded maintainer/legal decision naming the mechanism (and any
text/bundling changes it directs). **Signing (RC-06, DECISION REQUIRED):**
builds never sign (`signed:false` hard-coded; a pre-signed PE is refused as
build input); signing the finished exe later is supported by the container
design (certificate-table location, pad tolerance — suite-tested) but then
`SHA256SUMS.txt` **and** `release.json` must be regenerated by hand.
Option A (sign): approved certificate, controlled environment, RFC 3161
timestamp, verify with signtool, regenerate sums/manifest; signed builds
will differ per signing run (timestamp), so reproducibility claims must be
restated for the signed artifacts specifically. Option B (unsigned):
explicit owner acceptance with the SmartScreen guidance already in the
release notes. Neither is authorized or executed in this phase.

## J. Release documentation

`RELEASE_NOTES.md` (2.7.2) reviewed against the diff and spot-checked by the
reviewer: accurate (shadow-host fix lineage, MB opt-in, fail-closed tools,
notices, head-of-line limitation added in Phase 5). `SECURITY.md`,
`README.md` (344 KB measured), `CHANGELOG.md` 2.7.2 section, app README, and
the Phase 2–4 reports are consistent; historical documents were not rewritten
beyond current-state corrections recorded at the time. Known limitations in
the notes match §I/§G realities (unsigned, no clean-VM claim, no audio
accuracy claim, SW idle manual check still pending).

## K. Independent review

Release-engineer review (read-only, recomputed hashes, parsed containers):
**RELEASE CANDIDATE PREPARED — CONDITIONS OPEN** — agrees with §L.
Findings: **M-1 (Medium)** RC-03 scope — two additional Layout classes could
reach the ambient Start Menu via uninstall; fixed by pinning APPDATA in
`ReleaseBuildTests`/`ExtensionContactTests` and re-verifying with a
full-discover sentinel (byte-identical). **L-1** manifest cited this report
before it existed — resolved by writing it; **L-2** license field split
(payload vs installed-by-setup) — regenerated; **L-3** stale in-repo `dist/`
— already warned in §N/RC-02 context, repeated here: never publish from it;
**L-4** head-of-line had no register row — added as RC-07 ACCEPTED RISK.
No Critical/High findings; RC-03's underlying sentinel evidence, package
contents, signing mechanics, and release-note claims all verified.
Test-count/CI-history items remain implementer-reported where the reviewer
did not re-run suites (read-only brief), as labeled in §G.

## L. Final release recommendation

**RELEASE CANDIDATE PREPARED — CONDITIONS OPEN.** The candidate is auditable,
reproducible, and honestly labeled (dirty-tree diagnostic, unsigned, not
published). Publication remains blocked on: RC-01 clean-VM execution, RC-02
CI green on the pushed candidate commit, RC-04 owner acknowledgement,
RC-05 legal confirmation, RC-06 signing decision; plus MR-2's record and a
clean-tree rebuild at publish time (never from the stale in-repo `dist/`).
This is not permission to publish, push, tag, sign, or deploy.
