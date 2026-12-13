# BMD 3.0.0 — Public Publication Report

**Status: PUBLISHED AND VERIFIED (with explicitly accepted non-blocking risks R-1, R-2, R-5, R-6 — see `RELEASE_OWNER_DECISION.md`)**
**Publication date:** 2026-12-13

This report was written after publication as a documentation-only follow-up. It does not alter the
`v3.0.0` tag or its source commit.

## Release identity

| Item | Value |
|---|---|
| Product | Brave Music Downloader (BMD) |
| Version | 3.0.0 |
| Branch integrated | `release/3.0.0` → `main` via PR #5 (merge commit) |
| Tagged commit | `6a24024c77cdd2c92b4c3f0202f3bf5b06df71cf` (tree identical to reviewed commit `f3b2d23224b8147b85469903371a1c28a8fe00b0`; verified `git diff f3b2d23 main` empty) |
| Annotated tag | `v3.0.0` (tag object `ebec9ac9596f4bcacb9c5a47ab24e8e25149273a` → `6a24024…`) |
| GitHub release | https://github.com/SeksiabiSimmu/BMD/releases/tag/v3.0.0 (public, non-draft, non-prerelease, title "BMD 3.0.0") |
| Source history | `2dbf1f0` (v2.7.2) → `293a0e3` → `3768d92` → `64e0ca6` → `a12db55` (polish+reconciliation) → `6de4cfb` (PS-harness literals, payload budgets) → `f3b2d23` (release-notes gaps) → `6a24024` (PR #5 merge) |

## CI evidence (exact commit `6a24024` unless noted)

| Run | Scope | Result |
|---|---|---|
| 49072171727 | PR #5 @ `6de4cfb` fast/standard/security | pass/pass/pass (superseded by docs commit) |
| 49072824965 | PR #5 @ `f3b2d23` fast/standard/security + CodeQL (49072819436) | all pass (full correctly skipped on PRs) |
| **49073471698** | **main push @ `6a24024`: fast, standard, security, full** | **all success** (full = browser suites, PowerShell harness, launcher, release build) |
| 49073471404 | CodeQL push on main | run on same commit |

Local pinned evidence before merge (Python 3.12.10 + NumPy 2.5.5): fast tier 288 OK (incl. golden
suites — `key-ext-ambiguous-C-Am` F-04/R-4 resolved in the pinned environment, no expectation edited),
standard tier 383 OK (hash-pinned FFmpeg 9.1), JS 204/204, Ruff/doc-links/import-cycles/extension
gates clean.

## Release assets (as published and re-downloaded)

| Asset | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 421,868 | `84313a35b18cd20da117e1b4207d11ffcf38b7777ef061b9248d635b9ef7d7f0` |
| `BraveMusicDownloader-extension-3.0.0.zip` | 94,920 | `4f4f7226b08c6d86d27ebd24ad0d2d8b1caba2a3fd346968dfa44eb4ef7a75a9` |
| `SHA256SUMS.txt` | 206 | (lists the two above; verified after download) |
| `release.json` | 1,882 | (`source_commit 6a24024…`, `source_dirty: false`, `signed: false`) |
| `sbom.spdx.json` | 5,056 | (5 pinned tools at locked versions/hashes + build-only Zig; namespace bound to `6a24024…`) |
| `provenance.json` | 8,341 | (regenerated for `6a24024…`: artifact hashes/sizes, payload + extension file lists) |

## Build verification

- Clean checkout of `6a24024…` (fresh clone, external to the working repo); official build
  `build_release.py --out dist --require-pinned` with hash-pinned Zig 0.14.1 and `SOURCE_DATE_EPOCH=1577836800`.
- **Two independent builds byte-identical** (all four output files).
- `scripts/release_gate.py --dist dist`: **RELEASE READY** (8 pass, 0 blocking, 1 warning = unsigned).
  Gitleaks 8.30.1 (hash-pinned) over full history: clean.
- Installer: `/SELFTEST` passed locally and again on the **downloaded** copy ("all 2 files match their SHA-256").
  Authenticode status `NotSigned` (disclosed; Option B).
- Extension zip inspected: `manifest.json` at root, MV3, version 3.0.0, permissions exactly
  `{storage, contextMenus, notifications, alarms, nativeMessaging}`, 20 entries, no test/research files.
- FFmpeg is **not** in any asset: the payload refuses binaries; setup downloads the pinned Gyan 9.1
  build verbatim at install time and installs GPLv3 text + strengthened corresponding-source offer
  (`FFmpeg-SOURCE-OFFER.txt`, §6(b) ≥3-year offer + §6(d) directions in the payload).

## Post-publication verification (2026-12-13)

Published assets were re-downloaded from GitHub into a fresh directory and independently checked:

- All 6 assets present, sizes match the release page; SHA-256 of Setup.exe and extension zip match
  the downloaded `SHA256SUMS.txt` exactly.
- Downloaded `provenance.json` artifact hashes/sizes all match the downloaded files; its commit is `6a24024…`.
- Downloaded installer `/SELFTEST` passes; downloaded zip manifest/permissions as above.

## Independent review & accepted risks

Final independent audit (Reviewer D, release-engineering role, at `6de4cfb`, tree-identical to tagged
commit): **APPROVED WITH EXPLICITLY ACCEPTED RISKS**, conditions (CI green on tagged commit; clean
rebuild with regenerated SBOM/provenance) discharged as recorded above. Earlier independent passes:
Reviewer A/B/C-equivalents in the polish stage, security review (no critical/high), method-parity/G-06
audit (49 methods host≡SW, all caller-backed; G-06 partial/re-scoped), FFmpeg licensing posture review.

Accepted risks (owner decision record): **R-1** clean-Windows install not executed (no VM/Sandbox
available; owner override — not claimed as tested) · **R-2** FFmpeg formal legal confirmation not
recorded (documented verbatim-download + source-offer posture; no legal clearance claimed) ·
**R-5** no Side Panel (dashboard-primary, disclosed) · **R-6** unsigned installer (Option B,
checksum/SmartScreen guidance disclosed). R-3 (remote CI) and R-4 (golden test) are **closed** with
evidence above. Residual security lows (DNS-rebinding TOCTOU, same-user races, plaintext AI key at
rest, player ownership window, fingerprint heuristics) stand as documented; none are critical/high.

## Unverified limitations (stated plainly)

- No clean-machine/VM install, upgrade, repair or uninstall was executed for 3.0.0 (R-1).
- No audible Brave playback listening test with the 3.0 host was performed in the final session
  (Brave binary not located; installed helper on the dev machine is 2.7.2/protocol-1). Browser
  suites (Chromium, incl. in CI full tier) and real-subprocess Native Messaging restart tests passed;
  a human listen-through with the installed 3.0 helper remains a manual beta item.
- No qualified legal confirmation of the FFmpeg distribution posture is on record (R-2).
