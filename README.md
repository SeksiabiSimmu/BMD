# Brave Music Downloader

Save audio you own or have permission to save from YouTube as **WAV (24-bit PCM)**,
**FLAC (lossless)** or **MP3 (320 kbps)**, with title/artist/album tags, BPM, musical
key and cover artwork embedded in the audio file itself. A Chromium (Brave) extension
queues downloads; a small helper that runs on your own PC does the downloading and
conversion. There is no server and no account.

## Download — current version 3.0.1

**[⬇ BraveMusicDownloader-Setup.exe](https://github.com/SeksiabiSimmu/BMD/releases/download/v3.0.1/BraveMusicDownloader-Setup.exe)** — the current official release ([v3.0.0 release page](https://github.com/SeksiabiSimmu/BMD/releases/tag/v3.0.1)). Double-click it and follow Install below. The installer is unsigned; compare its SHA-256 with `SHA256SUMS.txt` on the release page (SmartScreen: "More info → Run anyway").

Also on the [same release page](https://github.com/SeksiabiSimmu/BMD/releases/tag/v3.0.1): `BraveMusicDownloader-extension-3.0.1.zip` (the extension alone, for a PC that already has the helper). Note on distribution: 2.7.0 also shipped a separate offline installer for PCs without internet; that artifact is historical. **From 2.7.1 on, BMD is online-only** — the one `Setup.exe` downloads its pinned tools over HTTPS during installation, and no offline installer is produced for current or future releases. Older releases remain in the repository history for reference.

## What's new in 3.0.0

The extension is now the whole application (the Python helper stays an internal local engine):

- **Music library** — every download indexed and searchable (full-text + filters/facets), playlists and smart collections, duplicate candidates (exact-hash proof vs heuristic, never auto-merged).
- **Integrated player** — dashboard playback bar + popup mini-player with queue/repeat/shuffle, Media Session controls and position resume, streamed from a token-gated loopback service.
- **Audio intelligence** — per-track LUFS/true-peak, clipping, silence, spectral features and an acoustic fingerprint, as factual indicators (production BPM/key detection unchanged).
- **Metadata & Audio Studios** — in-place tag/artwork editing with undo, batch tools, normalize/limit/trim/convert with protected originals.
- **Optional AI assistant & analytics** — your-own-endpoint assistant (off by default, confirm-only actions) and a local-only analytics dashboard. No Side Panel in 3.0.0: playback persistence lives in an open dashboard tab.
- **Protocol v2** — negotiated handshake, structured errors, request idempotency, threaded slow lane; schema v5 additive (your data is kept).

See [`RELEASE_NOTES.md`](RELEASE_NOTES.md) for the full notes and [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) for day-to-day use.

## Requirements

- Windows 10/11, 64-bit
- Brave (other Chromium browsers work the same way, but Brave is the tested target)

## Install

1. Download [`BraveMusicDownloader-Setup.exe`](https://github.com/SeksiabiSimmu/BMD/releases/download/v3.0.1/BraveMusicDownloader-Setup.exe).
   Installation needs internet access: setup downloads Python, yt-dlp, Deno and
   FFmpeg from their pinned HTTPS sources and verifies each SHA-256. (The
   separate offline installer linked from the 2.7.0 page was a 2.7.0-era
   artifact; current and future releases are online-only.)
2. Double-click it. The installation manager checks every component (Brave, program
   files, Python, yt-dlp, Deno, FFmpeg, native messaging, the extension link) and
   shows each as working, attention-needed, missing/broken, or not applicable.
   Click **Install**.
3. Setup downloads what is missing, verifies each tool against the SHA-256 pinned
   in `tools.lock.json`, and installs for your Windows user only — no administrator
   rights, no PATH or policy changes. Installation is transactional: a failed or
   interrupted setup leaves the previous install untouched.
4. In Brave, turn on **Developer mode**, click **Load unpacked**, and select the
   extension folder setup opens for you (`%LOCALAPPDATA%\BraveMusicDownloader\app\extension`).
   This is the one step Brave does not allow setup to do silently.
5. Open the extension's **Full dashboard → Diagnostics → Run checks** to confirm
   everything answers. Downloads are saved in `Music\Brave Music Downloader`.

Updating is the same one file; unchanged tools are reused. **Repair** fixes exactly
what the manager marks, keeping your music, settings and history. **Uninstall**
removes only what the installation record owns and keeps your music by default.
The full command-line options (`/S`, `/REPAIR`, `/UNINSTALL`, `/DIAGNOSE`,
`/SELFTEST`, exit codes and more) are in the installed `app\README.md` and in
`BraveMusicDownloader-Setup.exe /?`.

## Usage

- **Page button**: on a YouTube watch page, click *Download this track* under the
  player. The right-click menu (*Queue current track* / *Queue linked YouTube
  track*) and the `Alt+Shift+M` shortcut do the same.
- **Popup**: queue the current track, preview a playlist and select tracks, pick
  the output format (WAV/FLAC/MP3).
- **Dashboard** (Full dashboard): queue single tracks or whole playlists, watch
  the queue, filter and page through history, cancel/retry jobs, change audio
  settings (format, metadata embedding, loudness normalization, artwork,
  MusicBrainz matching, notifications), browse and play the music library,
  use the Metadata/Audio Studios, audio intelligence, AI assistant and
  analytics pages, and run diagnostics. See the
  [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) for the full walkthrough.

The chosen format applies to every entry point. Metadata and artwork are embedded
in the file — WAV carries an ID3v2.3 `id3 ` chunk, FLAC Vorbis comments, MP3 ID3v2 —
and the completion notice reports the detected musical key when one can be told
unambiguously.

## Permissions

| Permission | Why |
| --- | --- |
| `storage` | Settings, the queue-watch state, badge state |
| `contextMenus` | "Queue current track" / "Queue linked YouTube track" |
| `notifications` | Download-complete / failed notices |
| `alarms` | Periodic queue watch while the browser is open |
| `nativeMessaging` | Talk to the local helper (this extension's pinned ID only) |
| Host permissions (youtube.com, music.youtube.com, m.youtube.com, youtu.be) | The page button on YouTube pages, and reading the active YouTube tab's URL/title |

There is deliberately **no `tabs` permission** and no all-sites access: the
extension only sees YouTube pages.

## Privacy and security

- No telemetry and no cloud analytics, no account, no external service.
  Downloads happen only when you queue them, through the helper on your own
  machine; the dashboard analytics are computed locally from your own library.
- The extension keeps its queue, settings and logs locally. The install log is at
  `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`.
- Every tool the installer fetches must match the SHA-256 pinned in
  `tools.lock.json` for the release (Python 3.12.10, yt-dlp 2026.11.23,
  Deno 2.9.8, FFmpeg 9.1); a mismatch aborts the install.
- The installers are **not code-signed** (`release.json` says so). SmartScreen may
  warn; verify a download against the published `SHA256SUMS.txt`, and
  `Setup.exe /SELFTEST` checks a file's contents without installing anything.
- Please report vulnerabilities privately via the repository's GitHub
  **Report a vulnerability** feature (Security tab), with version, install method,
  and reproduction steps — see [`SECURITY.md`](SECURITY.md). The sensitive surfaces
  are the installer's download verification and archive handling, the deletion
  boundaries in `app/helper/bmdfs.py`, the native-messaging protocol in
  `app/helper/native_host.py`, and the service worker's sender checks in
  `app/extension/background.js`.

## How it works

`app/extension` (Manifest V3) sends requests through the service worker over
Chrome Native Messaging to `NativeLauncher` (`app/bridge`), which starts
`app/helper/native_host.py` with the installed Python. The helper keeps the queue
in SQLite (`app/helper/store.py`), downloads with yt-dlp, converts with FFmpeg,
and cleans up through the boundary-checked helpers in `app/helper/bmdfs.py`.
`Setup.ps1` and `app/installer/installer_core.py` perform the transactional
install; the single-file setup gains its payload from the container defined in
`app/installer/payload_container.py`, which the C setup program in
`app/installer/launcher/` reads with the same code.

## Build and test

Requirements: Python 3.12+, Zig 0.14.1, Node 20+ (JavaScript tests), FFmpeg/ffprobe
(audio-pipeline tests), PowerShell 7 (`pwsh`, setup-script tests); Playwright's
Chromium only for the browser suite. Full instructions — setup, test suites, the
release build, debugging and conventions — are in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md). In short: run
`python scripts/restore_binaries.py` once after cloning, then
`PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -t tests`,
`node --test "tests/js/*.test.js"` (every JavaScript suite, discovered by glob — the same form CI runs)
and `python scripts/check_extension.py app/extension`. Suites that need a missing
tool skip with their reason; they
never count as a pass. Payload files must stay LF-only and the PowerShell scripts
ASCII-only; the release build refuses the tree otherwise.

Contributions: work on a branch, keep changes small, and never report a test
result you did not run. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Releasing

`python scripts/build_release.py --out dist --require-pinned` writes the online
setup file, the extension zip, `SHA256SUMS.txt` and `release.json` into `dist/`
(`Setup.ps1` and `Application.zip` are embedded in the installer, not standalone
outputs). Building first removes the previous release's
`BraveMusicDownloader-*` files from the output folder, so only the newest
release is ever kept there — do not accumulate per-version copies of the
outputs elsewhere either. Nothing is signed by the build; signing the finished
installers with `signtool` afterwards is the documented last step, after which
the sums must be regenerated. Publishing a release is a separate, explicit step:
do not upload, tag, or publish without the maintainer's go-ahead.

## Status and known limitations

This tree is version 3.0.1 (see `VERSION` and `CHANGELOG.md`), and 3.0.1 is the current release to download.

For 2.6.1, install, repair, diagnostics, uninstall and live downloads were verified
on a real Windows 10 PC with Brave; 2.7.0 additionally passed the full local and
CI suites, real-browser checks, a framed live download, and packaged
2.6.1→2.7.0 upgrade/uninstall runs against temporary installs. 2.7.2 passed the
full local suites during its remediation — Python tiers, JavaScript, the
PowerShell harness, the C launcher tests, browser checks in Chromium and in
real Brave, and a twice-built byte-identical production build (see
`docs/history/release-3.0-phases/PHASE_2_REMEDIATION_REPORT.md`). 3.0.0 passed
the full local suites in the pinned environment and every CI tier
(fast/standard/security/full) on its tagged commit, with a twice-built
byte-identical clean build (see `docs/history/release-v3.0.0/PUBLICATION_REPORT.md`)
— but neither 2.7.2 nor 3.0.0 has a clean-VM install run yet (recorded owner
override; not claimed as tested).
Still unverified (needs other machines/VMs): power-loss
during install, installation with no internet (the online setup cannot fetch
its pinned tools there), a PC without Brave,
Windows 7/32-bit (refused with exit code 8), and SmartScreen behaviour of the
unsigned installer. YouTube extraction depends on yt-dlp; when YouTube changes,
install a newer setup to refresh the pinned tools.

BPM and key are measured from the audio, and both can be wrong or refused. Tempo
has competing metrical interpretations (a track read at 87 BPM may equally be
heard at 174); when the evidence cannot settle it, the completion notice says the
reading is contested and names the alternative, and the confidence shown is a
score, not a calibrated probability. Key detection refuses to name a key when the
harmony is ambiguous — on a 600-track real-world EDM benchmark it answered 46%
of tracks and was exact on about a quarter of all tracks (about half of the
answered ones), versus perfect scores on synthetic test tones. Treat both tags
as best-effort measurements, not facts.

## Documentation

The full map is in [`docs/README.md`](docs/README.md). The live documents:

| Document | Contents |
| --- | --- |
| [`app/README.md`](app/README.md) | Installation, upgrade, command-line options, uninstall, troubleshooting (installed with the app) |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | Day-to-day use: library, player, studios, intelligence, AI assistant, analytics |
| [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) | Diagnostics, logs and common failures |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, download flow, protocol v2, installer chain, invariants |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Setup, tests, build, debugging, conventions, version-bump checklist |
| [`SECURITY.md`](SECURITY.md) | Vulnerability reporting, data handling, security model |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Contribution short version |
| [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) | Community standards |
| [`CHANGELOG.md`](CHANGELOG.md) | Version history |
| [`BPM_KEY_AUDIT.md`](BPM_KEY_AUDIT.md) | BPM/key detection audit: eight stages, experiments, validation results and limitations |
| [`docs/history/README.md`](docs/history/README.md) | Historical development record: archived phase/stage reports, 3.0 specifications and release evidence (evidence map to retained `evaluations/` artifacts) |

## License

Brave Music Downloader is released under the MIT License — see
[`LICENSE`](LICENSE). The bundled third-party tools (Python, yt-dlp, Deno,
FFmpeg) keep their own licenses.

Download only content you own or have permission to save.
