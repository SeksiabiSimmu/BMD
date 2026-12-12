# BMD Phase 23 — Licensing Audit

Date: 2026-12-12 · Principle: no compatibility invented; each component judged on its own license.

## BMD itself

- MIT License (`LICENSE`, © 2026 SeksiabiSimmu). The license file travels inside every
  distribution (`tools.lock.json` payload includes `LICENSE`; verified in RC
  `Application.zip` listing).

## Bundled third-party tools (shipped inside the offline installer; downloaded hash-pinned by the online installer)

| Component | License | Redistribution notes |
|---|---|---|
| Python 3.12.10 embeddable | PSF License | Permissive; redistribution with notice customary. BSD-style, no copyleft. |
| numpy 2.5.5 | BSD-3-Clause | Permissive; retain notice. |
| yt-dlp 2026.11.23 | Unlicense (public domain dedication) | No conditions. |
| Deno 2.9.8 | MIT | Retain notice. |
| FFmpeg 9.1 (Gyan essentials build) | **GPLv3** (build's own LICENSE + README.txt confirm: "License: GPL v3", source commit `74e4393595…`) | Copyleft obligations apply to the FFmpeg binary itself. |

## FFmpeg obligation analysis (the one real finding)

- BMD invokes FFmpeg/FFprobe as separate processes; it does not link or modify FFmpeg.
  BMD's MIT code is therefore not forced to GPL by this use, but **distributing the
  GPLv3 binary** (embedded in the offline installer; fetched verbatim by the online
  installer into the user's install) requires providing the GPL license text and the
  corresponding source (or a valid written offer) for that binary.
- **Before this phase:** the installer `pick` extracted only `ffmpeg.exe`/`ffprobe.exe`;
  neither the LICENSE nor the README (which names the exact upstream source commit)
  was installed. The Gyan zip does contain both files — they were simply not picked.
- **Fix applied in this phase:** `tools.lock.json` FFmpeg entry now picks
  `LICENSE → tools/licenses/FFmpeg-LICENSE.txt` and
  `README.txt → tools/licenses/FFmpeg-README.txt`, and lists both under `provides`
  (installer verifies they appear). `scripts/refresh_tool_lock.py` preserves
  `pick`/`provides` across refreshes, so the fix persists. `test_installer.py` (77)
  and `test_release.py` (50) re-run green after the change; RC artifacts rebuilt.
- Remaining good-practice items (non-blocking, permissive licenses): optionally ship
  PSF/BSD/MIT texts for Python/numpy/Deno alongside. Recommend bundling them the same
  way at the next packaging touch; not required for lawful redistribution.

## Other assets

- Extension icons: in-tree originals, no third-party asset licenses found.
- `setup.ico`: in-tree.
- GiantSteps evaluation data under `evaluations/` is research material, **not shipped**;
  its upstream dataset terms therefore do not encumber the release package.

Verdict: **Pass** after the FFmpeg pick fix (fix is in the working tree; it must be
included in the eventual commit — see RC readiness report).
