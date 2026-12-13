# BMD 3.0.0 — Installation, Upgrade & Troubleshooting

## Install (fresh)

1. Download `BraveMusicDownloader-Setup.exe` and `SHA256SUMS.txt` from the release page; compare the setup file's SHA-256 with the published sum. Optionally run `BraveMusicDownloader-Setup.exe /SELFTEST` — it verifies every packed file and changes nothing.
2. Run the setup file. It is unsigned (recorded owner decision): Windows SmartScreen may warn — verify the hash first, then choose *More info → Run anyway* only if it matches.
3. In the installation manager click **Install**. Setup downloads the pinned Python/yt-dlp/Deno/FFmpeg (internet required), verifies each SHA-256, and installs per-user under `%LOCALAPPDATA%\BraveMusicDownloader` — no admin rights, no PATH or policy changes.
4. When setup finishes it opens the extension folder and `brave://extensions`: enable **Developer mode**, click **Load unpacked**, and select the folder it shows (its path is also copied to your clipboard).
5. Open the extension → **Full dashboard → Diagnostics → Run checks**. Music is saved to `Music\Brave Music Downloader`.

Command-line options (`/S`, `/CONSOLE`, `/REPAIR`, `/DIAGNOSE`, `/SELFTEST`, `/EXTRACT=`, `/LOG=`, `/UNINSTALL`, …) are listed by running the setup with `/?` and in `app/README.md` (shipped with the app).

## Upgrade from 2.7.x

1. Note your current extension's stored settings carry over automatically (same storage keys); your download history database migrates in place (schema v1 → v5, verified backup taken first) and your music files are never touched.
2. Run the 3.0.0 setup and click **Install** (or `/REPAIR` over the existing install). Unchanged pinned tools are reused when their hashes still match, so most upgrades download only the app.
3. **Reload the extension** in `brave://extensions` (reload arrow) — required: the 3.0 extension needs the protocol-2 helper. Until you do, the popup/dashboard will say the helper is *incompatible* (e.g. "Incompatible helper v2.7.2 — run setup to update the helper"); that is expected with a mixed install, not a failure of either component.
4. Run Diagnostics → Run checks; it should name the 3.0.0 helper.

Downgrading below 3.0.0 after a schema-v5 database exists is refused by the old helper by design (it cannot read newer schemas); restore the `.pre-3.0*.bak` backup next to `queue.sqlite3` only if you must roll back, and expect to re-queue affected jobs.

## Troubleshooting

- **"Disconnected" / incompatible helper:** run Diagnostics → Run checks (deep). The check verifies tool hashes, the NM registration, and a live round trip. If it names a missing/broken component, run setup → Repair, then reload the extension.
- **Setup says files are in use:** close Brave completely (check the tray), then run setup again; setup names the locking program when it can.
- **Exit code 3 (installer damaged):** re-download and compare SHA-256; `/SELFTEST` validates a file without installing.
- **Player shows an error:** the file may have been moved/deleted outside BMD (Library shows "File missing"), or the helper restarted (the player re-sessions once automatically). Re-queueing the track restores the file.
- **Library looks empty after upgrade:** downloads index as they complete; pre-existing files in the music folder are indexed by the helper's reconcile pass (restart the helper by reloading the extension if needed). Files without BMD's embedded source comment are left unindexed by design.
- **AI assistant says "not enabled":** it is off by default. Configure a provider (your own OpenAI-compatible endpoint or a local Ollama) under Dashboard → AI assistant; no BMD feature requires it.
- **Logs:** helper log `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log`; install log `…\Install.log`. Diagnostics exports a support bundle from the dashboard (redacted; no API keys or chat content).
