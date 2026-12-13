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

