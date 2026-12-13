# Security

## Reporting a vulnerability

Please report vulnerabilities privately via this repository’s GitHub
**Report a vulnerability** feature (Security tab) — not as a public issue. Include
the version (see `VERSION`), install method (online setup, extension zip, or
`Setup.ps1` + `Application.zip`; older versions also shipped an offline setup),
and reproduction steps. The maintainer will
acknowledge and coordinate a fix and disclosure timeline with you.

## What BMD does with data

- Everything runs locally: no account, telemetry or analytics service. Downloads
  happen only when you queue them, through the helper on your own machine. The
  only server-like surface is a loopback-only (127.0.0.1) media service inside
  the helper that streams your already-downloaded library files to the player
  page: ephemeral port, per-boot random token, pinned extension origin only,
  indexed files only — it never accepts connections from your network.
- Local state: settings and queue-watch state in the extension’s local storage;
  download history in SQLite (`%APPDATA%\BraveMusicDownloader\queue.sqlite3`);
  helper log under `%LOCALAPPDATA%\BraveMusicDownloader\logs\`; install log at
  `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`. Music goes to
  `Music\Brave Music Downloader`.
- The only network destinations are the pinned tool downloads during setup
  (Python, NumPy, yt-dlp, Deno, FFmpeg), YouTube (via yt-dlp), and — only if you
  explicitly enable MusicBrainz matching (off by default since 2.7.2) —
  MusicBrainz/CAA over HTTPS, which then receives the track title and artist.
  If (and only if) you configure an AI provider in Settings, chat messages and
  the library context you choose to attach (track fields/search summaries —
  never file paths or audio bytes) go to that endpoint; the API key stays on
  this machine and is never returned to the extension.

## Security model

- **Pinned tools.** Every tool setup fetches must match the SHA-256 pinned in
  `tools.lock.json` for the release; a mismatch aborts the install. Refresh pins
  only via `scripts/refresh_tool_lock.py`, which re-verifies each hash against the
  publisher’s own checksum/signature evidence. A pin protects against corruption
  and a manipulated download, not against a compromised publisher. The only
  exceptions are explicit opt-ins: `--allow-unverified` (never the default) and
  CLI-only `--reuse-system`, which records the exact system binary path in the
  install manifest for the helper to use (surfaced in diagnostics as not
  app-managed). The helper otherwise fails closed: a missing pinned tool is an
  error to repair, never a silent PATH fallback (since 2.7.2).
- **Least privilege.** Per-user install only (`%LOCALAPPDATA%`): no administrator
  rights, no PATH edits, no browser policies, nothing that disables security
  software.
- **Extension permissions are minimal** (`storage`, `contextMenus`, `notifications`,
  `alarms`, `nativeMessaging`, plus YouTube host permissions). There is deliberately
  no `tabs` permission and no all-sites access; the browser is registered to
  accept native-messaging connections only from this extension’s pinned ID
  (enforced by the browser — the host cannot authenticate its caller over
  stdio), and the service worker checks senders before relaying requests.
- **Deletion boundaries.** Python file deletion goes through `app/helper/bmdfs.py`,
  which refuses paths outside the app’s own folders and never follows symlinks or
  junctions; the PowerShell setup/uninstall sweeps likewise unlink a junction
  itself rather than recursing into its target. The uninstaller removes only what
  the install record says the app owns, and keeps music, settings and history by
  default.
- **Transactional install.** Setup builds in a staging folder, verifies fetched
  downloads against their pins (including a live helper round trip), and swaps
  in only on success; an interrupted setup restores the previous install on the
  next run. Components recognised as unchanged from a previous install are
  reused by their previous manifest’s recorded hashes.

## Sensitive surfaces

Defects are most consequential in: the installer’s download verification and
archive handling (`app/installer/`, `Setup.ps1`), the deletion boundaries in
`app/helper/bmdfs.py`, the native-messaging protocol in
`app/helper/native_host.py`, and the service worker’s sender checks in
`app/extension/background.js`. Reports against these are especially welcome.

## Known limitations

- The installers are **not code-signed** (`release.json` says so). SmartScreen may
  warn; verify downloads against the published `SHA256SUMS.txt`, and
  `Setup.exe /SELFTEST` checks a file’s contents without installing anything.
- YouTube extraction depends on yt-dlp and its Deno challenge solver; it can break
  when YouTube changes. Installing a newer setup refreshes the pinned tools.

## License

Brave Music Downloader is released under the MIT License (see `LICENSE`, also
inside the standalone extension archive). Bundled third-party tools (Python,
NumPy, yt-dlp, Deno, FFmpeg) keep their own licenses. Setup installs a
consolidated `tools/licenses/THIRD-PARTY-NOTICES.txt` (including Deno’s MIT
text and yt-dlp’s Unlicense text) and `tools/licenses/FFmpeg-SOURCE-OFFER.txt`
with GPLv3 corresponding-source directions for the exact FFmpeg build, next to
FFmpeg’s GPL license and README under `tools/licenses/`. Python’s and NumPy’s
license texts additionally survive inside their downloaded archives.
