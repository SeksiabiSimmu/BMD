# Brave Music Downloader — v3.1.0

Download only content you own or have permission to save. Output: **WAV (24-bit PCM), FLAC (24-bit lossless) or MP3 (320 kbps)**, chosen per download. Tags, BPM, musical key and cover artwork are embedded in the file for every format. Optional loudness normalization, conservative MusicBrainz matching, playlist queue and browser actions. The dashboard is the full application: music library with search and playlists, an integrated player, deep audio analysis, metadata/audio studios, local analytics, and an optional AI assistant (off by default). A lossless export cannot restore the quality of lossy YouTube audio.

> **Status: 3.1.0.** The automated Python, JavaScript, browser and production-build suites pass in CI for this tree; see the repository's `docs/DEVELOPMENT.md` for the commands. Automated suites are not installation testing on other machines: power-loss during install, a PC without Brave, a clean virtual machine, and SmartScreen behaviour of the unsigned file remain unverified. Windows 7 and 32-bit Windows are unsupported (exit code 8). Earlier real-machine verification history is preserved in the repository's git history, not repeated here.

## Install (Windows 10/11, 64-bit)

1. Run **`BraveMusicDownloader-Setup.exe`**. It is a single file: nothing has to be built or unpacked first; setup downloads the pinned tools it needs (an internet connection is required for installation). Windows may warn because the installer is not code-signed (see *Security and limitations*).
2. The **installation manager** opens: it checks the machine and shows every component - Brave, the program files, Python, yt-dlp, Deno, FFmpeg, Native Messaging (with a live helper round trip), the extension's link to the helper - green, yellow, red or grey. Click **Install**.
3. Setup downloads portable Python, yt-dlp, Deno and FFmpeg, checks every one against the SHA-256 pinned for this release, and installs for your Windows user only (`%LOCALAPPDATA%\BraveMusicDownloader\app`). No administrator rights, PATH edits or browser policies.
4. The install is **transactional**: it is built in a staging folder and swapped in only when everything checked out. If anything fails (or the PC loses power), the previous version and registry entries are restored automatically on the next run.
5. **Upgrading?** The manager says an update is available. The installer compares each component against the previous install and only replaces what changed — unchanged Python, yt-dlp, FFmpeg and Deno are reused, so most updates download only the app itself (a few MB). Your music, settings and download history are always kept.
6. When setup completes, it opens the extension folder and `brave://extensions`. Turn on **Developer mode**, click **Load unpacked** and pick the folder (its path is also on your clipboard: `…\app\extension`). Upgrading? Click the extension's reload arrow instead.
7. Open the extension → **Full dashboard → Diagnostics → Run checks**. Files are saved in `Music\Brave Music Downloader` (Artist / Album or Singles folders by default).

**Repair** in the same manager diagnoses first and fixes exactly what is marked (missing or corrupted tools, broken registrations, an interrupted previous setup) — your music, settings and history are kept. **Uninstall** asks once, removes only what the installation record owns, and leaves the manager open. The manager re-checks the installation after every operation.

## Upgrading from 2.7.x

1. Your extension settings carry over automatically (same storage keys), your download history database migrates in place (schema v1 → v5, with a verified backup taken first), and your music files are never touched.
2. Run the 3.1.0 setup and click **Install** (or **Repair** over the existing install). Unchanged pinned tools are reused when their hashes still match, so most upgrades download only the app.
3. **Reload the extension** in `brave://extensions` (reload arrow) — required: the 3.0 extension needs the protocol-2 helper. Until you do, the popup/dashboard may say the helper is *incompatible* (e.g. "Incompatible helper v2.7.2 — run setup to update the helper"); that is expected with a mixed install, not a failure of either component.
4. Run Diagnostics → Run checks; it should name the 3.1.0 helper.

Downgrading to 2.7.x after a schema-v5 database exists is refused by the old helper by design (it cannot read newer schemas); restore the `.pre-3.0*.bak` backup next to `queue.sqlite3` only if you must roll back, and expect to re-queue affected jobs.

## Command line

`BraveMusicDownloader-Setup.exe [options]` — the setup file understands these options:

| Option | Meaning |
| --- | --- |
| *(none)* | open the installation manager: assess the machine, then choose Install, Repair or Uninstall |
| `/MANAGE` | the same, explicitly |
| `/S` (also `/SILENT`, `/VERYSILENT`, `/QUIET`) | install without any window or question |
| `/CONSOLE` | text progress in the console |
| `/UNINSTALL` | remove the installed program (keeps music, settings and history) |
| `/REPAIR` | install again over the existing installation (keeps settings and history) |
| `/DIAGNOSE` | write a diagnosis report; installs nothing |
| `/SELFTEST` | check every file packed into the installer; changes nothing |
| `/EXTRACT=<folder>` | unpack the setup script and the application archive; installs nothing |
| `/?` (also `/HELP`) | show the help |
| `/LOG=<file>` | write the installation log to this file |
| `/ALLOWDOWNGRADE` | install although a newer version is already installed |
| `/REQUIREBRAVE` | stop with exit code 7 when Brave is not installed |
| `/NOSHORTCUTS` | do not create the Start menu entries |
| `/REMOVEHISTORY` | with `/UNINSTALL`: also delete the download history |
| `/ALLOWUNVERIFIED` | accept a tool download whose checksum is unknown (not recommended) |

Exit codes: 0 done · 1 failed · 2 cancelled · 3 installer damaged · 4 a download could not be verified · 5 a newer version is installed · 6 setup is already running · 7 Brave is not installed · 8 this Windows is not supported · 9 nothing is installed to remove · 10 unknown option · 11 not a Brave Music Downloader installer · 12 Windows PowerShell is missing.

## Choosing the output format

The popup and the dashboard's **Settings** page both have a format dropdown (WAV · 24-bit PCM, FLAC · 24-bit lossless, MP3 · 320 kbps). The choice is remembered and used by every entry point — the page button, the right-click menu, the keyboard shortcut, the popup and the dashboard. Metadata (title, artist, album, BPM, musical key, source URL) and the cover artwork are embedded in the file itself for all three formats — WAV carries them in an ID3v2.3 `id3 ` chunk after the audio data. Settings are grouped as **Audio output** (format, metadata embedding, artwork, loudness normalization), **Download behavior** (library organization, notifications, opt-in MusicBrainz matching), and an **Advanced options** disclosure (leading-silence trimming, bandwidth limit).

## Uninstall

Any of these removes the program: **Settings → Apps → Installed apps → Brave Music Downloader → Uninstall**, the Start menu folder *Brave Music Downloader* → **Uninstall Brave Music Downloader**, `BraveMusicDownloader-Setup.exe /UNINSTALL`, or `Uninstall.ps1` from the installed app folder (`%LOCALAPPDATA%\BraveMusicDownloader\app`). Then remove the extension in `brave://extensions`.

By default it **keeps** your music, settings and download history and **removes** the app, its private tools, the temporary cache and the native-host registration. It only removes what the install record says this app owns, only inside its own folders, and only registry entries that still point at this app. Tools it did not install are never touched.

- `Uninstall.ps1 -DryRun` shows what would be removed and changes nothing.
- `Uninstall.ps1 -RemoveHistory` (or `/UNINSTALL /REMOVEHISTORY`) also deletes the history database after you type `DELETE HISTORY`. Your music is never deleted by the uninstaller.

## Troubleshooting

- Setup log: `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`. Helper log (jobs, retries, errors): `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log` (also shown in Diagnostics).
- Setup says **Files are in use**? Close Brave completely (check the system tray), then run setup again. Setup stops the helper right before swapping folders and names the program holding files when it can.
- Dashboard says **Disconnected**? Run this in PowerShell; every FAIL line says what is wrong:
  `& "$env:LOCALAPPDATA\BraveMusicDownloader\app\python\python.exe" "$env:LOCALAPPDATA\BraveMusicDownloader\app\installer\installer_core.py" hostcheck --root "$env:LOCALAPPDATA\BraveMusicDownloader"`
- Setup stops with **exit code 3 (installer damaged)**? The file did not download completely. Download it again and compare its SHA-256 with the value in `SHA256SUMS.txt` published with the release; `BraveMusicDownloader-Setup.exe /SELFTEST` checks a file without installing anything.
- If setup says it could not validate a certificate, it retries through Windows automatically; if downloads still fail, check proxy/antivirus HTTPS scanning and run setup again.
- **Player shows an error?** The file may have been moved/deleted outside BMD (the Library shows "File missing"), or the helper restarted (the player re-sessions once automatically). Re-queueing the track restores the file.
- **Library looks empty after upgrade?** Downloads index as they complete; pre-existing files in the music folder are indexed by the helper's reconcile pass (restart the helper by reloading the extension if needed). Files without BMD's embedded source comment are left unindexed by design.
- **AI assistant says "not enabled"?** It is off by default. Configure a provider (your own OpenAI-compatible endpoint or a local Ollama) under Dashboard → AI assistant; no BMD feature requires it.

## Security and limitations

- The installer is **not code-signed**; SmartScreen and antivirus behavior are untested.
- Downloads use HTTPS and every tool must match the SHA-256 pinned in `tools.lock.json` for this release (Python 3.12.10, yt-dlp 2026.11.23, Deno 2.9.8, FFmpeg 9.1). Each pinned value was cross-checked against something the publisher published separately: the checksum files of the yt-dlp, Deno and FFmpeg releases, and python.org's Sigstore signature. A pinned hash protects against corruption and against a manipulated download, not against a compromised publisher.
- Only installs for the current Windows user. It does not change policies, disable antivirus, or change PATH.
- YouTube extraction depends on yt-dlp and its challenge solver (Deno); it can break when YouTube changes. Run a newer setup to refresh tools.
- The player streams your own library files from a loopback-only service inside the helper (per-boot token, pinned extension origin only); nothing is exposed to your network.
- Browser permissions are minimal: no `tabs` permission (the extension reads the active tab's URL/title only for YouTube tabs via the YouTube host permissions), no all-sites access, and the native host only accepts this extension's pinned ID.

## Files

`extension/` Brave extension · `helper/` audio processing (WAV/FLAC/MP3), SQLite queue, native host · `bridge/` native launcher source · `installer/` setup and uninstall engine and the format of the setup file's payload · `tools/` and `python/` are put in place during setup.
