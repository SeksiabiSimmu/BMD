# BMD Phase 23 — Dependency Audit

Date: 2026-12-12 · Scope: everything shipped to end users (online + offline installers, extension zip)

## Production dependencies (`tools.lock.json`, all SHA-256 pinned, `--require-pinned` gate green)

| Component | Version | Source | Pin evidence (lock, 2026-11-27) | License (see licensing-audit.md) |
|---|---|---|---|---|
| Python embeddable | 3.12.10 | python.org | Sigstore bundle (thomas@python.org, Rekor 194017046) | PSF |
| numpy wheel | 2.5.5 | files.pythonhosted.org | PyPI JSON digest | BSD-3-Clause |
| yt-dlp | 2026.11.23 | GitHub release | publisher `SHA2-256SUMS` | Unlicense |
| Deno | 2.9.8 | GitHub release | publisher `.sha256sum` | MIT |
| FFmpeg (Gyan essentials) | 9.1 | GitHub release (GyanD/codexffmpeg) | publisher `.sha256` via gyan.dev | **GPLv3** |

- Bundled-binary provenance: every component is fetched by exact URL and refused on
  SHA-256 mismatch (`installer_core.download_verified`, `check_url` HTTPS-only).
  Offline installer carries the same pinned bytes; RC rebuild produced byte-identical
  artifacts on re-run (reproducibility evidence in `RC-READINESS-REPORT.md`).
- Zig 0.14.1 (build-time only, not shipped): downloaded from ziglang.org, SHA-256
  `554f5378228923ffd558eac35e21af020c73789d87afeabf4bfd16f2e6feed2c` verified against
  `https://ziglang.org/download/index.json` before use.
- Native launcher (`Setup.exe`): compiled in-tree from `app/installer/launcher/` with
  Zig; identical launcher SHA-256 across the v2.7.0 dist-check and this RC
  (`635d0a9c…`), since launcher sources are unchanged.

## Development-only dependencies (not shipped)

- Python tests: stdlib `unittest` only, plus Playwright (CI + RC venv; **unpinned in
  CI** — recorded as a reproducibility observation, not a production risk) and numpy
  2.5.5 (same pin as production) to exercise the HPCP key path.
- JS tests: Node 24 built-in test runner, zero npm dependencies (no `package.json`).
- `ruff.toml` present for lint config; ruff not required by the build.
- No production `requirements.txt` exists by design: production Python is stdlib +
  numpy from the lock.

## Transitive risk

- yt-dlp is a single-file exe that bundles its own JS runtime expectations (Deno is
  fetched alongside for YouTube JS challenges); both are hash-pinned.
- numpy wheel is the only PyPI-sourced binary; digest pinned from PyPI JSON API.
- Extension: zero third-party JS/code; all modules in-tree. Icons are in-tree PNGs.

## Findings

1. **FFmpeg GPLv3 license/readme not previously installed** — FIXED this phase
   (lock `pick` now installs both texts; see `licensing-audit.md`).
2. CI Playwright install is unpinned (dev-only). Recommend pinning at next CI touch.
3. `scripts/refresh_tool_lock.py` preserves `pick`/`provides`, so the license fix
   survives future lock refreshes. Verified by reading the refresh code path.

Verdict: **Pass** (with fix #1 applied and retained).
