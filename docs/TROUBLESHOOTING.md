# Troubleshooting

Diagnostics and problem resolution live here. Install, upgrade, repair,
command-line and uninstall instructions are authoritative in the shipped
[`app/README.md`](../app/README.md) (also installed as
`%LOCALAPPDATA%\BraveMusicDownloader\app\README.md`) — this page links
there instead of copying those steps.

## First checks

- **Dashboard → Diagnostics → Run checks (deep).** Verifies tool hashes, the
  Native Messaging registration and a live helper round trip. If it names a
  missing/broken component, run setup → **Repair**, then reload the extension.
- **Helper log:** `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log`
  (also shown in Diagnostics). **Install log:** `…\Install.log`.
  Diagnostics can export a redacted support bundle (no API keys or chat content).
- **Downloaded file suspect?** Compare SHA-256 with `SHA256SUMS.txt` on the
  release page and run `BraveMusicDownloader-Setup.exe /SELFTEST` — it checks
  a file without installing anything. Exit code 3 means the download was damaged.

## Common cases

- **"Disconnected" / incompatible helper:** run setup to upgrade/repair the
  helper, then reload the extension in `brave://extensions`. The 3.0 extension
  requires the protocol-2 helper; a 2.7.x helper reports as incompatible with
  a repair hint until setup updates it.
- **Setup says files are in use:** close Brave completely (check the system
  tray), then run setup again; setup names the locking program when it can.
- **Player shows an error:** the file may have been moved/deleted outside BMD
  (Library shows "File missing"), or the helper restarted (the player
  re-sessions once automatically). Re-queueing the track restores the file.
- **Library looks empty after upgrade:** downloads index as they complete;
  pre-existing files in the music folder are indexed by the helper's reconcile
  pass (restart the helper by reloading the extension if needed). Files
  without BMD's embedded source comment are left unindexed by design.
- **AI assistant says "not enabled":** it is off by default. Configure a
  provider (your own OpenAI-compatible endpoint or a local Ollama) under
  Dashboard → AI assistant; no BMD feature requires it.
- **Setup cannot validate a certificate / downloads fail:** setup retries
  through Windows automatically; if it still fails, check proxy/antivirus
  HTTPS scanning and run setup again.

## Command-line options and exit codes

See the table in [`app/README.md`](../app/README.md) (`/?` on the setup file
prints the same list). Exit code 3 = installer damaged (re-download and
compare hashes); 9 = nothing installed to remove.

## Still stuck?

Open a
[bug report](https://github.com/SeksiabiSimmu/BMD/issues/new?template=bug_report.md)
with version, install method, Diagnostics output and reproduction steps.
For security vulnerabilities, follow [`SECURITY.md`](../SECURITY.md) instead
of opening a public issue.
