# Brave Music Downloader

Save audio you own or have permission to save from YouTube as **WAV
(24-bit PCM)**, **FLAC (lossless)** or **MP3 (320 kbps)**, with
title/artist/album tags, BPM, musical key and cover artwork embedded in
the audio file itself.

A Chromium (Brave) extension queues downloads; a small helper that runs
on your own PC does the downloading and conversion. There is no server
and no account.

This tree is version 3.1.0 (see `VERSION` and [`CHANGELOG.md`](CHANGELOG.md)).

## Download

**[⬇ BraveMusicDownloader-Setup.exe](https://github.com/SeksiabiSimmu/BMD/releases/download/v3.1.0/BraveMusicDownloader-Setup.exe)**
— the current official release on the
[v3.1.0 release page](https://github.com/SeksiabiSimmu/BMD/releases/tag/v3.1.0),
which also carries the extension-only zip and `SHA256SUMS.txt`.

The installer is unsigned and downloads its pinned tools (Python, yt-dlp,
Deno, FFmpeg) over HTTPS during installation — installation needs an
internet connection. Verify the download against `SHA256SUMS.txt`
(SmartScreen: "More info → Run anyway").

## Features

- **Downloads** — queue single tracks or whole playlists from the page
  button, right-click menu, `Alt+Shift+M`, popup or dashboard; watch the
  queue, cancel/retry jobs, filter history.
- **Audio & metadata** — WAV/FLAC/MP3 with embedded tags and artwork,
  loudness normalization, conservative MusicBrainz matching (opt-in,
  off by default), clean filenames that never overwrite.
- **Library & player** — every download indexed and searchable
  (full-text + filters/facets), playlists and smart collections,
  duplicate candidates for your review, a track-detail drawer
  (overview, intelligence, metadata, audio, DJ tabs), and an integrated
  player (dashboard bar + popup mini-player, Media Session controls)
  streamed from a token-gated loopback service.

![BMD dashboard Overview: connection health strip, quick download, recent activity and audio profile](docs/assets/screenshots/overview.png)
- **Audio intelligence** — per-track LUFS/true-peak, clipping, silence,
  spectral features and acoustic fingerprint as factual indicators.
  Production BPM/key detection is unchanged and best-effort (see
  Limitations).
- **Studios** — Metadata Studio (in-place tag/artwork editing with undo,
  batch tools) and Audio Studio (normalize/limit/trim/convert with
  protected originals).
- **Optional AI & analytics** — your-own-endpoint assistant (off by
  default, confirm-only actions) and a local-only analytics dashboard.

## Requirements

- Windows 10 or 11, 64-bit. Windows 7 and 32-bit Windows are unsupported
  (setup refuses them with exit code 8).
- Brave is the tested browser. Other Chromium browsers work the same
  way, but are not the tested target.

## Install

1. Download `BraveMusicDownloader-Setup.exe` from the link above and
   double-click it.
2. The installation manager checks every component (Brave, program
   files, pinned tools, Native Messaging, extension link) and shows
   each as working, attention-needed, missing/broken, or not
   applicable. Click **Install**. Setup installs for your Windows user
   only — no administrator rights — and is transactional: a failed or
   interrupted setup leaves the previous install untouched.
3. In Brave, turn on **Developer mode**, click **Load unpacked**, and
   select the extension folder setup opens for you
   (`%LOCALAPPDATA%\BraveMusicDownloader\app\extension`).
4. Open the extension's **Full dashboard → Diagnostics → Run checks**.

Updating is the same one file; unchanged tools are reused. **Repair**
fixes exactly what the manager marks; **Uninstall** removes only what
the installation record owns and keeps your music by default. The full
instructions — upgrades, command-line options (`/S`, `/REPAIR`,
`/UNINSTALL`, `/DIAGNOSE`, `/SELFTEST`, exit codes), uninstall and
installed file locations — are in the installed
[`app/README.md`](app/README.md).

## Documentation

| Need | Document |
| --- | --- |
| Day-to-day use (popup, dashboard, library, player, studios, intelligence, AI, analytics) | [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) |
| Something is broken | [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) |
| Install, upgrade, repair, command line, uninstall | [`app/README.md`](app/README.md) |
| Version history | [`CHANGELOG.md`](CHANGELOG.md) |
| Report a vulnerability | [`SECURITY.md`](SECURITY.md) |
| How BMD is built and tested | [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) |
| BPM/key research evidence | [`evaluations/BPM_KEY_AUDIT.md`](evaluations/BPM_KEY_AUDIT.md) |

The full documentation map is in [`docs/README.md`](docs/README.md).

## Privacy and security

- No telemetry, no cloud analytics, no account, no external service.
  Downloads happen only when you queue them, through the helper on your
  own machine; dashboard analytics are computed locally from your own
  library. The only network destinations are the pinned tool downloads
  during setup, YouTube via yt-dlp, MusicBrainz matching when you
  enable it, and your own AI provider when you configure one.
- Browser permissions are minimal: `storage`, `contextMenus`,
  `notifications`, `alarms`, `nativeMessaging` (pinned extension ID
  only) and YouTube host permissions. There is deliberately no `tabs`
  permission and no all-sites access.
- Every tool the installer fetches must match the SHA-256 pinned in
  `tools.lock.json`; a mismatch aborts the install.
- Please report vulnerabilities privately via the repository's GitHub
  **Report a vulnerability** feature — see [`SECURITY.md`](SECURITY.md).

## Limitations

- The installer is **unsigned**: verify downloads against
  `SHA256SUMS.txt`, and use `Setup.exe /SELFTEST` to check a file.
- **BPM/key accuracy is not human-validated** (0 human labels).
  Tempo has competing metrical interpretations and key detection
  refuses ambiguous harmony rather than guessing; treat tags and
  confidence scores as measurements, not facts. Evidence and limits:
  [`evaluations/BPM_KEY_AUDIT.md`](evaluations/BPM_KEY_AUDIT.md).
- The extension is loaded **unpacked** (Developer mode) rather than
  distributed through an official store — the one step setup cannot do
  silently.
- Optional AI features require **your own provider** configuration and
  are never needed for core functionality.
- YouTube extraction depends on yt-dlp; when YouTube changes, install a
  newer setup to refresh the pinned tools.
- Automated test suites run in CI on every push; they are not a
  substitute for installation testing on other machines (for example a
  clean virtual machine), which remains outstanding — see
  [`docs/HISTORY.md`](docs/HISTORY.md).

## License

Brave Music Downloader is released under the MIT License — see
[`LICENSE`](LICENSE). Bundled third-party tools (Python, yt-dlp, Deno,
FFmpeg) keep their own licenses; see `THIRD-PARTY-NOTICES.txt`.

Download only content you own or have permission to save.
