# Brave Music Downloader — Installation (RC candidate)

## Requirements

- Windows 10/11, 64-bit; Brave browser installed.
- Internet access for the online installer (tools download once, SHA-256-pinned), or
  use the offline installer on an offline PC.
- No administrator rights required (per-user install).
- Disk: ~300 MB online after tools; offline installer itself is ~200 MB.

## Install

1. (Recommended) Verify the download: `Get-FileHash .\BraveMusicDownloader-Setup.exe -Algorithm SHA256`
   and compare with `SHA256SUMS.txt`. The file is **unsigned**; if the hash matches,
   SmartScreen "More info → Run anyway" is the intended path.
2. Double-click `BraveMusicDownloader-Setup.exe`. The installation manager checks
   every component (green/yellow/red/grey) — click **Install**. Only missing tools
   download (Python 3.12.10, yt-dlp, Deno, FFmpeg 9.1, numpy 2.5.5 — all pinned).
3. The manager opens the extension folder and `brave://extensions`. Enable
   **Developer mode → Load unpacked** and select the extension folder shown.
4. Confirm the helper answers (manager verifies before reporting success), then use
   the toolbar button on any YouTube page.

Alternatives: `BraveMusicDownloader-Setup-offline.exe` (all tools on board);
`Application.zip` + `Setup.ps1` (`powershell -ExecutionPolicy Bypass -File Setup.ps1`
next to the archive); `BraveMusicDownloader-extension-<version>.zip` only installs
the extension on a PC that already has the helper.

Useful switches: `/SILENT`, `/EXTRACT=<folder>`, `/DIAGNOSE`, `/SELFTEST`, `/LOG=<file>`.

## Upgrade

Run the new installer over the old install (or **Repair** in the manager). Unchanged
tools are reused; your music, settings and download history are preserved. Tags on
re-downloaded long tracks may differ from older versions — see `RELEASE_NOTES.md`
(binary-cap correction).

## Uninstall

Manager → **Uninstall** (asks once). By default your music library, settings and
history are **kept**; only program-owned files and the native-messaging registration
are removed. Add `/REMOVEHISTORY` only if you also want the history database deleted.
Unrelated tools (e.g. a system FFmpeg) are never removed.

## Build from source / run tests (developers)

See `../../../DEVELOPMENT.md` and README §Build and test. Release build:
`python scripts/build_release.py --out dist --require-pinned` (needs Zig 0.14.1;
`ZIG=` env or PATH). Tests: `python -m unittest discover -s tests -t tests`
(via venv with numpy + `BMD_TEST_BROWSER=1` for the browser suite) and
`node --test tests/js/*.test.js`.
