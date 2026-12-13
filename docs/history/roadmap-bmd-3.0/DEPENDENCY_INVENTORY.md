# BMD 3.0 — Dependency Inventory

Source of truth: `tools.lock.json` (refresh only via `scripts/refresh_tool_lock.py`, which re-verifies each hash against publisher evidence; `--require-pinned` release gate refuses unhashed/publish-only entries).

## Shipped runtime (downloaded at install, SHA-256 verified, hash-checked again at helper startup)

| Component | Version | SHA-256 | Evidence (pinned 2026-11-27) |
|---|---|---|---|
| Python embed-amd64 zip | 3.12.10 | `4acbed6d…a3c3` | Sigstore bundle, Rekor idx 194017046 (`sigstore_verify.py`) |
| NumPy cp312 wheel | 2.5.5 | `919eb420…b1e30` | PyPI JSON digest (files.pythonhosted.org) |
| yt-dlp exe | 2026.11.23 | `622ed480…7e5c` | Publisher `SHA2-256SUMS` |
| Deno (msvc zip) | 2.9.8 | `cba84b26…93bf` | Publisher `.sha256sum` |
| FFmpeg Gyan essentials | 9.1 | `b9bbbb3a…58fd` | `gyan.dev …/ffmpeg-release-essentials.zip.sha256` |

Full hashes in `tools.lock.json`. Installer refuses any mismatch (hash-to-`.partial` then rename); helper re-verifies against install manifest and fails closed (no PATH fallback since 2.7.2; `--reuse-system` is CLI-only opt-in, recorded as not-owned in diagnostics).

## Dev/test only (`requirements-dev.txt`, never shipped — but see TD-11 re NumPy comment)

`numpy==2.5.5 · mutagen==1.48.1 · playwright==1.66.0 · ruff==0.17.7` — version-pinned, **no hashes** (Finding S-03/TD-13). Playwright Chromium fetched at CI time tied only to package version.

## Build/CI toolchain (`.github/workflows/ci.yml`)

| Tool | Pin |
|---|---|
| actions/checkout v4 | `11d5960a…262` |
| actions/setup-python v5 | `a26af69b…065` |
| actions/setup-node v4 | `49933ea5…0020` |
| Python / Node | `3.12.10` / `24.24.0` exact |
| Zig (launcher build) | `0.14.1`, sha256 `554f5378…2c` inline + exact-version build error |
| Gitleaks | `8.30.1`, sha256 `d29144de…c4e` inline, blocking |
| pip-audit | `==2.10.1`, advisory (`continue-on-error`) |

In-box platform deps: Windows PowerShell 5.1 (absolute path), .NET Framework `csc.exe` for the bridge (PowerShell `Add-Type` fallback), Restart Manager. Sigstore verifier at lock-refresh time is maintainer-env-provided, unpinned (accepted refresh-time-only risk).

## 3.0 directions

- Refresh pins deliberately via `refresh_tool_lock.py` (never hand-edit hashes); re-run evidence cross-checks; consider yt-dlp newer than 2026.11.23 at 3.0 freeze (YouTube drift is the top external risk).
- Hash-pin dev deps (lockfile with `--hash`) and Playwright browser; make pip-audit blocking once pinned.
- Explicit NumPy decision: keep pinned (key accuracy) — fix comments (TD-11) — or drop with measured accuracy loss accepted in writing.
- Dependabot: weekly pip + actions, ≤5 PRs, must never touch `tools.lock.json` (already configured).
