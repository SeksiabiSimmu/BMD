# BMD Phase 34 — Post-Mimosa Verification & Local Commit

Date: 2026-12-12 · Fresh ZCode task (post-restart), repository
`BMD-main-final`, branch `main`.

## Verdict: READY AND COMMITTED LOCALLY

All verification gates passed. Exactly **one** local commit was created
(`e9f45802ab70a183aa8ef88ef1038f1293f15c80`). No push, tag, GitHub release,
publication, source modification, artifact rebuild, or additional commit.

## 1. Fresh-session verification

This was a new ZCode task started after the Phase-33 removal and a ZCode
restart, per Phase 33's manual follow-up. Verified in this session:

- No Mimosa plugin in the installed-plugin cache
  (`~/.zcode/cli/plugins/cache/zcode-plugins-official/` contains no `mimosa`
  directory).
- No Mimosa entry in enabled-plugin configuration: `enabledPlugins` in
  `~/.zcode/cli/config.json` contains only `computer-use`, `design`, `github`.
- Deep scan of the full ZCode config: **zero** `mimosa` keys/values anywhere
  (`grep -ci mimosa` → 0).
- No Mimosa security-scanning tools are exposed in this session (no
  `mimosa__*` tools in the available tool list).
- No Mimosa PreToolUse/PostToolUse/Stop hooks loaded: plugin hooks are
  delivered from the (absent) plugin package; no hook files exist under
  `~/.zcode`; config contains no hook references to Mimosa.
- No Mimosa Git gate: `.git/hooks/` contains only samples (no
  `pre-commit`/`commit-msg`), no `core.hooksPath` override, no `mimosa` git
  config, no `MIMOSA_*` environment variables.
- No stale in-memory snapshot: fresh task after restart; the successful,
  unblocked commit (§8) empirically confirms no gate remains loaded.
- Project state `.mimosa/` and `~/.zcode/mimosa-debug.log` are absent.

Residual inert leftover (documented, §11): the empty directory
`~/.zcode/cli/plugins/data/mimosa@zcode-plugins-official/` (0 files, dated
2026-12-09) remains. It is the standard per-plugin data directory created for
every plugin ever installed; with no package, no config entry, and no files,
nothing loads from it. Phase 34 authorization did not include deleting it.

## 2. MCP environment health

Config MCP servers (unchanged, none referencing Mimosa):
`Sentry`, `Context7`, `Playwright MCP`, `Sequential Thinking`, `github`,
`serena`. Live checks this session:

| Integration | Check | Result |
|---|---|---|
| Serena 2.1.0 | `serena --version` + direct stdio MCP `initialize` handshake | **OK** — serverInfo `Serena 2.1.0`, protocol `2024-11-05`. Caveat §11: ZCode's HTTP transport to Serena failed to connect this session (`ERA_NEGOTIATION_FAILED`; direct HTTP POST to the configured URL refused). Server binary/config healthy and untouched. |
| Context7 | `resolve-library-id` (Zig) | OK — returned library IDs. |
| Playwright | `browser_tabs` list | OK — current tab `about:blank`. |
| Sentry | `whoami` | OK — authenticated user returned. |
| Sequential Thinking | `sequentialthinking` (single trivial thought) | OK. |
| GitHub MCP | `get_me` | OK — authenticated user returned. |

No remaining integration depends on Mimosa. No MCP configuration was modified.

## 3. Starting Git state

- Branch `main`; HEAD `9416491011813db336d66622e8e155b00b4cca99` — as expected.
- Staged: **309 files**; unstaged tracked modifications: **0**.
- `git diff --cached --check`: clean (exit 0).
- Untracked (all previously documented, none staged by design): `.agents/`
  local tooling (43 files) and the post-staging reports
  `MIMOSA-VENDOR-ISSUE.md`, `PHASE-26-REPORT.md` …
  `PHASE-33-REPORT.md`. `../../../evaluations/release/dist-rc/` and `dist-check/` are gitignored.
  No unexpected untracked files.

## 4. Staged-file fingerprint

`git diff --cached --name-only | sha256sum` =
`2382d74f21d346892cea1d9d08e45055ac92fc6fea3c486f81533ab197fcc76d` — matches
the expected `2382d74f…76d` exactly, before and after the commit (the
committed file list hashes identically).

## 5. Artifact hash verification

Recomputed SHA-256 of all five `../../../evaluations/release/dist-rc/` artifacts against
`../../../evaluations/release/artifact-manifest.json` — **all match exactly** (also re-verified after the
commit):

| Artifact | SHA-256 |
|---|---|
| BraveMusicDownloader-Setup.exe | `2967562eb212bb1f65b9cbde06667b902693866f77030937bfaab903b10b1db3` |
| BraveMusicDownloader-Setup-offline.exe | `922496f8a759ba21adf1f8931c80800b061e4d029534cdcf0819914f605a359b` |
| BraveMusicDownloader-extension-2.7.1.zip | `325a47f8f304c67790b1895c1b603a8c779525b17e4494ac9db55f46af990de5` |
| Application.zip | `ba06a454c10fddb56b59a4968b85735bf6578a45d0b5d3ac2603f4cae7c4e385` |
| Setup.ps1 | `bf74236b481e7b0f2b65ee0dc28ab183f964dda1085d995e340577308222149f` |

No artifacts were rebuilt or regenerated.

## 6. Test and release validation (Phase 25–33 review)

- **Version 2.7.1 consistent** in staged content: `VERSION`,
  `app/extension/manifest.json`, `setup_version.h` (`SETUP_VER_PATCH 1`,
  text `2.7.1`), `app/helper/helper.py` (`VERSION = '2.7.1'`).
- **Phase-27 SSRF fix present**: staged `scripts/sigstore_verify.py` refuses
  non-HTTPS and non-`python.org` hosts (`parts.scheme != 'https' or
  parts.hostname not in ('www.python.org', 'python.org')`); staged regression
  test `test_fetch_refuses_non_python_org_and_non_https_urls` present in
  `tests/test_release.py:822`. Phase 32's rescan confirmed no SSRF finding.
- **FFmpeg GPLv3**: staged `tools.lock.json` FFmpeg 9.1 pick installs
  `tools/licenses/FFmpeg-LICENSE.txt` + `FFmpeg-README.txt` (Phase 25 §H
  independently confirmed in the RC payload flows); `Application.zip`
  carries the lock copy.
- **Tests** (per validated reports; not re-run this phase — no source changed
  since): Python **589 OK (14 skipped)** + Phase-27 SSRF test
  (`test_release.py` 51 OK, 9 skipped), JavaScript **159/159**, extension
  static gate clean, reproducible pinned rebuild byte-identical
  (Phase 25 §J).
- **Security**: no new high-severity finding; the nine Phase-26/32 highs are
  the documented, triaged false positives; Mimosa itself is removed (§1).
  No detector thresholds were altered.

## 7. Commit command and result

Pre-commit guard re-verified HEAD, 309 staged files, and the §4 fingerprint
in the same invocation, then exactly one commit attempt:

```
git commit -F <message-file-in-%TEMP%>
```

(no `--no-verify`, no `MIMOSA_GIT_GATE_MODE`, no bypass of any kind; output:
`[main e9f4580] release: BMD 2.7.1 — Phase 20 span fix, browser preview, hardening`
— `309 files changed, 101061 insertions(+), 191 deletions(-)`; exit 0.)

## 8. New commit

- Hash: **`e9f45802ab70a183aa8ef88ef1038f1293f15c80`**
- Parent: `9416491011813db336d66622e8e155b00b4cca99` (expected starting HEAD) ✓
- Subject: `release: BMD 2.7.1 — Phase 20 span fix, browser preview, hardening` ✓
- Body: the approved Phase 25 §M / Phase 26 body verbatim (verified via
  `git log -1 --format=%b`) ✓
- Files: exactly the 309 approved files; committed list SHA-256 identical to
  §4 ✓

## 9. Final Git status

Staged: 0. Unstaged tracked modifications: 0. Untracked: only the documented
` .agents/` tooling directory and the post-staging Phase 26–33 reports (plus
this Phase-34 report, created after the commit per §8 — it is not part of the
309 and no second commit was authorized). Working tree otherwise clean.
Artifact hashes re-verified post-commit (§5). Mimosa remains absent (§1);
MCP integrations remain as tested in §2 (commit touched no configuration).

## 10. Remaining limitations

- **Serena transport**: the Serena server is healthy (2.1.0, direct stdio
  initialize OK), but ZCode's HTTP connection to it failed this session
  (`ERA_NEGOTIATION_FAILED`, connection refused). Configuration was not
  modified (outside Phase-34 authorization). A ZCode restart/reconnect may
  be needed for in-harness Serena symbol tools. (The unrelated
  `plugin:image-search` MCP also failed to connect this session with a
  subscription error; not in the Phase-34 integration list.)
- **Inert Mimosa data dir**: empty `plugins/data/mimosa@zcode-plugins-official/`
  remains (§1); harmless, deletable by the owner at will.
- Standing release caveats from Phase 25 §K/§N remain: clean-VM
  install/upgrade and global Brave+native-host E2E unperformed; artifacts
  unsigned; BMD accuracy not human-validated (0 labels).
- Test suites were validated by the Phase 25–27 reports and not re-run here;
  the staged tree is byte-identical to the audited set (fingerprint unchanged
  through Phases 26–34), so those results carry over.

**Final verdict: READY AND COMMITTED LOCALLY**
