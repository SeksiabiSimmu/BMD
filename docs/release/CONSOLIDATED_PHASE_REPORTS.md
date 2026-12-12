# BMD — Consolidated Phase Reports (Phases 2–5.1)

Single-document consolidation of the phase reports and decision packages in
`docs/release/`. **The original files are preserved unchanged** and remain the
authoritative per-phase records; this file reproduces them verbatim (only a
cover page and part separators were added) so the whole Phase 2–5.1 evidence
chain can be read in one place.

- Phase 1 (audit) was delivered in-session on 2026-12-12 and never filed as a
  report; its conclusions are summarized in the Phase 2 report §1–2 and are
  not reproduced here.
- Current status at consolidation: **CONDITIONS STILL OPEN — PHASE 6 NOT
  READY**. Candidate (outside repo):
  `%TEMP%\bmd-p5-candidate\` — Setup.exe `2cef8254…` (352,550 B),
  extension zip `c9dd467b…` (73,767 B), unsigned, `source_dirty:true`
  (uncommitted Phase 2–5 tree on `c985435`). Open conditions RC-01, RC-02,
  RC-04, RC-05, RC-06; RC-03 verified closed; RC-07 accepted risk.
  See `RELEASE_CONDITION_REGISTER.md` (Part 6 below) for the authoritative
  register and `PHASE_5_1_OWNER_DECISION_DASHBOARD.md` (Part 7) for the
  owner decision list.

## Contents

1. [Phase 2 — Remediation Report](#part-1-phase-2---remediation-report)
2. [Phase 3 — Security & Reliability Report](#part-2-phase-3---security---reliability-report)
3. [Phase 4 — Windows Validation Report](#part-3-phase-4---windows-validation-report)
4. [Phase 5 — Release Candidate Report](#part-4-phase-5---release-candidate-report)
5. [Phase 5.1 — Owner Decision Report](#part-5-phase-5-1---owner-decision-report)
6. [Release Condition Register](#part-6-release-condition-register)
7. [Owner Decision Dashboard](#part-7-owner-decision-dashboard)
8. [MR-2 Owner Acknowledgement Package](#part-8-mr-2-owner-acknowledgement-package)
9. [FFmpeg GPLv3 Confirmation Brief](#part-9-ffmpeg-gplv3-confirmation-brief)
10. [Code Signing Owner Decision](#part-10-code-signing-owner-decision)
11. [GitHub CI Owner Execution](#part-11-github-ci-owner-execution)
12. [Clean-Windows Execution Package](#part-12-clean-windows-execution-package)
13. [Phase 35 Windows Validation Plan](#part-13-phase-35-windows-validation-plan)

---

<a id="part-1-phase-2---remediation-report"></a>

# Part 1 — Phase 2 — Remediation Report

*Source file: `docs/release/PHASE_2_REMEDIATION_REPORT.md` (preserved verbatim below).*

---

# BMD Phase 2 — Production Remediation, Security Hardening & Release Engineering

Report date: 2026-12-12. Scope: repository
`C:\Users\Simon\Documents\Antigravity\BMD-main-final`, branch `main`.
**No commits, tags, pushes or GitHub publication were made.** All changes are
uncommitted working-tree modifications plus 4 new files (below). BMD 2.7.2 is a
prepared release *candidate in the tree*; it is not built into the repo's
`dist/` (which still holds the published 2.7.1 artifacts, untouched) and not
published.

Status taxonomy (per `bmd-engineering-workflow`): **Completed and verified** ·
**Completed but not fully verified** · **Blocked** · **Not attempted** ·
**Requires owner/legal approval**. A skip was never counted as a pass.

---

## 1. Executive summary

All Phase 1 P0/P1 remediation items were implemented and validated locally at
version 2.7.2:

- **CI failure root-caused and fixed** (same-step `GITHUB_PATH` bug; reproduced
  exit 1 before / exit 0 after locally; hash verification preserved). A GitHub
  rerun needs a push, which is not authorized — CI-green at 2.7.2 remains
  *completed but not fully verified* until the owner commits/pushes.
- **MusicBrainz is now opt-in** at every layer (extension defaults, store
  defaults, helper gate), preserving stored explicit preferences; 6 new
  regression tests (5 Python + 1 JS) pass.
- **Tool execution is fail-closed**: pinned tools resolve only from the app
  tools folder or the exact manifest-recorded `--reuse-system` path
  (shape-validated per independent security review); diagnostics flags system
  binaries; `taskkill` resolves absolutely with existence validation.
- **Licensing distribution completed mechanically**: consolidated
  `THIRD-PARTY-NOTICES.txt` + `FFmpeg-SOURCE-OFFER.txt` shipped to
  `tools/licenses/`, Deno MIT and yt-dlp Unlicense texts included, extension
  zip now carries BMD's MIT `LICENSE`, release gates enforce all three.
  *Legal sufficiency requires maintainer/legal confirmation* (Section 6).
- **CI security**: hash-pinned gitleaks now scans full history (blocking),
  Ruff blocking in the fast job (tree cleaned: 63 findings → 0), Dependabot
  added, pip-audit advisory; Python/Node exact-pinned; `release.json` records
  `source_commit`/`source_dirty`.
- **Reproducibility verified**: two diagnostic builds from the final tree are
  byte-identical (all 4 artifacts). Full local validation: **Python discover
  644 tests OK (skipped=3) strict mode; JS 181/181; browser suite 17/17 in
  Chromium and 17/17 in real Brave; Ruff clean; gitleaks clean (tree +
  history)**.
- **Independent security review: PASS** (5 LOW findings; LOW-1/2/3/4 and the
  install-masking half of LOW-5 fixed in-diff and re-tested; transitive-hash
  pinning remains an accepted residual).

Phase 35 real-Windows validation remains **blocked** (no disposable Windows;
owner approval required) — a complete executable plan is prepared in
`docs/release/PHASE35-WINDOWS-VALIDATION-PLAN.md`.

## 2. Verified starting baseline

Re-verified before any change (unchanged from Phase 1): `main` @
`c98543593330ee6c10c07af0f5d873c685034cc9`, `VERSION` 2.7.1, working tree
clean, tag `v2.7.1` → `0ed142c`, published GitHub v2.7.1 artifacts match the
tag commit (HEAD's shadow-host fix absent), CI run 48948447982 red in
`standard` at the FFmpeg step. Environment probed: Serena MCP still
unavailable (`ERA_NEGOTIATION_FAILED`) — no Serena evidence is claimed;
GitHub MCP verified; `~/.local/bin/python3.12.exe` (uv CPython 3.12.16) is the
working interpreter (bare `python` is the Store stub). Test environment was
restored locally from the repo's own hash-verified `.release-cache` archives
(Python 3.12.10 embed + NumPy 2.5.5 + FFmpeg 9.1 + yt-dlp + Deno, all SHA-256
matched to `tools.lock.json` before use) plus a temp venv (Python 3.12.10,
`requirements-dev.txt`) and hash-verified Zig 0.14.1 — all under `%TEMP%`,
nothing installed system-wide, repo `dist/` untouched.

Delegated scopes (disjoint, read-only): CI diagnosis (`debugger`), licensing
research (`researcher`), independent security verdict (`security-auditor`).
Implementation by the lead agent; one writer per file set throughout.

## 3. Changes made (summary by workstream)

| Workstream | Change |
|---|---|
| P0.1 CI | FFmpeg probe by full path in both tiers; exact Python 3.12.10 / Node 24.24.0 pins; `SOURCE_DATE_EPOCH` env in full job; dev deps from `requirements-dev.txt` |
| P0.2 Version | Count-asserted bump to 2.7.2 across all canonical literals (see §5); strengthened `check_versions` (headers + README URL sweep) |
| P0.3 Licensing | New `THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`; payload → `tools/licenses/`; extension zip gains `LICENSE`; gates in `check_content` + `extension_problems`; uninstaller removes installed license files; `REQUIRED_PAYLOAD` extended |
| P0.4 Privacy | `musicbrainz` default `False` in `common.js`, `store.py`, helper gate; HTML `checked` removed; docs corrected |
| P1.1 Fail-closed | `helper.tool()` rewritten (app copy → shape-validated recorded system path → `MissingTool`); `--reuse-system` warning strengthened; diagnostics system-source issue; absolute validated `taskkill` |
| P1.2 CI security | Gitleaks 8.30.1 hash-pinned, full-history, blocking `security` job; Ruff blocking in fast job; pip-audit advisory (install step blocking); `.github/dependabot.yml` |
| P1.3 Quality | LOG calls at `helper.py` tempo/key + update-check; helper version compare unified to installer semantics + agreement corpus test; JS suites discovered by glob in `release_gate.py` + README; E402/E731/E741/E702/F841/F401 cleanup (63 → 0) |
| P1.4 Docs | `SECURITY.md` (privacy, fail-closed, licenses), `DEVELOPMENT.md` (gates now in CI), `DEVELOPMENT-HISTORY.md` (current-release bullets), `Setup.ps1` comments, README (sizes/status), `CHANGELOG.md` + `RELEASE_NOTES.md` for 2.7.2 |
| P1.5 Reproducibility | `SOURCE_DATE_EPOCH` pinned unconditionally in launcher build; `release.json` gains `source_commit`/`source_dirty`; exact toolchain pins (above) |
| Review fixes | LOW-1 recorded-path shape validation; LOW-2 `.bat` shims gated behind test-only `allow_shims`; LOW-3 taskkill existence validation; LOW-4 gitleaks full history + `persist-credentials: false`; LOW-5 pip-audit install split blocking/advisory |

## 4. Files changed and reasons

Uncommitted at report time: **50 modified tracked files + 4 new files**
(`THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`, `requirements-dev.txt`,
`.github/dependabot.yml`), plus this report, the Phase 35 plan and
`docs/release/` (new directory). Full list is `git status --short` in the
repo. Highlights by reason:

- `app/helper/helper.py` — fail-closed `tool()`, recorded-path validation,
  shim flag, absolute taskkill, two logging additions, unified version
  compare, MusicBrainz gate default, version bump.
- `app/helper/store.py`, `app/extension/common.js`, `popup.html`,
  `dashboard.html` — opt-in MusicBrainz default (no stored-value rewriting).
- `app/installer/installer_core.py` — reuse-system warning, `LICENSE_FILES`
  uninstall cleanup, `REQUIRED_PAYLOAD` + licenses, version bump.
- `scripts/build_release.py` — payload + license gates + header/URL version
  checks + `source_commit()`; `scripts/build_launcher.py` — epoch pin;
  `scripts/release_gate.py` — glob-discovered JS suites; `scripts/perf_baseline.py`
  — semicolon splits.
- `.github/workflows/ci.yml` — §3/P0.1+P1.2+P1.5; `.github/dependabot.yml` (new).
- `tests/support.py` — harness copies real ffmpeg/ffprobe into the fake tools
  folder (copies, never hardlinks: a suite overwrites that file in place and a
  link corrupted the shared binary during Phase 2 validation — caught and
  fixed); `tests/installer_support.py` — fake payload carries the license files.
- Tests: `test_app.py` (+12: privacy 5, tool resolution 10 incl. review fixes —
  net count in §13), `test_setup_flow.py` (version agreement), `test_release.py`
  (header/URL gate, license gate, source_commit, payload budgets re-frozen
  34→37 files / 548806→560805 raw / ext 19→20 files / 72954→73767 zip with
  reasons recorded), `tests/js/shared.test.js` (opt-in), version-pin updates in
  `test_installer.py`, `test_browser.py`, `tests/js/{dashboard,background}.test.js`,
  `tests/ps/Test-Setup.ps1`; Ruff cleanups in suites + evidence harnesses
  (F401 autofix; frozen harnesses preserved via reasoned per-file-ignores in
  `ruff.toml`).
- Version literals: `VERSION`, manifest, helper/native_host/installer_core
  headers+`VERSION`, UA string, `Setup.ps1`, `Uninstall.ps1`, `setup_version.h`
  (+numerics), `setup.manifest`, both READMEs (URLs pinned to v2.7.2 by gate).

## 5. P0.2 — version integrity

Bump applied last, mechanically, with per-replacement occurrence assertions
(35 replacements, all matched expected counts). `build_release.py
--gate-only --require-pinned` passes at 2.7.2, including the new header and
README-URL checks — proven by mutation tests
(`test_header_and_readme_url_version_statements_are_checked` fails the gate on
a stale header or download URL). Historical references (CHANGELOG 2.7.1/2.7.0
sections, version-agreement corpus, "Updated 2.6.1 -> …" PS examples) were
deliberately not rewritten. Published tag/release untouched; no tag created.
Diagnostic artifacts (temp dirs, §12) record `source_commit=c985435…` +
`source_dirty=true` honestly: the commit that will be tagged does not exist
until the owner commits this tree.

## 6. Licensing decisions and unresolved obligations

**Requires owner/legal approval — no legal conclusion is asserted here.**

Verified facts (researcher, hash-verified archives): FFmpeg 9.1 Gyan essentials
is GPLv3; only `ffmpeg.exe`/`ffprobe.exe`/`LICENSE`/`README.txt` are picked;
Gyan's README names the exact source commit
`https://github.com/FFmpeg/FFmpeg/commit/74e4393595` and the build
configuration, but names no Gyan patches/build scripts; the essentials build
statically bundles GPL libraries (x264/x265 etc.) whose sources may also be
required. Deno 2.9.8's zip contains only `deno.exe`; its MIT text (Copyright
2018-2026 the Deno authors) is now reproduced in `THIRD-PARTY-NOTICES.txt`.
Python PSF and NumPy texts survive inside their archives (NumPy's actual
expression is `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`, stated
accurately in the notices, not flattened). yt-dlp is Unlicense (text included).

Implemented mechanism (engineering): notices + source-offer files ship to
`tools/licenses/` via payload (zero installer-logic change beyond the
uninstall cleanup), gated in `check_content`. The offer file gives §6(d)-style
directions next to the binaries (exact commit URL, ffmpeg.org, Gyan release
page). **Decisions reserved for the maintainer/legal:** (1) whether BMD
"conveys" FFmpeg when the online installer fetches Gyan's verbatim pinned zip,
and under which GPLv3 §6 subsection; (2) whether commit-URL directions satisfy
`equivalent access` + indefinite availability, incl. completeness for bundled
GPL libraries and any Gyan build-specific changes; (3) written-offer (§6b,
≥3 years) vs §6d vs bundling source. Existence of the files is **not** claimed
as legal compliance (per brief §6E).

## 7. Privacy changes

MusicBrainz defaults off in all three layers that can originate a lookup:
extension `OPTION_DEFAULTS` (background SW spreads it under stored values),
`JOB_OPTION_DEFAULTS` (native-host dispatch + store enqueue), and the helper's
`job.get('musicbrainz', False)` gate; both pages' HTML `checked` removed.
Migration semantics (verified by tracing persistence, tested): a *stored*
value always wins — popup/dashboard only write storage on an explicit toggle,
job payloads already in the DB are never rewritten — so explicit preferences
survive exactly; only absent values change (true → false). No DB schema
migration was needed or performed. `match_track`'s sole caller is the gated
site; cover fetch is gated on a match result, so a disabled lookup sends
nothing. Regression tests: fresh-default off (JS + Python), stored opt-in
preserved across render and across store reopen, enabled path still matches
(mocked), disabled path never calls the matcher (§13). Graceful failure when
enabled-but-unavailable is `match_track`'s pre-existing internal handling
(unchanged; not re-litigated here). Remaining surface noted by the reviewer:
the YouTube thumbnail fetch for artwork is pre-existing, separate from
MusicBrainz, and unchanged.

## 8. Security improvements

Independent review (`security-auditor`, read-only): **PASS, no Critical/High/
Medium**; areas (a)–(g) all PASS with LOWs below. Fail-closed tool resolution
removes the silent PATH downgrade; recorded system paths are now
shape-validated (absolute local `<name>.exe`, no UNC/relative/script);
`.bat` acceptance is test-only (`allow_shims`, default off — production never
sets it); taskkill resolves absolutely and ignores a poisoned `SystemRoot`
without an existing binary there; the gitleaks job scans full history with
`persist-credentials: false`; pip-audit installation is blocking while the
audit itself is advisory; uninstall license cleanup goes through the existing
`bmdfs` boundary with constant filenames only (fail-closed on junctions).
Nothing weakened: SHA-256-before-use, per-redirect HTTPS revalidation,
deletion boundaries and smart-update re-verification are untouched.

Residual (accepted, from review): `--reuse-system` binaries remain unverified
by design (now recorded, warned, diagnosable, shape-checked); same-user
writability of the install tree is the outer boundary (unchanged);
`tool_env()` still appends ambient PATH after `TOOLS_DIR` for child
sub-tools (pre-existing); dev-dependency transitives float (exact top-level
pins + Dependabot + advisory audit mitigate; `--require-hashes` is a possible
follow-up — LOW-5 remainder).

## 9. Dependency execution changes

`helper.tool()` (helper.py): candidates are `TOOLS_DIR/<name>.exe` (plus
`<name>.bat` only under the test-only shim flag), then the manifest-recorded
system path if present and shape-valid; otherwise `MissingTool` with the
existing repairable message. `--reuse-system` at install time is unchanged in
mechanism (records `owned:false, source:system, path`) but now logs a loud
`WARNING … not verified against the pin`. Diagnostics reports
`source:'system'` issues explicitly. Harness compatibility: suites copy the
real ffmpeg/ffprobe into the fake tools folder; the fake yt-dlp `.bat` shim
resolves inside `TOOLS_DIR` under `allow_shims=True` (test_app Base only;
production configure() call sites: none — defaults apply).

## 10. Code quality improvements

Silent excepts at tempo/key analysis and update-check now log
(`LOG.exception` / `LOG.warning exc_info`) with no new sensitive data (review
confirmed: no titles/query URLs/secrets on either path; local rotating log).
Version comparison unified: helper carries installer-identical
`version_key`/`compare_versions` (documented as kept-identical, pinned by a
225-pair agreement corpus incl. prerelease/build/invalid); unparsable versions
never count as newer (fail-safe). JS inventory is glob-discovered in
`release_gate.py` (the gate now prints the discovered count) and the README
uses the CI glob form. Version gate strengthened (headers + README URL sweep,
mutation-tested). Ruff cleanup: 63 baseline findings → 0 (19 unused imports
autofixed after a re-export check, shipped-code E402/E731 fixed properly,
suite semicolons/ambiguous names/unused vars fixed, frozen evidence harnesses
preserved via reasoned per-file-ignores). No broad rewrites: helper/installer
god-modules remain (documented, out of scope); logging styles still differ
between helper (logging module) and installer_core (callback logger) —
unchanged, noted as residual.

## 11. Documentation changes

`SECURITY.md`: MusicBrainz now accurately opt-in since 2.7.2; PATH-fallback
sentence replaced with the fail-closed model; License section describes the
notices + source-offer files. `DEVELOPMENT.md`: gates paragraph now states
CI-enforced Ruff/gitleaks/pip-audit. `docs/history/DEVELOPMENT-HISTORY.md`:
current-release bullets corrected (2.7.1 published 2026-12-12 from `0ed142c`;
2.7.2 prepared, unpublished) and the license-texts item recorded as addressed
in Phase 2. `Setup.ps1` comments: stale offline/bundled wording corrected
(code paths for the retired layout retained and now labelled as such).
`README.md`: JS glob form, download sizes measured from the diagnostic build
(337 KB), Status paragraph records 2.7.2 local-suite validation and the
still-open clean-VM item. `CHANGELOG.md`/`RELEASE_NOTES.md`: 2.7.2 sections
(written to the brief's honesty rules: no offline claim, no clean-VM claim,
no human-validation claim, unsigned disclosed). Historical documents were
not rewritten beyond those current-state corrections.

## 12. Build reproducibility results

Toolchain: Zig 0.14.1 (hash-verified, as CI), lantern payload deterministic
zip, `SOURCE_DATE_EPOCH` now pinned unconditionally in `build_launcher.py`
(ambient env can no longer change bytes) and set in the full-tier CI env.
Two diagnostic builds from the final tree (`--require-pinned`, separate temp
output dirs per brief §15 — repo `dist/` untouched):

```
BraveMusicDownloader-Setup.exe            345338 bytes  sha256 a7bc02d26382ca3f42ff1f967fc284cbbebd8c6f8f7766e224c632d6989e5bf5
BraveMusicDownloader-extension-2.7.2.zip   73767 bytes  sha256 c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48
SHA256SUMS.txt / release.json              identical across both builds (diff empty)
release.json: version 2.7.2, payload_files 37, source_commit c98543593330ee6c10c07af0f5d873c685034cc9, source_dirty true, signed false
```

Exact pins now: Python 3.12.10 (== shipped embed pin), Node 24.24.0; Zig
0.14.1 hash-asserted as before. `windows-latest` intentionally left floating
(a pinned Windows image ages out; the payload/launcher bytes do not depend on
it given the pinned toolchain above — stated, not hidden). Completeness
claim is bounded: byte-identity verified for two builds on this machine from
this dirty tree; a clean-tree post-commit build is the publish-time check.

## 13. Full test results

Executed locally (venv Python 3.12.10 + `requirements-dev.txt`, temp
ffmpeg/zig/node on PATH, `PYTHONDONTWRITEBYTECODE=1`, strict
`BMD_TEST_STRICT=1` where CI sets it). Nothing below is inferred.

| Suite | Result |
|---|---|
| Python discover (all tiers' modules, one run) | **644 ran, OK (skipped=3)**, 313 s |
| — of which fast tier alone | 236 OK |
| — standard tier alone (`test_app` now 120 incl. +15 Phase 2) | 270 OK |
| — full tier alone (browser/PS/launcher/release) | 135 OK (skipped=3) |
| JavaScript `node --test "tests/js/*.test.js"` (9 suites, glob) | **181 pass, 0 fail** |
| Browser suite vs real Brave (`BMD_TEST_CHROMIUM=brave.exe`) | **17/17 OK** |
| PowerShell harness (in full tier via `test_setup_ps`) | OK (61 dynamic cases) |
| C launcher core + release/container (in full tier) | OK |
| Static gates | check_extension OK; doc-links OK; import-cycles OK |
| Ruff 0.17.7 `check app scripts tests` | **All checks passed** (was 63 findings) |
| Gitleaks 8.30.1 | working tree: no leaks; `git .` history (67 commits): no leaks |
| Release gates `--gate-only --require-pinned` | PASS at 2.7.2 |
| `release_gate.py` on diagnostic artifacts | 7 PASS, 1 FAIL (git state: dirty tree — expected, commits unauthorized), 1 WARN (unsigned) |
| Diagnostic builds ×2 | exit 0, byte-identical (§12) |

Count reconciliation: HEAD inventory 638 predicted Python (577 `def test_` +
61 dynamic PS) + 19 new Phase 2 tests − 13 Wine-class tests behind a
class-level skip = **644** ✓. Skips (3): `test_launcher_wine` class
(needs Wine — absent here and on Windows CI runners), one helper-state-dependent
browser case in Chromium, one further conditional case in the full-tier set.
JS 181 = HEAD 180 + 1 new opt-in test. New Phase 2 tests: Privacy 5 +
tool-resolution/logging 10, version agreement 1, license gate 1,
header/URL gate 1, source_commit 1 (JS +1 separate).

CI itself was **not** rerun (needs a push; unauthorized). Every CI step has a
local equivalent run above except the GitHub-hosted runners and CodeQL
(default-setup, previously green, untouched).

## 14. Outstanding Phase 35 blockers

All seven real-environment items remain outstanding (unchanged from Phase 1;
offline-install item remains moot — artifact discontinued). No disposable
Windows environment exists on this machine and enabling Sandbox/Hyper-V needs
owner approval; BMD was not installed anywhere. Prepared:
`docs/release/PHASE35-WINDOWS-VALIDATION-PLAN.md` (clean online install,
2.7.1→2.7.2 seeded upgrade, NM identity, real Brave round trip, uninstall,
reinstall, preservation, failure recovery, downgrade/rollback, evidence and
cleanup boundaries). Live-machine note from Phase 1 still applies: this host
has no BMD install and no production NM registration, so even the Brave
browser-suite run used Playwright-launched Brave with a temp profile, not an
installed helper chain.

## 15. Known limitations

- Installer unsigned (`signed:false`); SmartScreen expected; integrity rests
  on the release-page `SHA256SUMS.txt` over the same TLS channel.
-review LOW-5 remainder: dev deps exact-pinned without `--require-hashes`;
  transitives float (Dependabot + advisory audit mitigate). Shipped runtime
  unaffected (stdlib + SHA-256-pinned binaries).
- `windows-latest` floats (documented tradeoff, §12).
- Frozen evidence harnesses are Ruff-ignored per-file with reasons (their
  results were not reproduced in Phase 2; audio accuracy still rests on
  synthetic goldens + parity, **0 human labels** — unchanged, disclosed).
- SW-idle real-termination path still lacks a real-browser idle test
  (fake-timer unit coverage only) — carried to Phase 3.
- `installer_core` callback logger vs helper logging module inconsistency
  remains (functional, cosmetic).
- Diagnostic artifacts have `source_dirty:true` — correct for an uncommitted
  tree; the publish build must be re-run from the committed tree.

## 16. Regression risks

- `tool()` shim gating: any out-of-tree harness/file that relied on the PATH
  fallback or on `.bat` fakes without `allow_shims` will now fail closed with
  `MissingTool` (intentional; in-tree suites updated and green).
- `--reuse-system` installs from ≤2.7.1 record the same manifest shape and
  keep working (absolute `<name>.exe` paths); a recorded path that was
  relative would now be refused — no in-tree evidence such records exist.
- MusicBrainz default flip changes behavior for users who never toggled the
  checkbox (absent stored value): matching stops until enabled. Stored
  explicit values are untouched (tested). Release notes call this out.
- Version-compare unification changes helper semantics only for exotic
  (prerelease/invalid) strings; plain `x.y.z` ordering is identical
  (corpus-pinned).
- Payload budgets re-frozen (+3 files): any future payload growth fails the
  tripwire until deliberately re-frozen with a recorded reason.
- CI `security` job is new: gitleaks full-history could flag a future
  committed fixture secret and block — by design; adjust `.gitleaks.toml`
  allowlist deliberately if so.
- Ruff blocking: new code must pass the existing config (line-length 120).

## 17. Remaining P0/P1/P2 issues

- **P0 (publication-blocking, owner actions):** commit + clean-tree rebuild +
  rerun GitHub CI to green at 2.7.2 (standard/full tiers have never run green
  in the tiered workflow); maintainer/legal confirmation of the FFmpeg
  corresponding-source mechanism (§6); signing decision (sign, or explicitly
  accept unsigned + SmartScreen guidance).
- **P1 retained:** `--require-hashes` for dev deps (LOW-5 remainder);
  real SW-idle browser test; helper/installer logging unification if desired.
- **P2:** clean-VM Phase 35 execution (§14); human BPM/key labeling (0/200)
  before any accuracy claim; coverage tooling decision (still none);
  god-module decomposition (helper/installer_core) — explicitly not attempted.

## 18. Recommended Phase 3 scope

1. Owner commits Phase 2; verify GitHub CI `fast`+`standard`+`full`+`security`
   green on the pushed commit; clean-tree rebuild; tag `v2.7.2` only on
   explicit go-ahead and publish with regenerated checksums.
2. Legal confirmation of §6 mechanism; adjust offer file content if counsel
   directs (mechanism is payload-file-only, so this is a text change + gate).
3. Execute `PHASE35-WINDOWS-VALIDATION-PLAN.md` in an approved disposable
   Windows environment (incl. seeded 2.7.1→2.7.2 upgrade and live Brave E2E).
4. Real SW-idle termination test in Brave/Chromium; `--require-hashes`
   evaluation for `requirements-dev.txt`.
5. Signing evaluation (certificate) or formal risk acceptance recorded in
   release notes.

Boundary of this report: Phase 2 ends with a verified engineering baseline
for Phase 3 — **not** a public release. No commits/tags/pushes/publication
were made; published v2.7.1 and repo `dist/` are untouched.

---

<a id="part-2-phase-3---security---reliability-report"></a>

# Part 2 — Phase 3 — Security & Reliability Report

*Source file: `docs/release/PHASE_3_SECURITY_RELIABILITY_REPORT.md` (preserved verbatim below).*

---

# BMD Phase 3 — Security Assurance, Runtime Resilience & Failure-Recovery Engineering

Date: 2026-12-12. Tree: `main` @ `c985435` + uncommitted Phase 2 + Phase 3 work.
**No commits, tags, pushes or publication. Published v2.7.1 and repo `dist/`
untouched. BMD was not installed anywhere; no Sandbox/Hyper-V changes.**
Classifications: PASS (directly verified) · PARTIAL (limited conditions) ·
FAIL (reproducible defect — none left open unfixed, see §4/§5) · BLOCKED
(infrastructure/approval) · UNKNOWN (insufficient evidence).

## 1. Executive summary

Three independent read-only audits (runtime trust boundaries, reliability/
recovery, failure-injection inventory) plus live experiments found the runtime
fundamentally sound — no remotely triggerable Critical/High issue exists — and
**two HIGH demonstrated defects**, both fixed with failing-first regression
tests:

1. **Cancel-while-queued wedge (HIGH, was CONFIRMED-BY-CODE):** a stale
   in-memory cancel event poisoned every later retry of that job into a
   permanent `running` state, blocking deduplication and the history cap.
   Fixed at three layers (DB-authoritative entry check in `process_job`,
   `clear_cancel` on retry dispatch, `running`→`queued` rescue in `finally`).
2. **Corrupt queue DB = permanently dead helper (HIGH):** any unreadable
   database killed host startup forever with no recovery path. Fixed with
   quarantine-and-rebuild (bytes preserved, never deleted), a fail-closed
   migration-backup refusal, corrupt-row placeholders, and harsher
   classification later found by review (page-level corruption).

Plus Medium fixes: NM broken-pipe/recursion crashes, cached-download
size-only trust → SHA-256 markers, two-source cache deadlock → self-heal,
crash-between-commit duplicate → committed-path recovery, invisible analysis
failures → `analysis_error` job field, hash mismatch ignored by
`requirements_ok` → surfaced, runtime tool hash verification (existence-only
→ recorded-hash fail-closed with TTL cache), installer post-commit registry
inconsistency, InstallLock empty-window steal race, journal tamper surface
(key allowlist + value/shape validation), 429 rate-limit handling in the
installer downloader, temp-output symlink planting, PYTHON* environment
injection (helper + launcher scrubbed), deterministic encode/FS-deletion
routing through `bmdfs`.

Independent security re-review: **CONDITIONAL PASS** — no new Critical/High;
its one Medium (page-corruption classification) and eight LOWs were then
fixed in-diff and re-tested (§15). Final validation: **Python discover 690
tests OK (skipped=3, strict), JS 181/181, browser 18/18 in Chromium and in
real Brave (incl. a real browser-restart recovery test), Ruff clean, gitleaks
clean, diagnostic builds ×2 byte-identical.**

Not claimed: clean-VM validation (still BLOCKED, §17), forced SW termination
via CDP (not achieved; idle-survival + restart recovery verified instead),
installer/long-install races beyond the fixed windows (residuals in §18).

## 2. Verified starting baseline

Re-verified at Phase 3 start and unchanged since Phase 2 close:
`main` @ `c98543593330ee6c10c07af0f5d873c685034cc9`, `VERSION` 2.7.1 in HEAD /
2.7.2 in the Phase 2 working tree, **50 modified + 6 untracked, 0 staged**,
published v2.7.1 artifacts hash-identical (`93d4fb55…`/`633bfbf1…` rechecked at
both ends). Phase 2 report and Phase 35 plan read in full. Environment:
Serena MCP still unavailable (no semantic-analysis evidence claimed);
GitHub MCP verified in Phase 2; test execution used the Phase 2 temp
environment (venv Python 3.12.10 + `requirements-dev.txt`, hash-verified
ffmpeg/zig, Playwright Chromium + real Brave) — disposable fixtures only,
real user DB/profile/music never touched. Delegated disjoint scopes:
security-auditor (trust boundaries), general-purpose (reliability audit),
Explore (failure-injection inventory), debugger/researcher roles were
embedded in the audit prompts; final independent review by security-auditor
again (not the implementer).

## 3. Architecture and trust-boundary assessment

Chain: Brave/Chrome extension (popup/dashboard/content) → MV3 service worker
(sole native caller, sender-checked) → Native Messaging (framed JSON over
stdio, browser-enforced pinned extension ID `lliokngbogdlnnjffdfgdjabpmjpobab`)
→ C# `NativeLauncher` (byte pipe forwarder, Job Object `KILL_ON_JOB_CLOSE`,
x64 layout — matches the documented 64-bit-only support) → `native_host.py`
(schema-validated dispatch, singleton lock, worker/watchdog/maintenance
threads) → `helper.py` (single worker; yt-dlp → decode/analyse → encode →
atomic `bmdfs.commit_new_file` → `store.commit_done`) → SQLite
(WAL + synchronous=FULL). Installer: C setup launcher (self-hash container) →
`Setup.ps1` → `installer_core.py` (staged transactional install, journal,
ownership manifest). Trust boundaries are exactly as Phase 2 mapped them;
the effective local boundary is the Windows user session (any same-user
process can speak framed JSON to the launcher — inherent to Native Messaging,
now documented in the audit and `SECURITY.md`'s model).

## 4. Security findings (all dispositioned)

No Critical/High in the Phase 3 audit or re-review. Fixed with tests:
nested-JSON `RecursionError` host crash; broken-pipe host death on reply
(all three write sites); runtime tool execution without integrity check →
recorded-hash verification (TTL-cached, fail-closed, stat-failure closes);
`PYTHONPATH`/`PYTHONHOME`/etc. inheritance into embedded Python (scrubbed in
helper `tool_env()` and in the C# launcher); environment-first `taskkill`
resolution → literal `C:\Windows` first with existence check; predictable
`.processing-*` temp names followable via planted link → O_EXCL claim +
link refusal; `.id3tmp` same issue → claim + refusal; `_HttpsOnly` accepted
port 80 on HTTPS → rejected (archive http→https upgrade retained); installer
journal trusted for arbitrary registry values → key allowlist + value shape
(manifest filename) + directory shape (`app.old-*/app.staging-*`, never the
live app) validation; `InstallLock` empty-window steal + unconditional
unlink-on-exit → fresh-empty refusal + owner-checked release; corrupt-DB
classification missing page corruption (review M1) → all-rows quick_check.
Verified sound (no change): extension-ID chain end-to-end, SW sender checks,
URL canonical-rebuild, argv-only subprocesses (no `shell=True` anywhere),
redirect gating, Lucene escaping, parameterized SQL, `bmdfs` deletion
boundaries, junction-safe commits, PO1.2-era pinning; PowerShell nested
junction deletion probed live — victim survives (safe by runtime proof).
Residual LOWs accepted/documented: hash-cache TTL window (§18), append-only
`tool_env` PATH tail, same-user tamper of install tree/jobs (window of trust
is the user session), cover-art magic-byte acceptance (parser surface is
inherent to ffmpeg/yt-dlp by design).

## 5. Runtime resilience findings

Two HIGHs fixed (above). Mediums fixed: crash between file-commit and
`commit_done` duplicated the output → `committed_path` recorded under lock
immediately after the atomic commit + `_finish_recovered_commit` (OUTPUT-
contained, size+magic+ffprobe-validated) completes bookkeeping on retry
without re-encoding; size-only cache trust → SHA-256 marker (legacy markers
rebuild once); two-source cache deadlock → ambiguous sources purged and
re-downloaded within the retry budget; analysis failure invisibility →
`analysis_error` on the job; hash mismatch invisible to `requirements_ok` →
integrity issue + `requirements_ok=false` (and `tool()` now refuses the
mismatched binary outright, with diagnostics surfacing it as integrity
failure rather than "missing"); disk-full/permission classification →
preflight retained + ENOSPC-classified permanent via existing hints at
attempt 2 (documented behavior pinned, see §7); watchdog blind to
pure-Python wedges → stuck-worker ERROR log (thread-kill would be unsafe;
restart+recovery is the cure); migration proceeding without verified backup
→ refusal (DB untouched, retryable). Concurrency: single worker +
store-lock serialization proved sound; concurrent same-title jobs pinned
(distinct files, both indexed); cancel-during-finalize pinned
(canceled wins, file intact, retry finishes the same file once).

## 6. Native Messaging findings

Live abuse probes (real subprocess, temp roots): valid health, malformed
JSON, oversized prefix, partial frame+EOF, params as list/string, unknown
method, string id, missing method, top-level list, invalid UTF-8, pipelined
frames — every case answered with the correct error frame or a clean
session end, **no hangs, exit 0 on EOF**, oversized prefix ends the session
(by design, browser redials). Code fixes added: `RecursionError` and
broken-pipe paths (above). Host-kill E2E (new test): real host process
hard-killed mid-download via the process tree; restarted host recovers the
job from SQLite (`recover_interrupted`) and completes it exactly once.
Residuals: dispatch is single-threaded, so a 120 s preview or deep
diagnostics delays reading a cancel frame (worker still checks DB state at
stage boundaries; architecture change deferred to Phase 4 §20);
malformed-ID replies use `id:null` (SW ignores them; shipped SW always
sends valid ids); Job Object assignment-after-spawn sub-ms window
(accepted, x64-only support matches the 144-byte layout).

## 7. Download recovery findings

Failure matrix now executed (fake yt-dlp modes + loopback installer server):
http_403/429/500 → transient, 3 attempts, clear error, **no output file**;
http_404 → permanent, 1 attempt (new `http error 404` hint);
disconnect → only `.part` remains in the per-job cache (resumable, never
mistaken for complete); part_then_ok resume (pre-existing) unchanged;
destination-exists → never overwritten (`(2)` naming, sequential + raced
link attempts covered by existing tests); cancel mid-download kills the
process tree and now **keeps the cache** so retry resumes (module contract
restored; sweep reaps by age). Installer downloads: 429 now retries within
the existing bounded budget (sequence-server tests), persistent 429 fails
after 3 attempts, hash verification still gates promotion; range-resume on
drop (pre-existing) unchanged. ENOSPC mid-encode: ffmpeg failure is
transient on attempt 1 and permanent on attempt 2 via the space preflight
(existing behavior pinned by test; temp outputs cleaned by `finally` +
sweep ≥1 h). Claim discipline: resume is yt-dlp `--continue` into the
per-job cache dir with a hash-verified completion marker — nothing stronger
is claimed.

## 8. Audio pipeline findings

Adverse-input coverage verified/extended: garbage/truncated/silent/short
fixtures (pre-existing) degrade to no-tags, never fake success; **new**:
analysis exceptions now record `analysis_error` on the job (distinguishes
"no tempo found" from "decoder broken"); decode/probe failures degrade
per-field (pre-existing, pinned); FFmpeg encode failure leaves no completed
file (killed-encode test pre-existing + temp-claim hardening §4); WAV embed
failure keeps audio + `metadata_error` (pre-existing) and its temp is now
claim-protected and boundary-unlinked; `find_existing` size-only trust
mitigated at the done-from-existing boundary by magic + ffprobe duration
(`_mark_done_existing` returns False → forgotten + real download; library
scan semantics preserved). Known unchanged limits: ≥0.5 s output required
(legit <0.5 s clips fail as empty), single-pass loudnorm fallback message,
no accuracy claims (0 human labels; parity ≠ accuracy — unchanged).

## 9. SQLite integrity results

Disposable-fixture results (new tests): garbage DB → quarantined (bytes
preserved incl. WAL sidecars) + fresh DB opens empty; **page-level
corruption** (interior bytes flipped, valid header) → quarantined too
(review M1 fix, all-rows quick_check); mixed good/bad rows → corrupt rows
become visible `error` placeholders in `page()`/`get()`, `next_queued()`
skips-and-persists them without blocking the queue, `recover_interrupted`
same; kill mid-v0-migration (mocked power loss) → rollback, `user_version`
still 0, rows intact, next open migrates cleanly; migration without
verifiable backup → refuses before touching data (connection closed);
newer-schema refusal now also closes the connection (no leaked lock).
Pre-existing verified: WAL + FULL + busy_timeout, transactional migration
with verified atomic backup, `commit_done` single-transaction index+done,
dedup, recovery requeue. Residual: quarantine leaves `.corrupt-*` copies in
the data dir indefinitely (same ACLs; surfacing in Diagnostics UI is a
Phase 4 nicety); single-row payload corruption from external tamper is
placeholdered, original bytes lost only if the row is rewritten by an update.

## 10. Concurrency findings

Proved: concurrent-mutation invariants (pre-existing 4-thread test),
same-title two-video downloads (new), cancel-during-finalize consistency
(new), host-kill/restart exactly-once completion (new, real subprocess),
singleton lock + installer-busy interplay (window widened 30 min → 4 h with
dead-pid immediate-clear preserved; existing tests updated deliberately).
Fixed race: InstallLock empty-window steal. Accepted residuals: dispatch
head-of-line blocking (§6), PID-reuse false-busy bounded at 4 h, watchdog
cannot kill a wedged Python thread (now logged; restart is the cure),
cancel-event map bounded by history size (now cleared on retry/entry).

## 11. Installer recovery results

Existing stage-hook matrix (6 stages × InstallError + SimulatedCrash +
commit-point roll-forward) still green. New: post-commit cleanup failure no
longer reverts the registry under the new app (committed journals
finish-forward; test pins registry + cleanup); tampered journals refused on
keys, values, shapes and non-dict entries (tests); lock takeover/exit
ownership (tests); live-setup busy window (test). Rollback remains
re-runnable by journal design; failed installs leave no misleading
registrations (pre-existing tests). No real-binary install/uninstall was
performed (production prohibition) — temp-root evidence only, as before.

## 12. Dependency failure results

Missing tool → permanent `MissingTool` at attempt 1 (pre-existing, pinned).
Hash-mismatched app tool → **refused at runtime** (new), diagnostics shows
integrity failure + `requirements_ok=false` (new). Recorded `--reuse-system`
path shape-validated (absolute local `<name>.exe`; relative/UNC/wrong-name/
script paths → `MissingTool`, new tests). Corrupted archives/downloads fail
hash checks pre-promotion (pre-existing + 429 sequencing new). Repair never
deletes a working binary before its replacement verifies (staging model,
pre-existing). `python`/`native_host.py` hash verification at launch remains
the C# launcher residual (same-user boundary; documented §18).

## 13. Browser lifecycle results

Real-Brave spike (temp profile): SW registers under the pinned ID; RPCs
answered (graceful helper-unavailable errors, machine has no installed
helper); SW **survived 45 s idle** with a worker present throughout
(keepalive design works as intended — idle termination did not occur);
full browser shutdown + relaunch on the same profile → SW re-registers and
RPCs answered again. Permanent regression test added
(`test_zzzz_browser_restart_recovers_service_worker`, sorts last in its
class) and passing in Chromium (18/18) and Brave (18/18 with restart).
Forced termination via CDP (`ServiceWorker.stopAllWorkers`) was attempted
and **not achieved** through Playwright's CDP surface in this session —
reported honestly as unproven mechanics, not substituted with fake-timer
claims: fake-timer unit tests (pre-existing) still pin keepalive
arm/clear, reconnect/backoff, ambiguous-outcome semantics. In-flight job
state lives in SQLite/host, not SW memory (verified by host-kill E2E).

## 14. Performance and resource results

`scripts/perf_baseline.py` (scratch dirs, pinned ffmpeg), two runs vs
Phase 6 baselines (same machine): spawn→health 389/330 ms (baseline 109;
gross threshold 2000 — elevated environment-wide today: `import helper`
measured 160–300 ms on three interpreters vs 101 ms Phase 6, ffmpeg timings
elevated ~1.8×; no code-attributable regression identified, no optimization
made per profile-first discipline); store page 0.89/0.77 ms (≤50),
update 0.89/1.11 ms (≤25); idle CPU 0.0% of one core (5 s sample, no busy
loop); diagnose/hostcheck 3/1 ms. No leaks/growth observed: queues are
capped (MAX_HISTORY + manual clear), logs rotate (3×512 KB), caches sweep
by age, process trees killed on cancel (pinned by tests).

## 15. Independent security review

Security-auditor re-review of the full Phase 3 diff: **CONDITIONAL PASS** —
no new Critical/High; one Medium (M1 page-corruption classification) and
eight LOWs (L1 hash-cache TTL spoof, L2 journal values/shapes, L3 quarantine
split-rename, L4 `.id3tmp` claim, L5 recovered-commit probe parity, L6
recursion in local parsers, L7 BadMessage pipe write, L8 lock unlink race).
**All eight LOWs and the Medium were fixed in-diff after the review with
regression tests** (§4/§9/§11/§12); the one judgment call reversed on
evidence was journal previous-value validation (install-root containment →
manifest-filename invariant, preserving legacy outside-root registrations
per the pre-existing exact-restore test). Verdicts per area in the review:
test-hook safety PASS (allow_shims default-off, unreachable via dispatch;
sitecustomize confined to one test's subprocess env; tests never ship),
429 boundedness PASS, O_EXCL claim PASS, env scrubbing PASS (both sides),
quarantine otherwise PASS, committed-path validation PASS (now ffprobe-
parity), no gate bypasses found. Residuals accepted in §18.

## 16. Tests executed and results

| Suite | Result |
|---|---|
| Python discover (strict, Chromium) | **690 ran, OK, skipped=3** (Wine class needs Wine; browser helper-state case) |
| JavaScript `node --test "tests/js/*.test.js"` | **181/181 pass** |
| Browser vs real Brave | **18/18 OK** (incl. restart recovery) |
| Ruff 0.17.7 | clean |
| Gitleaks 8.30.1 | tree clean (history clean in Phase 2; tree re-scanned) |
| Release gates `--gate-only --require-pinned` | PASS at 2.7.2 |
| `release_gate.py` on final artifacts | 7 PASS, git-state FAIL (uncommitted by authorization), signing WARN |
| Diagnostic builds ×2 (final tree) | **byte-identical**: Setup 352,550 B `2cef8254…`, extension zip `c9dd467b…` (20 files), payload 37 files/585,474 raw |
| NM framing probes (throwaway script) | 12/12 cases correct (clean errors/exits) |
| SW lifecycle spike (temp Brave profile) | idle survival + restart recovery observed; CDP forced-stop not achieved |

New Phase 3 tests: 35 in `ResilienceTests`, 8 installer (429×2, lock race×2,
recovery×4 incl. long-running-lock ×1 — counted in class totals), 1 browser
restart, plus updates to 4 pre-existing tests whose contracts changed
deliberately (cancel-before-register, cancel-cache retention, encode-marker
fixture, abandoned-lock horizon, rollback seed path). Simulated vs real:
host-kill and browser-restart are real process/browser lifecycles; most
failure injection is fixture-simulated (fake yt-dlp modes, loopback server,
mocked crashes) and each asserts its terminal state — no simulated result is
claimed as clean-VM proof.

## 17. Changes made and affected files

Production: `store.py`, `helper.py`, `native_host.py`, `music_metadata.py`,
`audio_core.py`, `installer_core.py`, `NativeLauncher.cs`. Tests/support:
`test_app.py`, `test_installer.py`, `test_browser.py`, `support.py`,
`installer_support.py`. Docs: this report, Phase 35 plan hash refresh,
README size (344 KB). No version change (still 2.7.2 candidate). Payload
budget re-frozen twice with recorded reasons (585,474 raw / 73,767 zip).

## 18. Remaining risks

Same-user tamper of the install tree remains the outer boundary: tool-hash
cache TTL window (30 s, then re-verified), hash-then-exec swap race,
`host-paths.txt`/launcher python unverified, journal shape checks assume
same-user attacker (defense-in-depth, not a privilege boundary).
Dispatch head-of-line blocking (cancel delayed by ≤120 s preview/deep
diagnostics) — architectural, deferred. PID-reuse false-busy bounded at 4 h.
Quarantined DB copies accumulate silently (consider Diagnostics surfacing).
Corrupt-payload placeholders lose the original row bytes when persisted.
CDP forced SW termination unproven (idle+restart paths verified instead).
Phase 35 clean-VM matrix still BLOCKED (needs owner-approved disposable
Windows; plan updated with final diagnostic hashes). Installer unsigned;
FFmpeg legal confirmation still reserved to maintainer/legal (Phase 2 §6).

## 19. Blocked investigations

Clean-VM/real-install validation (no disposable Windows; approval needed);
CDP `ServiceWorker.stopAllWorkers` through Playwright (API surface did not
expose a working attach/stop path in the timebox — manual procedure is in
the Phase 35 plan); GitHub CI rerun (needs push — unauthorized); Serena
semantic analysis (MCP still disconnected).

## 20. Recommended Phase 4 scope

1. Owner commits Phase 2+3; clean-tree CI (all tiers + security) green;
   tag/publish 2.7.2 only on explicit go-ahead, after legal confirmation §6.
2. Execute the Phase 35 plan in an approved disposable Windows environment
   (incl. seeded 2.7.1→2.7.2 upgrade, real Brave E2E, uninstall/reinstall).
3. Dispatch concurrency redesign evaluation (frame-reader thread + bounded
   dispatch queue) to remove head-of-line cancel delay — only with the
   NM test matrix extended first.
4. Surface quarantined-DB state in Diagnostics UI; `--require-hashes` for
   dev deps; real SW forced-termination via DevTools protocol harness.
5. Signing evaluation (certificate) or formal unsigned risk acceptance.

Phase 3 ends with a verified security-and-reliability baseline for Phase 4 —
not a public release, and not a production-readiness declaration.

---

<a id="part-3-phase-4---windows-validation-report"></a>

# Part 3 — Phase 4 — Windows Validation Report

*Source file: `docs/release/PHASE_4_WINDOWS_VALIDATION_REPORT.md` (preserved verbatim below).*

---

# BMD Phase 4 — Controlled Windows Validation & Release-Readiness Gate

Date: 2026-12-12. Tree: `main` @ `c985435` + uncommitted Phase 2/3/4 work
(51 modified tracked files, 7→8 untracked incl. this report; see §B).
**No commits, pushes, tags, releases, production installs, or Sandbox/Hyper-V
changes.** Categories: PASS · CONDITIONAL PASS · BLOCKED · FAIL · NOT RUN ·
ACCEPTED RISK. Nothing below claims a test that did not run.

## A. Executive summary

- **Was real Windows validation possible? Partially.** No disposable Windows
  environment exists on this machine (no Sandbox exe, features not queryable
  without elevation, and the operator is non-admin), and the real installer
  cannot be made registry-isolated: its filesystem roots can be redirected by
  env vars, but NM/ARP registration writes the real HKCU hive. Running the
  real `Setup.exe` lifecycle here would therefore touch the owner's profile —
  prohibited. §5.1 clean-install, §5.2 real upgrade, §6 uninstall/reinstall
  with the actual binary remain **BLOCKED** on an approved disposable Windows.
- **What was executed for real:** (1) genuine published 2.7.1 and candidate
  2.7.2 payloads installed/upgraded/uninstalled/reinstalled through the real
  installer *engine* into temp roots (real downloads, real hash verification,
  real launcher compile, FakeRegistry only for the registry backend) with
  seeded-data preservation asserted at every step; (2) the real diagnostic
  `Setup.exe` launcher binary `/SELFTEST` (pass, installs nothing);
  (3) a **real Brave → launcher → host → helper roundtrip** on a temporary,
  self-created then removed HKCU registration with a temp profile: health
  2.7.2, real enqueue, cancel with no orphans, retry completing a **real
  548 MB Big Buck Bunny WAV download** (ffprobe-verified), MusicBrainz-off
  default verified in the persisted payload; (4) full local CI-equivalent
  suites (690 Python OK strict, JS 181/181, Brave browser suite 18/18,
  Ruff/gitleaks-history clean, release gates); (5) two diagnostic builds,
  byte-identical and hash-identical to Phase 3's final builds.
- **Two containment incidents during validation itself** (both found and
  fixed/dispositioned, §D P4-23/P4-24): a PS-harness Start Menu write into
  the real profile (harness now APPDATA-redirected, sentinel-verified), and
  one accidental default-paths host start that wrote a test job row into the
  owner's pre-existing queue DB (row/marker/empty dirs surgically removed;
  pre-existing jobs verified intact; reconcile side-effects dispositioned).
- **Recommendation: READY FOR PHASE 5 WITH CONDITIONS** (reviewer-concurred,
  conditions strengthened in §N). Not a release authorization.

## B. Verified starting state

Branch `main`, HEAD `c98543593330ee6c10c07af0f5d873c685034cc9`, working-tree
`VERSION` 2.7.2, 0 staged, 51 modified tracked, 7 untracked (`.github/
dependabot.yml`, `FFmpeg-SOURCE-OFFER.txt`, `THIRD-PARTY-NOTICES.txt`,
`requirements-dev.txt`, `docs/release/PHASE_2_…`, `PHASE_3_…`,
`PHASE35-…-PLAN.md`) — byte-identical counts to the Phase 3 completion
report. Remote `origin` = SeksiabiSimmu/BMD; tags `v2.5.0…v2.7.1`, none at
HEAD. Repo `dist/` untouched throughout (hashes re-verified at start and end:
Setup `93d4fb55…`, extension `633bfbf1…`). Phase 2/3 reports and the Phase 35
plan were re-read; Phase 35 plan updated only for diagnostic hashes.
Existing Phase 2 diagnostic artifacts in `%TEMP%` were not overwritten
(Phase 4 used fresh `bmd-p4-*` dirs).

## C. Environment inventory

Windows 11 Pro 10.0.26300 x64, 217 GB free, user `Simon`, **not elevated**.
Brave `159.1.101.63` at `C:\Program Files\BraveSoftware\…\brave.exe`.
No Windows Sandbox executable; Sandbox/Hyper-V feature state not queryable
without elevation and not enabled (per instructions). No disposable VM
exists. No production BMD install present (`%LOCALAPPDATA%\BraveMusicDownloader`
absent; production NM keys absent; only `com.bravemusic.downloader.test` and
unrelated hosts registered). Python on PATH is the Store stub; working
interpreters are the Phase 2 temp venv (3.12.10 + `requirements-dev.txt`) and
uv CPython 3.12.16; .NET Framework csc present (launcher builds genuinely);
.NET runtime 10.0.16. Serena MCP still unavailable — no semantic evidence
claimed. GitHub API read-only used for CI status (§J).

## D. Validation matrix

| ID | Item | Env | Result | Evidence |
|---|---|---|---|---|
| P4-01 | Clean online install, real `Setup.exe`, clean Windows | — | **BLOCKED** | No disposable env; installer not registry-isolatable (§E) |
| P4-02 | Engine baseline install, genuine 2.7.1 payload/engine, real downloads | temp root + FakeRegistry | **CONDITIONAL PASS** | Lifecycle log: manifest 2.7.1, files present, hostcheck ok (2.7.1 engine), real pinned downloads hash-verified |
| P4-03 | Upgrade 2.7.1→2.7.2 seeded (music hash, history, library, settings) | temp root | **CONDITIONAL PASS** | All preservation asserts PASS; tools reused unchanged; hostcheck ok |
| P4-04 | NM registration contents (manifest JSON, allowed_origins, launcher path) | temp root + FakeRegistry | **CONDITIONAL PASS** | hostcheck lines all `ok` (both engines); real-HKCU backend unexercised |
| P4-05 | Real Brave NM roundtrip (temp registration, since removed) | Brave 159 temp profile | **PASS** | Health 2.7.2, enqueue→running, cancel (no orphans), retry→done, keys verified removed after |
| P4-06 | Real download completion + output verification | temp app (real pinned tools) | **PASS** | BBB WAV 548,436,760 B, pcm_s24le 48 kHz 6 ch, 634.6 s (ffprobe) |
| P4-07 | MusicBrainz default OFF, fresh profile | temp DB payload | **PASS** | Persisted job payload `musicbrainz: false` |
| P4-08 | Preview (playlist) live | Brave roundtrip | **NOT RUN** | No known-good playlist fixture identified (page scrape found no list id); watch-URL rejection behavior verified instead |
| P4-09 | Uninstall (default preserve) temp-root | temp root | **CONDITIONAL PASS** | App gone, NM keys gone (FakeRegistry), seeded music/hash, DB, settings intact; no failures |
| P4-10 | Reinstall temp-root | temp root | **CONDITIONAL PASS** | Manifest 2.7.2, seeded library/history readable, hostcheck ok |
| P4-11 | Launcher binary `/SELFTEST` | diagnostic exe, temp cwd | **PASS** | Exit 0, both entries hash-match, nothing written |
| P4-12 | Setup.ps1 GUI/Console/Silent real runs, shortcuts, ARP real backend | — | **BLOCKED** | Same isolation boundary as P4-01; covered only by mocked ps harness in suites |
| P4-13 | Audio pipeline adverse cases | local suites | **PASS** | Suites in discover run (Phase 3 tests incl. garbage/truncated/silent) |
| P4-14 | DB corruption/quarantine, cancel wedge, cache integrity (Phase 3 fixes) | disposable fixtures | **PASS** | Targeted suites green within discover |
| P4-15 | Dispatch head-of-line latency | subprocess host, temp app | **ACCEPTED RISK** | Idle cancel 16 ms; cancel behind deep-diagnostics 1,625 ms (≈ its 1,390 ms duration); worst case bounded by 120 s preview timeout host-side / 20 s cancel budget extension-side. Named Phase 5 item (§I) |
| P4-16 | PID-reuse 4 h bound | code + existing tests | **ACCEPTED RISK** | pid_alive + 4 h mtime window; no creation-time/exe identity check; false-busy ≤4 h, dead pids clear immediately |
| P4-17 | Tool hash-cache TTL | code + Phase 3 tests | **ACCEPTED RISK** | 30 s TTL re-verification, keyed incl. expected hash; same-user tamper window documented |
| P4-18 | Local CI-equivalence suites | this host | **PASS** (local only) | §J table |
| P4-19 | GitHub CI on final tree | GitHub | **BLOCKED** | Needs owner push; last run at `c985435` = pre-fix failure (run 48948447982); CodeQL + AI security scan at same sha = success |
| P4-20 | Artifact reproducibility ×2 | temp dirs | **PASS** | Byte-identical; hashes equal Phase 3 final (`2cef8254…`) — payload unchanged since |
| P4-21 | License/notice payload contents | diagnostic exe parse | **PASS** (contents) | 37 entries incl. notices/offer/LICENSE; legal sufficiency **BLOCKED** §M |
| P4-22 | Code signing | — | **BLOCKED** | Unsigned by design, disclosed; decision reserved to owner |
| P4-23 | Test-harness Start Menu containment | this host | **FAIL → fixed** | Pre-fix harness created real shortcuts (reviewer-found); APPDATA redirect added; sentinel re-run: real Start Menu byte-identical before/after (47 entries) |
| P4-24 | Accidental production DB write (roundtrip v1) | owner Roaming DB | **FAIL → remediated** | Test job row + contact marker + 2 empty Music dirs removed; pre-existing 2 jobs intact; library empty = correct post-reconcile state for an empty Music folder; `reconcile-state.json` stamp rewritten by design (left in place). v2 rerun fully isolated via `BMD_*` env |

## E. Installation and upgrade results

The real `Setup.exe` clean-install path was **not** executed (P4-01 BLOCKED):
`Setup.ps1` resolves roots from `%LOCALAPPDATA%`/`%APPDATA%` of the running
user and the engine writes HKCU NM + ARP keys through the real registry
backend; there is no per-process registry isolation short of a disposable
Windows. What ran instead is the next-best genuine evidence: the published
2.7.1 `Application.zip` extracted (read-only container parse) from the
untouched repo `dist/` installer, installed by its own genuine 2.7.1 engine
(`builder=build_launcher_windows`, real csc compile, real pinned downloads
with hash verification), seeded (real ffmpeg-generated WAV hashed, queue job
+ library row, settings marker), upgraded by the candidate 2.7.2
payload+engine (all components reused unchanged; manifest 2.7.2; seeded
music hash identical; history/library/settings intact; hostcheck ok under
the new engine), uninstalled (app removed, registrations removed in
FakeRegistry, seeded music/DB/settings preserved byte-identical), and
reinstalled (healthy hostcheck, seeded data readable). A real finding fell
out of the first attempt: the candidate engine correctly refuses the older
payload shape (`REQUIRED_PAYLOAD` license entries) — harmless in practice
because engine and payload always travel together. The launcher C binary was
exercised only via `/SELFTEST` (P4-11); its install-unpack-launch path,
Setup.ps1's Python bootstrap/guarded download, Brave detection, WPF GUI and
shortcut creation remain unexercised on a real install (P4-12 BLOCKED).

## F. Native Messaging and Brave results

Mock (JS vm) and automated-browser (Playwright Chromium/Brave, temp
profiles) results are in the suites (18/18 both). Real-Brave separated:
registration was a temporary self-made HKCU key pair (Brave+Chrome) pointing
at the temp-root installed manifest, created for the test and **deleted and
verified absent afterwards**; Brave ran with a throwaway profile and the
temp-app extension. Health returned version **2.7.2** over the real
launcher→host path; enqueue of a real YouTube track started a real download;
cancel completed with zero orphaned `yt-dlp.exe` and zero orphaned launchers
after browser shutdown; retry then completed the download (P4-06). One
fixture limitation: live playlist *preview* was not run (no verified-good
playlist URL; watch URLs are correctly rejected by the playlist-only API).

## G. Download and audio results

Real download (P4-06): Big Buck Bunny (`aqz-KE-bpKQ`, Blender Foundation) via
the temp-installed pinned yt-dlp/ffmpeg, cancel mid-download (no output
file, no orphans, cache retained), retry to completion inside the bounded
window: one WAV, 548,436,760 bytes, `pcm_s24le`, 48,000 Hz, 6 channels,
634.624 s (ffprobe). Deterministic adverse-audio coverage is suite-level
(Phase 3 §8). No loudness/BPM accuracy claim is made (0 human labels).

## H. Uninstall and reinstall results

Temp-root engine evidence (P4-09/P4-10): uninstall report `failed=[]`; app
folder removed; both NM registrations removed from the (fake) registry;
seeded music byte-identical; `queue.sqlite3` and settings marker preserved;
reinstall reproduced a healthy install with the seeded library entry and job
still readable and hostcheck ok. Real-registry/ARP/shortcut cleanup on a
clean machine remains P4-01/P4-12 BLOCKED. The harness-containment defect
found by the reviewer (real Start Menu writes by `test_setup_ps`, P4-23) is
fixed and sentinel-verified; the three transient shortcuts observed
mid-suite were already gone by report time (a later suite step removed them)
and the harness can no longer create them in the real profile.

## I. Residual risk assessment (Phase 3 residuals re-assessed)

- **Dispatch head-of-line (P4-15):** measured, not theoretical. Idle cancel
  16 ms; cancel queued behind deep diagnostics answered at 1,625 ms (the
  diagnostics itself took 1,390 ms hashing pinned tools). Worst cases by
  code: preview subprocess timeout 120 s; deep diagnostics bounded by
  per-tool probe timeouts (extension budget 45 s, cancel budget 20 s —
  the extension abandons and drops the port first, host notices on write).
  Downloads themselves run on the worker thread and are unaffected; cancel
  *delivery* is what waits. Disposition: ACCEPTED RISK for 2.7.2 with a
  **named Phase 5 item** (threaded dispatch for long methods), per reviewer.
- **PID-reuse bound (P4-16):** `installer_busy` checks pid liveness + lock
  mtime < 4 h; no process-creation-time or executable-identity validation.
  Exposure: a reused pid within 4 h of an abandoned lock makes the helper
  decline to start (browser retries; no data risk). ACCEPTED RISK.
- **Hash-cache TTL (P4-17):** 30 s TTL, keyed by path+size+mtime+expected
  hash, re-verifies after expiry; file swap inside the window needs same-user
  write access (the accepted outer boundary). ACCEPTED RISK.
- All other Phase 3 residuals carry forward unchanged (unsigned installer,
  same-user install-tree tamper, `windows-latest` float, frozen evidence
  harnesses, SW forced-termination mechanics unproven by CDP).

## J. CI and supply-chain status

Local (this host, final tree): Python discover **690 ran OK skipped=3**
strict (Wine class + helper-state browser case), JS **181/181**, browser
**18/18 Chromium and 18/18 Brave**, Ruff clean, gitleaks tree **and**
`git .` history (67 commits) clean, doc-links/import-cycles/extension gates
pass, `release_gate.py` on final artifacts: 7 PASS + git-state FAIL
(uncommitted tree — commits unauthorized) + signing WARN. GitHub (read-only
API): no run exists for the Phase 2/3/4 tree; latest CI run is the pre-fix
48948447982 at `c985435` (standard-tier failure since fixed and locally
reproduced); CodeQL ("Push on main") and AI security scan succeeded at the
same sha. Local ≠ CI: clean `windows-latest` runner, exact-pin downloads,
CodeQL default setup and full-history gitleaks job all remain to be proven
by the owner's push. Owner action: commit this tree, push `main`, watch
fast+standard+full+security to green (full tier runs on push, not PRs).

## K. Artifact reproducibility

Two diagnostic builds from the final tree (`build_release.py
--require-pinned`, temp outputs, Zig 0.14.1): **byte-identical**, and
hash-identical to Phase 3's final builds — payload sources are unchanged
since (post-build edits were tests/docs/root-README only, verified by the
reviewer's own container parse: all 37 entries byte-match the tree).
`BraveMusicDownloader-Setup.exe` 352,550 B sha256 `2cef8254…`,
`BraveMusicDownloader-extension-2.7.2.zip` 73,767 B `c9dd467b…`,
`release.json` records `source_commit=c985435…`, `source_dirty=true`
(honest for an uncommitted tree), `signed:false`, payload_files 37.

## L. Security and independent review

Independent challenge review (security-auditor, read-only, did not implement
Phase 4): claim 3 (reproducibility) **CONFIRMED by direct byte/hash proof**;
claims 1/2/4/5 **OVERSTATED** in scope/framing (corrected above and in the
matrix: engine≠Setup.exe surface, containment extended to reconcile state,
120 s bound needs the extension-timeout interaction, local≠CI equivalence);
claim 6 label defensible only with strengthened conditions (adopted in §N).
Missed risks found by the reviewer and dispositioned: **MR-1** (real Start
Menu writes by the ps harness) — harness APPDATA containment added to both
`Test-Setup.ps1` and `InstallBase`, sentinel-verified byte-identical real
Start Menu across a full suite run; **MR-2** (accidental reconcile) —
dispositioned in P4-24 (jobs intact, library empty consistent with the empty
Music folder, stamp file regenerated by design and left in place);
**MR-3** head-of-line extension-budget interaction (P4-15, named Phase 5
item); **MR-4** stale `dist/` must not be published from (noted §N).
No Critical/High product-code vulnerability was identified by either audit.

## M. Remaining blockers

1. **Clean-VM execution (P4-01/P4-12):** approve + provide a disposable
   Windows environment (snapshot-able VM or Sandbox with network), then run
   the Phase 35 plan verbatim incl. GUI *and* `/S` silent modes, shortcut
   creation/removal, real ARP entry, real HKCU registration assertions.
2. **GitHub CI green on the pushed commit** (owner push; full tier on push
   to main; confirm CodeQL default setup enabled — evidence says it ran).
3. **FFmpeg legal confirmation:** maintainer/legal to confirm the §6(d)
   directions mechanism (or direct §6(b)/bundling) for the Gyan essentials
   build incl. bundled GPL libraries — engineering ships the files; the
   legal conclusion is not ours to assert.
4. **Signing decision:** sign (certificate + signtool step already
   documented) or explicitly accept unsigned + SmartScreen guidance.
5. **MR-2 owner acknowledgment:** accidental-run disposition (P4-24) noted
   for the record; no action needed unless the owner wants the stamp file
   or queue DB restored to a pre-2026-12-12 state (impossible to reconstruct
   byte-exact; shown to be data-equivalent).

## N. Final recommendation

**READY FOR PHASE 5 WITH CONDITIONS** — conditions: (1) clean-VM real-installer
run per §M.1 with GUI+silent, shortcut/ARP/registry assertions; (2) GitHub CI
green on the pushed commit incl. full tier + security tier; (3) MR-1 sentinel
re-verification after any harness change (done for this tree); (4) MR-2
disposition acknowledged; (5) FFmpeg legal confirmation; (6) signing decision
recorded. Phase 5 must not publish from the stale in-repo `dist/` (2.7.1);
publish only from a clean-tree rebuild with regenerated checksums. This
recommendation is not permission to publish or deploy.

---

<a id="part-4-phase-5---release-candidate-report"></a>

# Part 4 — Phase 5 — Release Candidate Report

*Source file: `docs/release/PHASE_5_RELEASE_CANDIDATE_REPORT.md` (preserved verbatim below).*

---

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

---

<a id="part-5-phase-5-1---owner-decision-report"></a>

# Part 5 — Phase 5.1 — Owner Decision Report

*Source file: `docs/release/PHASE_5_1_REPORT.md` (preserved verbatim below).*

---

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

---

<a id="part-6-release-condition-register"></a>

# Part 6 — Release Condition Register

*Source file: `docs/release/RELEASE_CONDITION_REGISTER.md` (preserved verbatim below).*

---

# BMD 2.7.2 — Release Condition Register (Phase 5)

Authoritative condition register for the prepared 2.7.2 release candidate.
Statuses allowed: OPEN · IN PROGRESS · VERIFIED CLOSED ·
OWNER ACKNOWLEDGEMENT REQUIRED · EXTERNAL ACTION REQUIRED ·
LEGAL REVIEW REQUIRED · DECISION REQUIRED · ACCEPTED RISK · BLOCKED.
A condition is closed only on the evidence stated; mention in a report is
not closure.

| ID | Condition | Status | Blocks candidate prep? | Blocks publication? | Owner action? |
|---|---|---|---|---|---|
| RC-01 | Clean-VM real-installer validation (GUI + silent, shortcuts, ARP, registry) | **BLOCKED** | No | **Yes** | Provide/approve disposable Windows |
| RC-02 | GitHub CI green on pushed candidate commit (incl. full tier) | **EXTERNAL ACTION REQUIRED** | No | **Yes** | Commit + push, watch CI |
| RC-03 | MR-1 harness containment (Start Menu sentinel) | **VERIFIED CLOSED** | No | No | None (re-verify if harness changes) |
| RC-04 | MR-2 accidental-run disposition acknowledged | **OWNER ACKNOWLEDGEMENT REQUIRED** | No | **Yes** (policy) | Acknowledge disposition in P4-24 |
| RC-05 | FFmpeg GPLv3 source-offer legal confirmation | **LEGAL REVIEW REQUIRED** | No | **Yes** | Maintainer/legal decision |
| RC-06 | Code-signing decision recorded (signed vs accepted-unsigned) | **DECISION REQUIRED** | No | **Yes** | Record decision; procure cert if signing |
| RC-07 | Dispatch head-of-line cancellation latency | **ACCEPTED RISK** | No | No (acknowledge at publication) | Acknowledge residual; schedule Phase 6 fix |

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
- **Status:** OWNER ACKNOWLEDGEMENT REQUIRED (do not infer it).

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
  publication time (dashboard Q6); not yet given.
- **Future remediation (named Phase 6 item, not ambient debt):** reader
  thread + bounded dispatch queue, or dispatch long methods on worker
  threads with a write lock — only with the NM test matrix extended first.
- **Status:** ACCEPTED RISK.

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

---

<a id="part-7-owner-decision-dashboard"></a>

# Part 7 — Owner Decision Dashboard

*Source file: `docs/release/PHASE_5_1_OWNER_DECISION_DASHBOARD.md` (preserved verbatim below).*

---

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

---

<a id="part-8-mr-2-owner-acknowledgement-package"></a>

# Part 8 — MR-2 Owner Acknowledgement Package

*Source file: `docs/release/MR-2_OWNER_ACKNOWLEDGEMENT.md` (preserved verbatim below).*

---

# MR-2 — Owner Acknowledgement Package (RC-04)

Status: **OWNER ACKNOWLEDGEMENT REQUIRED** — nothing in this document is an
acknowledgement; the decision field at the end is for the owner to complete.

## Original finding

Phase 4 independent review (MR-2): an accidental default-paths host start
during Phase 4 validation rewrote production-side state
(`reconcile-state.json`, 2026-12-12 11:41:51) that the initial containment
inventory did not list, and any library-index changes from that reconcile
were unaccounted. The reviewer required an owner-visible disposition.

## What happened (verified facts)

During the first Phase 4 Brave roundtrip attempt (v1 script), the native
host was launched by Brave with **no `BMD_*` path overrides**, so
`app/helper/paths.py` defaults applied: data in the real
`%APPDATA%\BraveMusicDownloader`, output in the real
`%USERPROFILE%\Music\Brave Music Downloader`. The throwaway test therefore:

- enqueued one test job (Big Buck Bunny) into the owner's pre-existing
  `queue.sqlite3` and ran it until cancelled (no completed file);
- wrote `extension-contact.json` (host contact marker, `{time, version:
  "2.7.2", method: "jobs"}` — no browsing data);
- created two empty directories (`Blender\`, `Blender\Singles\`) in the real
  Music folder;
- ran startup maintenance including `reconcile_library()` against the real
  Music folder + DB, rewriting `reconcile-state.json`'s
  `{finished_at: …}` throttle stamp;
- created no files under `%LOCALAPPDATA%\BraveMusicDownloader` (app/cache
  roots resolved relative to the temp app tree).

## What was removed / verified (agent conclusions, re-checkable)

- The test job row (`af593941…`, state `canceled`) was deleted from
  `queue.sqlite3`; job count went 3 → 2, both remaining rows being the
  owner's pre-existing `done` jobs (`5xrUqjRMd8I`, `fS-dov9xoV0`),
  verified present after cleanup and again in Phase 5.
- `extension-contact.json` (did not exist before; created 11:42:07) deleted.
- The two empty Music directories deleted (empty at removal).
- Library table inspected read-only afterwards: **empty**. The production
  Music folder is also empty, so an empty library is the correct converged
  state after a reconcile: any pre-existing rows could only have pointed at
  files that no longer exist there.
- `reconcile-state.json` left in place: it is a throttle stamp regenerated
  by design on any host start; deleting it would only force a full rescan
  next start. Its prior bytes are not reconstructible.
- The rerun (v2) used full `BMD_*` env redirection into temp roots and
  touched no production paths (verified: Roaming/Music/Start Menu unchanged
  except the documented WAL sidecars from the read-only inspection open).

## Independent reviewer position

The Phase 4 reviewer rated MR-2 a containment/process failure of the
validation itself (not a product defect), required an owner-visible
disposition, and verified the core claims (jobs intact) while noting the
reconcile/library side effects were outside the initial inventory. The
Phase 5 reviewer concurred RC-04 correctly remains
OWNER ACKNOWLEDGEMENT REQUIRED and found no acknowledgement recorded
anywhere in the tree.

## Remaining uncertainty

- Prior `reconcile-state.json` bytes and any library rows that pointed at
  since-deleted music files cannot be reconstructed; both are shown
  data-equivalent (empty Music folder ⇒ empty correct library; stamp is
  ephemeral by design).
- The `native-host.lock` file's mtime advanced during Phase 4 test runs;
  it is a 1-byte singleton placeholder regenerated by any host start.

## Recommended disposition wording (for the owner to adopt or amend)

"I acknowledge the Phase 4 MR-2 incident as documented in P4-24 and this
package: one test job was written to and removed from my existing queue
database, the contact marker and two empty folders were removed, startup
reconcile rewrote its throttle stamp, and the inspected end state (2
pre-existing jobs intact, empty library matching an empty Music folder)
shows no loss of my music, settings, or history. I accept this disposition
for the 2.7.2 release record."

## Owner decision

- [ ] I acknowledge the disposition above (name/date: ____________)
- [ ] I acknowledge with amendments (record them here: ____________)
- [ ] I do not accept this disposition (state required action: ____________)

Until a box is completed and dated, RC-04 remains
**OWNER ACKNOWLEDGEMENT REQUIRED** and publication-blocking by policy
(register), though it is not a functional defect.

---

<a id="part-9-ffmpeg-gplv3-confirmation-brief"></a>

# Part 9 — FFmpeg GPLv3 Confirmation Brief

*Source file: `docs/release/FFMPEG_GPLV3_CONFIRMATION_BRIEF.md` (preserved verbatim below).*

---

# FFmpeg GPLv3 Confirmation Brief — RC-05 (legal/maintainer decision required)

**This brief is engineering evidence, not legal advice, and claims no
compliance conclusion.** Status: **LEGAL REVIEW REQUIRED** until the
maintainer/legal reviewer records a decision (§10).

## 1. What is distributed

`ffmpeg.exe` and `ffprobe.exe` only (no `ffplay.exe`), copied verbatim from
the publisher's archive at install time — BMD does not link FFmpeg; it runs
the binaries as separate subprocesses for decode/encode/probe.

## 2. Exact build

GyanD `ffmpeg-9.1-essentials_build.zip` (essentials build, x86_64 static).
Pinned in `tools.lock.json`: version `9.1`, SHA-256
`b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd`
(re-verified in Phase 5.1 against the archived download — matches).

## 3. Origin

`https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip`
(the URL setup downloads from; hash-pinned, HTTPS-only with per-redirect
revalidation, verified before use).

## 4. License

GPLv3 — publisher README line 5: `License: GPL v3`; the archive's `LICENSE`
is the full GNU GPL v3 text (35,147 bytes, inspected Phase 5.1). The
essentials configuration enables GPL libraries (README lists e.g.
`libx264`, `libx265`, `libvpx`, `libmp3lame`, `libopenjpeg`), which is why
the build as a whole is GPLv3 rather than LGPL.

## 5. Build configuration effect

The publisher README prints the full `release-essentials` configuration
(architecture, enabled libraries) and names the exact source commit
(§6). The README itself publishes no Gyan-specific patches or build scripts
(grep-clean in the inspected copy; nothing in the reviewed evidence speaks
to material published elsewhere) — whether the named upstream commit alone
is the complete Corresponding Source for this binary (vs. including
bundled-library sources) is one of the open questions in §10.

## 6. Corresponding source availability

- FFmpeg commit named by the builder:
  `https://github.com/FFmpeg/FFmpeg/commit/74e4393595`
  (README line 7, verified Phase 5.1 from the hash-pinned archive).
- FFmpeg source downloads: `https://ffmpeg.org/download.html`.
- Builder release page (configuration + library versions):
  `https://github.com/GyanD/codexffmpeg/releases/tag/9.1`.

## 7. How the source offer is presented

Setup installs, next to the binaries under `tools/licenses/`, four documents
from two different origins:

- **Payload-borne (ship in BMD's `Application.zip`)**:
  `THIRD-PARTY-NOTICES.txt` (component inventory) and
  `FFmpeg-SOURCE-OFFER.txt` (BMD-authored directions naming the commit URL,
  ffmpeg.org, and the Gyan page). Both are gated by
  `build_release.check_content` (the build refuses to ship without them) and
  were verified present in the built candidate by container parse.
- **Installed by setup from the pinned tool archive** (not payload entries):
  `FFmpeg-LICENSE.txt` (full GPLv3) and `FFmpeg-README.txt` (builder README
  with the commit URL), via the `tools.lock.json` `pick`/`provides` lists —
  absent from `Application.zip` by design (verified by container parse).

## 8. Included in the actual distribution?

Yes, by the two mechanisms above: the two BMD-authored documents ship inside
the candidate payload; the GPL text and builder README arrive with the
hash-pinned FFmpeg archive at install time and land beside the binaries.
(Phase 5.1 review correction F-1: an earlier draft of this brief described
all four as payload entries — they are not.)

## 9. Obligations that may apply to this distribution model

GPLv3 §6 (text inspected in the shipped LICENSE, lines 245–293) requires
conveying Corresponding Source with object code via one of options (a)–(e).
For an online installer that fetches the binary from the publisher's server
at install time, option (d) — access from a designated place plus equivalent
source access through the same place at no further charge, with "clear
directions next to the object code" and an obligation that source "is
available for as long as needed" — is the candidate mechanism the current
offer implements. Option (b) (written offer ≥3 years) and bundling source
are the alternatives. Which characterization fits "BMD conveys / does not
convey" when its installer merely downloads the publisher's verbatim,
hash-pinned archive is a legal determination, not an engineering one.

## 10. What remains uncertain / what must be confirmed

1. Conveyance characterization of the download-at-install model, and the
   correct §6 subsection.
2. Whether pointing at the upstream commit + Gyan page satisfies
   "equivalent access … through the same place" and the availability
   duration obligation — and who guarantees availability if the third-party
   URLs move.
3. Completeness: bundled GPL libraries (libx264/libx265/etc.) sources, and
   any Gyan build-specific changes beyond the named commit/config.
4. Whether the offer wording needs strengthening (e.g. explicit no-charge
   access statement, offer validity/contact) under the chosen subsection.

**Confirmation required:** a recorded maintainer/legal decision naming the
mechanism (and any text/bundling changes it directs), attached to the
release record. Until then RC-05 stays LEGAL REVIEW REQUIRED and
publication-blocking. No binary, build, or offer wording was changed in
Phase 5.1 to manufacture resolution.

---

<a id="part-10-code-signing-owner-decision"></a>

# Part 10 — Code Signing Owner Decision

*Source file: `docs/release/CODE_SIGNING_OWNER_DECISION.md` (preserved verbatim below).*

---

# Code-Signing Owner Decision — RC-06

Status: **DECISION REQUIRED**. This package presents the options and the
mechanics as they exist today; it records no decision and authorizes no
signing. No certificate was bought, generated, accessed, or used.

## Current state (verified)

- The build never signs: `scripts/build_release.py` hard-codes
  `signed: False` at both the top level and per-installer in `release.json`,
  and flags an already-signed PE as a build problem ("the file is signed; a
  fresh build is not (signing is the last step)" — `installer_problems`;
  the launcher-image check in `payload_container.build` is the related
  guard). No certificate, signtool invocation, or timestamp configuration
  exists in CI or scripts.
- Signing the finished `BraveMusicDownloader-Setup.exe` afterwards is the
  documented maintainer step (`README.md` Releasing, `DEVELOPMENT.md`):
  `signtool sign /fd SHA256 /tr <timestamp-url> /td SHA256 …`, verify with
  `signtool verify /pa`, then **regenerate `SHA256SUMS.txt`** (signing
  changes the bytes) **and update `release.json`** (`signed` +
  `signature_note` + hashes) — a manual step with drift risk if skipped.
- The payload container survives signing by design: the footer is located
  through the PE certificate table with ≤7-byte pad tolerance (tested,
  including signed-padding cases), so Authenticode signing does not break
  the installer.
- Only the Setup executable is signable/relevant. The extension zip is not
  Authenticode-signable (browser-loaded unpacked; its integrity anchor is
  the release-page checksum).
- Unsigned state is disclosed everywhere it matters: `release.json`
  (`signed:false`), `RELEASE_NOTES.md`, `SECURITY.md`, README SmartScreen
  guidance ("More info → Run anyway" after SHA-256 comparison).

## Option A — Signed distribution

Requirements before any signed publication:

1. Owner-approved code-signing certificate (OV or EV; EV additionally
   removes most SmartScreen reputation ramp-up) held under controlled,
   documented key custody — never in the repo (`.gitignore` already
   excludes `*.pfx/*.key/*.pem`).
2. Controlled signing environment + approved procedure (who signs, from
   which machine/account, dual control if the cert requires it).
3. RFC 3161 timestamping (`/tr … /td SHA256`) so signatures stay valid
   after certificate expiry.
4. Post-signing verification recorded: `signtool verify /pa` output,
   certificate subject/issuer/thumbprint, timestamp authority.
5. Regenerated `SHA256SUMS.txt`, updated `release.json`
   (`signed:true` at the top level **and** per-installer, `signature_note`,
   new hashes), updated release manifest.
6. Reproducibility restated: signed artifacts will differ from the
   unsigned diagnostic builds (signature block + timestamp), and repeated
   signings differ from each other — the unsigned byte-identical property
   applies only pre-signing.

## Option B — Unsigned distribution

Requirements:

1. Explicit owner acceptance recorded below (a missing certificate is not
   implicit approval).
2. Confirmation that the intended distribution channel/policy permits
   unsigned executables.
3. Keep the existing accurate disclosure (release notes, SECURITY.md,
   README): unsigned, verify SHA-256 from the release page over its own
   TLS channel, SmartScreen "More info → Run anyway" steps.
4. Accept user-trust friction: SmartScreen warnings for every download
   until/unless reputation accrues; no Authenticode identity to audit.

## Decision (owner completes)

- [ ] **Option A — sign.** Certificate/procedure owner: ____________
      Timestamp authority: ____________  Date: ____________
- [ ] **Option B — unsigned accepted.** Rationale: ____________
      Date: ____________
- [ ] Defer decision (RC-06 remains DECISION REQUIRED; publication blocked)

Until a box is completed and dated, RC-06 remains **DECISION REQUIRED** and
publication-blocking.

---

<a id="part-11-github-ci-owner-execution"></a>

# Part 11 — GitHub CI Owner Execution

*Source file: `docs/release/GITHUB_CI_OWNER_EXECUTION.md` (preserved verbatim below).*

---

# GitHub CI Owner Execution — RC-02

Status: **EXTERNAL ACTION REQUIRED**. This package specifies exactly what
the owner must do; nothing here authorizes the agent to commit or push.

## Current state

- Branch `main` @ `c98543593330ee6c10c07af0f5d873c685034cc9` (committed),
  plus the uncommitted Phase 2–5 tree (51 modified + untracked files
  including `docs/release/*`, `requirements-dev.txt`, `.github/dependabot.yml`,
  `THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`). **There is no commit
  containing the candidate yet** — CI cannot run on it until the owner
  commits and pushes.
- Last CI run on GitHub: run **48948447982** at `c985435` (2026-12-12) —
  `fast` success, `standard` failure at the FFmpeg step (the since-fixed
  same-step PATH bug), `full` skipped. That run is **not** evidence for or
  against the candidate tree. CodeQL ("Push on main") and the AI security
  scan succeeded at the same sha, confirming default-setup CodeQL exists.

## Required workflows and checks (`.github/workflows/ci.yml`)

Triggers: push to `main`, pull requests, manual dispatch. Jobs:

| Job | Runs when | Content |
|---|---|---|
| `fast` | every trigger | 26 pure/synthetic Python modules (strict), doc-link + import-cycle gates, **Ruff blocking** |
| `standard` | every trigger | locked FFmpeg acquisition, release gates `--gate-only --require-pinned`, `test_app/test_installer/test_setup_flow/test_manage/test_metadata_embed`, JS glob suites, extension gate |
| `full` | push/dispatch only (`needs: [fast, standard]`, never on PRs) | Playwright Chromium, `test_browser/test_setup_ps/test_launcher_native/test_launcher_wine/test_release`, full online build to `dist-check` |
| `security` | every trigger | hash-pinned gitleaks 8.30.1 full-history scan (blocking), pip-audit advisory (`continue-on-error`) |

Toolchain pins: Python 3.12.10 exact, Node 24.24.0 exact, Zig 0.14.1
hash-verified, actions SHA-pinned, `permissions: contents: read`.
Dev dependencies come from `requirements-dev.txt` (Dependabot proposes bumps
as PRs; merge is a human decision).

## Owner steps

1. Review/commit the Phase 2–5 tree on `main` (or a release branch if
   preferred — note `full` only runs on push to main/dispatch, so a PR-only
   flow would never exercise it; push to `main` or use workflow_dispatch).
2. Push. Watch the `CI` workflow for the new sha: require **fast, standard,
   full, security all green** (pip-audit step is advisory by design;
   everything else must pass).
3. Confirm CodeQL default-setup run ("Push on main") also completes for the
   new sha.
4. Preserve evidence: run URLs, conclusions per job, and any failure logs;
   attach to the release record. If a job fails, do not re-run blindly —
   read the failed step log first (historical lesson: the FFmpeg step
   failure was a script bug, not infrastructure).
5. Only then may RC-02 be marked closed (with the run links + date).

## What green CI will and will not prove

Green proves the candidate commit passes the same suites/gates locally
verified in Phases 2–5 on a clean `windows-latest` runner. It does not prove
clean-VM installer behavior (RC-01), legal sufficiency (RC-05), or signing
(RC-06). A local pass was never claimed as CI success in either direction.

---

<a id="part-12-clean-windows-execution-package"></a>

# Part 12 — Clean-Windows Execution Package

*Source file: `docs/release/CLEAN-WINDOWS-EXECUTION-PACKAGE.md` (preserved verbatim below).*

---

# Clean-Windows execution package — BMD 2.7.2 (RC-01)

Exact procedure for the outstanding real-installer validation. Execute only
in an approved disposable Windows 10/11 x64 environment (snapshot before
Step 1, discard/revert after Step 9). Never on the owner's production
profile. Candidate artifacts: verify SHA-256 against the release
`SHA256SUMS.txt` first (`Get-FileHash`), then
`BraveMusicDownloader-Setup.exe /SELFTEST` (expect exit 0).

## Prerequisites

- Disposable VM/Sandbox, internet access (online setup downloads pinned
  tools), snapshot taken. Brave installed (test target) with a throwaway
  profile; note its version.
- Artifacts under test: candidate `BraveMusicDownloader-Setup.exe` (2.7.2),
  published 2.7.1 `BraveMusicDownloader-Setup.exe` (upgrade leg), extension
  zip. Record all SHA-256 hashes.
- Evidence folder (outside the VM image if possible): collect `Install.log`,
  registry exports, shortcut listings, screenshots per step.

## Step 1 — Clean GUI install (2.7.2)

1. Double-click `BraveMusicDownloader-Setup.exe` (no args). Manager opens:
   record component assessments (Brave, program files, tools, NM, extension).
2. Choose **Install**; accept any Brave-close prompt. Expect pinned downloads
   with hash verification, shortcuts created, ARP registered, manager ends
   with extension-load instructions.
3. Assertions:
   - `%LOCALAPPDATA%\BraveMusicDownloader\app` layout complete; `tools\`
     contains yt-dlp/ffmpeg/ffprobe/deno + `tools\licenses\`
     (`THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`, FFmpeg LICENSE/README).
   - `install-manifest.json` owned components match the lock pins.
   - Registry: `reg query HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.bravemusic.downloader`
     and the Chrome equivalent both return the installed
     `…\app\bridge\com.bravemusic.downloader.json` path; JSON inside has
     `allowed_origins` exactly `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/`
     and `path` = the installed `BraveMusicNativeHost.exe`.
   - ARP: `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\BraveMusicDownloader`
     exists with DisplayName/DisplayVersion 2.7.2/UninstallString.
   - Start Menu: `Brave Music Downloader` folder with shortcuts whose targets
     resolve inside the install dir (no temp paths).
   - `BraveMusicDownloader-Setup.exe /DIAGNOSE` report written; all ok.

## Step 2 — Extension + first real use

1. Brave (throwaway profile): `brave://extensions` → Developer mode → Load
   unpacked from the installed `app\extension` (or the candidate extension
   zip). Expect pinned ID `lliokngbogdlnnjffdfgdjabpmjpobab`, popup Connected
   v2.7.2.
2. Queue a short lawful test track via the page button on music.youtube.com;
   verify completion, file plays (ffprobe), tags present, history row exists.
   Verify the YTM volume slider is intact (button floats, no layout crush).
3. Verify MusicBrainz default OFF: the job's stored payload has
   `musicbrainz:false`; enable the toggle and confirm matching is attempted.

## Step 3 — Seed preservation data

Record hashes of: the downloaded music file(s), `queue.sqlite3`, one
extension setting (e.g. format), `install-manifest.json`.

## Step 4 — Upgrade (genuine baseline → candidate)

1. Revert to snapshot; install published **2.7.1** (`/S`), repeat Step 2
   briefly (health ok), seed as in Step 3.
2. Run candidate 2.7.2 setup (GUI Install over existing). Expect reuse of
   unchanged tools, version transition recorded, no duplicate install state.
3. Assert: seeded music hash unchanged, history+library intact, setting
   intact, NM registration still correct, hostcheck/diagnostics ok,
   extension still Connected v2.7.2 after Brave restart.
4. Interruption leg (optional, bounded): during a second `/REPAIR` run,
   kill setup mid-download; rerun setup → completes, state consistent.

## Step 5 — Silent install (fresh snapshot)

1. `BraveMusicDownloader-Setup.exe /S` — expect exit 0, no windows.
2. Repeat Step 1 assertions (layout, registry, ARP, shortcuts, NM JSON).
3. `BraveMusicDownloader-Setup.exe /S` again (idempotent reinstall over
   itself): exit 0, no duplicate registrations/shortcuts.

## Step 6 — Uninstall (default preserve)

1. `BraveMusicDownloader-Setup.exe /UNINSTALL` (or ARP uninstall).
2. Assert: app folder removed; NM keys (both browsers) removed; ARP entry
   removed; Start Menu folder removed; seeded music, `queue.sqlite3`,
   settings all preserved byte-identical; no orphan processes
   (`BraveMusicNativeHost`, `yt-dlp`, python helpers) remain.

## Step 7 — Reinstall

1. `BraveMusicDownloader-Setup.exe /S`. Assert registrations recreated,
   seeded library entry resolves (no re-download needed), extension loads
   in Brave with same ID and settings intact, one download completes.

## Step 8 — Failure capture

Any assertion failure: stop, record exact step/exit code/log tail, preserve
`Install.log` (`%LOCALAPPDATA%\BraveMusicDownloader\Install.log`) and
`helper.log`, screenshot, registry exports. Do not retry-fix mid-run;
report as FAIL with evidence.

## Step 9 — Cleanup

Revert snapshot / discard VM. Verify nothing persists on the host operator
machine. Attach evidence bundle (logs, exports, hashes, screenshots,
versions) to the release record; close or keep-open RC-01 accordingly.

---

<a id="part-13-phase-35-windows-validation-plan"></a>

# Part 13 — Phase 35 Windows Validation Plan

*Source file: `docs/release/PHASE35-WINDOWS-VALIDATION-PLAN.md` (preserved verbatim below).*

---

# Phase 35 — disposable Windows validation plan (prepared in Phase 2, not executed)

Status: **BLOCKED on environment, by design.** No step below was run during
Phase 2, and none may be run on the owner's production Windows profile.
Execution requires a disposable Windows 10/11 64-bit environment (VM snapshot
or Windows Sandbox) created **with the owner's approval** — enabling
Hyper-V/Windows Sandbox is an owner decision, not an agent action.

Installer self-tests (`//SELFTEST`), Wine/stub runs and the temp-root suites are
substitutes only and do not count as evidence for any step here (see
`docs/history/release/PHASE-35-REPORT.md`, verdict D. BLOCKED).

## Prerequisites

- Disposable Windows 10/11 x64 VM or Sandbox, snapshot taken before Step 1,
  internet access (the online setup downloads its pinned tools), ability to
  revert/discard the environment afterwards.
- Brave installed in the VM (the tested target), with a throwaway profile.
- Candidate artifacts under test (regenerate at publish time; hashes below are
  the Phase 2 *diagnostic* build's, for format reference only):
  `BraveMusicDownloader-Setup.exe`, `BraveMusicDownloader-extension-2.7.2.zip`,
  `SHA256SUMS.txt` — verify every file's SHA-256 against `SHA256SUMS.txt`
  before running anything, and run `BraveMusicDownloader-Setup.exe /SELFTEST`.
  (Phase 3 diagnostic reference: Setup.exe sha256
  `2cef82549edb20bb3b0844073f381d60938ee3e528219e0b77bc5f3912ad38ea`,
  extension zip `c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48`.)
- The published 2.7.1 (or 2.7.0) setup for the upgrade leg: the v2.7.1 GitHub
  release assets are public and hash-pinned.
- Seeded user data prepared *inside* the VM after first install (Step 2).

## Procedure

### 1. Clean online installation (2.7.2, real binary)
1. `BraveMusicDownloader-Setup.exe /SELFTEST` — expect exit 0, installs nothing.
2. Install: GUI manager (default) or `BraveMusicDownloader-Setup.exe /S`
   (silent). Expect: pinned tools downloaded and hash-verified, per-user install
   under `%LOCALAPPDATA%\BraveMusicDownloader`, shortcuts/manager present.
3. Evidence: `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`, manager
   component list screenshot, `tools/licenses/` contains
   `THIRD-PARTY-NOTICES.txt` and `FFmpeg-SOURCE-OFFER.txt`.

### 2. Seed user data
- Download one test track through the helper (Step 4) so `Music\Brave Music
  Downloader\` holds a file and `%APPDATA%\BraveMusicDownloader\queue.sqlite3`
  holds history/library rows. Note the file's hash. Toggle a recognisable
  extension setting (e.g. format MP3) in the Brave profile.

### 3. Upgrade 2.7.1 → 2.7.2 with seeded data
1. (Order variant: install 2.7.1 first, seed, then run 2.7.2 setup over it.)
2. Run the 2.7.2 setup (`/S` or GUI Install). Expect component reuse/repair,
   no downgrade refusal (2.7.2 > 2.7.1).
3. Assert: seeded music file byte-identical, `queue.sqlite3` history/library
   rows intact, extension setting preserved, `find_existing` resolves the
   seeded track (Diagnostics deep check reports tools hash-matching).

### 4. Native Messaging identity + real Brave round trip
1. `reg query HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.bravemusic.downloader`
   and check the JSON `allowed_origins` is exactly
   `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/`.
2. In Brave: `brave://extensions` → Developer mode → Load unpacked (extension
   folder from the installed app, or unpack the extension zip). Expect the
   toolbar/pinned ID `lliokngbogdlnnjffdfgdjabpmjpobab`, popup shows
   Connected with version 2.7.2.
3. Queue the current YouTube Music track via the page button; expect a real
   download (helper log + output file), volume slider geometry intact on
   music.youtube.com, and no "Queuing..." hang.
4. Privacy check: with defaults untouched, confirm no MusicBrainz request is
   made (helper log shows metadata match disabled); enable the toggle and
   confirm matching is attempted and failures degrade gracefully.

### 5. Uninstall
- Run the manager's Uninstall (or `BraveMusicDownloader-Setup.exe /UNINSTALL`)
  **without** history removal. Expect: program files and Native Messaging
  registration removed; seeded music, settings (extension storage) and
  `queue.sqlite3` history preserved; anything not owned by the app untouched.

### 6. Reinstall
- Run 2.7.2 setup again. Expect: clean install, Brave load still works with the
  same extension ID/profile settings, seeded library entry resolves without
  re-downloading.

### 7. Failure recovery (manual, bounded)
- Terminate setup mid-download (kill the process during tool fetch), then
  re-run setup: expect recovery to a working install or a clean restore of the
  previous state, never a half-swapped app folder.
- Corrupt one pinned tool file in `tools\`, then run Repair (`/REPAIR`):
  expect hash verification in Diagnostics to flag it pre-repair and pass after.
- Downgrade guard: run the 2.7.1 setup over 2.7.2 — expect refusal; only an
  explicit `/ALLOWDOWNGRADE` proceeds.

### 8. Rollback / cleanup
- Revert to the pre-Step-1 snapshot (or discard the VM). Nothing from this plan
  may touch the owner's production profile, music library or databases.

## Evidence to capture per run
`Install.log`, helper log (`%LOCALAPPDATA%\BraveMusicDownloader\logs\`),
Diagnostics export (deep), registry export of both NativeMessagingHosts keys,
screenshots of manager/Brave states, exit codes, and the before/after hashes
of seeded files. Record machine/Windows/Brave versions with the results.

## Explicitly out of scope
Power-loss simulation, Windows 7/32-bit (refused by design), no-Brave PCs and
SmartScreen behaviour — each needs its own machine class and approval.

---
