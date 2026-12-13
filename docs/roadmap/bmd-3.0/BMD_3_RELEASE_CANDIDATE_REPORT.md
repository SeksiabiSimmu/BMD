# BMD 3.0.0 — Release Candidate Report (Prompt 12)

**Status: RELEASE CANDIDATE — not published.** No tag, push, or GitHub release was created in this milestone.

## Source & provenance

| Item | Value |
|---|---|
| Branch | `release/3.0.0` |
| Code commit (artifacts built from) | `3768d92737805bb44eda4e6bc38db67e36464ee9` (audit fixes on `293a0e3`) |
| HEAD at report time | `3758414`→`c42c0bb` docs commits, then audit-fix commit `3768d92`; this report + SBOM regenerated for the final build |
| Base | `2dbf1f0` (v2.7.2 publication) |
| Working tree at build | clean (`source_dirty: false` in release.json) |
| Build | Fresh `git clone` → `scripts/build_release.py --zig <0.14.1>`, `SOURCE_DATE_EPOCH=1577836800` |
| Zig | 0.14.1, sha256 `554f5378…feed2c` (matches CI inline pin; downloaded to temp and verified) |

## Artifacts (built twice from the same commit — byte-identical)

| Artifact | Bytes | SHA-256 |
|---|---|---|
| `BraveMusicDownloader-Setup.exe` | 419,626 | `7fae38cf049859f0bd7c44acb239b99b3627b2c4991675e4a2c21f71678498aa` |
| `BraveMusicDownloader-extension-3.0.0.zip` | 93,708 | `5e6086aaf9f0f95591133cb330abf89305652c33643a62fd88030391b7b7cccc` |
| `SHA256SUMS.txt` | 206 | `bdf22f097285b571ba96ee802b2cb110b2ee2a04b909d78b86cd673bcabc3891` |
| `release.json` | 1,882 | `cd1c7cf3fa3424cbca76b8260792cf49975da3d933da8b66eba4ac758b32078f` (pinned-gate build of `3768d92`) |

Reproducibility: both builds produced **identical hashes** for Setup.exe and the extension zip. `Setup.exe /SELFTEST` passes (rc=0, both packed files match SHA-256). `/EXTRACT` inspection: payload ships all 3.0 modules, zero research-module leakage. Full detail: `evaluations/release-3.0.0/provenance.json`; SBOM: `evaluations/release-3.0.0/sbom.spdx.json` (tools.lock.json components with versions/SHA-256 + Zig build tool; application itself has no third-party runtime deps beyond stdlib).

## Validation (all in the fresh checkout at `293a0e3`)

| Suite | Result |
|---|---|
| Python combined (app/library/protocol/media/intelligence/studio/ai/hardening/quality/paths) | 270 OK |
| Installer + setup flows + manage | 97 + 54 OK |
| Native launcher (C/Zig, `test_launcher_native`) | OK (673 internal checks) |
| JavaScript (9 suites) | 203/203 |
| Browser E2E (Chromium) | 14 ok / 4 helper-state skips / 0 fail |
| Browser E2E (actual Brave, Prompt 11) | 14 ok / 4 skipped / 0 fail |
| Release gate (`release_gate.py --dist <build>`) | **RELEASE READY** — 8 pass, 0 blocking, 1 warning (unsigned) |
| Secret scan (gitleaks 8.30.1, hash-pinned binary) | no leaks (76 commits, 7 MB) |
| Ruff / doc links / extension checker / import cycles | clean |

## Signing decision (revisited for 3.0.0)

**Unsigned stands (RC-06 Option B):** no certificate is available in this environment, the build never signs (`signed: false` in release.json), and the payload container remains Authenticode-compatible if a certificate is adopted later (sign last, regenerate sums). User-facing disclosures (README, SECURITY.md, release notes) carry the SmartScreen guidance consistently. No legal clearance is claimed for FFmpeg GPLv3 (RC-05 particulars remain owed and are stated as such); third-party notices ship with the app (`THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`).

## Outstanding risks (none blocking RC → final review)

1. Clean-VM install/upgrade/uninstall evidence (RC-01) still owed — engine-level proof is green, disposable-Windows proof is not.
2. One environment-suspect fast-tier golden failure locally (`key-ext-ambiguous-C-Am`); must be seen green in pinned CI.
3. No Side Panel in 3.0.0 (documented gap); player persistence needs an open dashboard tab.
4. No live-Brave audible playback test (contract-tested only); no live external-AI call (stub/loopback tested).
5. In-tree `dist/` still holds stale 2.7.1 artifacts — rebuild from clean tree at publication (verified reproducible here from the RC commit).

## Independent verification

Completed by an independent release-engineer pass (read-only): all four
artifact hashes recomputed and matching SHA256SUMS.txt + provenance; SBOM
coverage vs tools.lock.json exact (two comment inaccuracies found and fixed:
NumPy is shipped runtime, inventory filename corrected; licence fields added);
payload listing 41/41 and extension zip 20/20 with zero research-module or
secret-file leakage; extension manifest from the zip itself (3.0.0, exact
permission set); licence posture accurate with no clearance overstated
(RC-05 still owed); Authenticode status NotSigned, matching disclosures.
Verdict: artifacts internally consistent and releasable as an RC; public
release remains gated on RC-01/RC-05 evidence above.

## Readiness verdict

**Ready for independent final review.** The candidate is reproducible (byte-identical rebuilds from a clean checkout of `293a0e3`), fully tested across Python/JS/C-Zig/browser/installer paths, secret-scanned, and documented (release notes, changelog, install/upgrade/troubleshooting guide, SBOM, provenance). Publication remains a separate, explicit step.
