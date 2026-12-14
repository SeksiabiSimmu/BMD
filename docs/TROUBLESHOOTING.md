# Troubleshooting

Find your symptom below. Fixes are ordered least-destructive first:
**reload the extension → run Diagnostics checks → run setup Repair →
reinstall** (last resort). Repair and reinstall both keep your music,
settings and download history; reinstall is only needed when Repair cannot
fix the marked component.

**Logs:** install log `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`;
helper log `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log` (also in
Diagnostics). Install/upgrade/repair/uninstall instructions ship in
[`app/README.md`](../app/README.md).

## Dashboard does not open correctly

- **Symptoms:** blank or half-rendered dashboard; sidebar buttons do nothing.
- **Likely cause:** stale extension copy after an upgrade, or the service
  worker stopped (Brave sleeps idle workers).
- **Diagnose:** reload the extension (below) and reopen. Check
  `brave://extensions` for errors on the BMD card.
- **Fix:** in `brave://extensions`, click the BMD **reload** arrow, then
  reopen the dashboard. If the page still misbehaves, remove and re-add the
  extension from the exact folder setup opened
  (`%LOCALAPPDATA%\BraveMusicDownloader\app\extension`) — a copy made
  without the manifest gets a *different extension ID* and the helper will
  refuse it.
- **Escalate:** Diagnostics summary line + browser console text; reinstall
  via setup only after a reload and re-add fail.

## Popup opens slowly

- **Symptoms:** popup takes seconds to become interactive.
- **Likely cause:** first helper connection after browser start (the helper
  may be waiting for a previous instance to release its lock), or many
  queued jobs being read back.
- **Fix:** usually one-off — open the popup a second time. If every open is
  slow, run Diagnostics → *Run checks*; a *deep* check verifies each tool
  file hash and takes longest on first run.

## Helper disconnected / "Disconnected" everywhere

- **Symptoms:** sidebar and Overview say *Disconnected*; lists settle to
  "unavailable" messages; Diagnostics summary is not Healthy.
- **Likely cause:** helper not running (browser restarted it lazily),
  registration missing, or the wrong extension copy loaded.
- **Diagnose:** Diagnostics page — its summary distinguishes *Missing*
  (no registration found), *Incompatible* (wrong extension ID or old
  helper) and *Unknown* (could not verify). One-click host check from
  PowerShell (every FAIL line says what is wrong):
  `& "$env:LOCALAPPDATA\BraveMusicDownloader\app\python\python.exe" "$env:LOCALAPPDATA\BraveMusicDownloader\app\installer\installer_core.py" hostcheck --root "$env:LOCALAPPDATA\BraveMusicDownloader"`
- **Fix:** reload the extension first (this restarts the helper connection).
  *Missing* → run setup **Repair** (or Install), then reload. *Incompatible
  / forbidden* → load the exact folder setup opened, then reload — do not
  reinstall from a copied folder.
- **Escalate:** helper log tail + Diagnostics summary text.

## Incompatible helper version

- **Symptoms:** "Incompatible helper v2.7.x — run setup to update the
  helper"; queue actions refuse to run.
- **Cause:** the 3.0 extension needs a protocol-2 helper; older helpers are
  rejected deliberately.
- **Fix:** run the current setup once (it updates the helper in place,
  keeping music/settings/history), then **reload the extension** — until
  you do, a mixed install may still report incompatibility. This is
  expected, not a failure of either component.

## Native Messaging failure (forbidden / not found)

- **Symptoms:** connection errors mentioning *forbidden* or *not found*;
  Diagnostics shows *Incompatible* or *Missing*.
- **Cause:** *forbidden* = the loaded extension's ID is not the pinned one
  (wrong folder, or folder copied without the manifest `key`). *Not found*
  = no native-host registration exists.
- **Fix:** *forbidden* → load `%LOCALAPPDATA%\BraveMusicDownloader\app\extension`
  in `brave://extensions` and remove any other BMD copy. *Not found* →
  setup **Repair** re-registers the host. Neither needs a full reinstall
  unless Repair itself fails.

## Extension not reloaded after upgrade

- **Symptoms:** after running setup, the popup/dashboard still shows the old
  behavior or a mixed-version incompatibility.
- **Fix:** click the **reload** arrow on the BMD card in
  `brave://extensions`. Browsers do not silently swap unpacked extensions;
  the old service worker keeps serving until reloaded.

## Downloads stuck (queued/running forever)

- **Symptoms:** a job sits at 0% or a fixed percentage across refreshes.
- **Likely cause:** network stall, YouTube-side throttling, or a wedged
  download process.
- **Diagnose:** Downloads → the job's message line; then the helper log tail
  for the job id.
- **Fix:** *Cancel* the job, then *Retry*. Cancel during the active stage
  kills the download process; if the helper itself is wedged, reload the
  extension (restarts the helper) and retry. Progress that stalls inside a
  single stage beyond ~2 minutes is a helper/network problem, not a UI one.

## Downloads fail immediately

- **Symptoms:** jobs land in Errors with a message (extraction failed,
  HTTP error, tool missing).
- **Diagnose:** read the error line on the job (JSON-stripped URLs are
  intentional); Diagnostics tool cards show per-tool Healthy/Attention/
  Missing with versions and paths.
- **Fix:** *Missing* tool → setup **Repair**. YouTube-side extraction
  failures usually mean YouTube changed its pages — install a newer setup
  to refresh the pinned yt-dlp/Deno, then Retry. Repeated
  `PreconditionError`/auth messages are usually video availability
  (age/region/private), not BMD.

## Playlist preview fails / imports nothing

- **Symptoms:** preview errors, empty preview, or "0 queued" after import.
- **Diagnose:** the URL must be a `playlist?list=…` (or watch-with-`list=` interpreted as playlist only in the popup/dashboard prefill); a plain
  watch URL is refused in the page. Empty preview means the playlist has no
  public entries yt-dlp can read.
- **Fix:** correct the URL; for very large playlists only the first 200
  tracks preview. After importing, rows are badged *Queued*, *Already
  queued* or *Already downloaded* — "0 queued" with all rows badged is the
  duplicate-protection working, not a failure.

## Library appears empty

- **Symptoms:** Library shows no tracks, or stats say 0.
- **Likely cause:** helper disconnected (list settles to *unavailable*,
  distinct from empty), or the music folder is not where BMD expects.
- **Fix:** if it says *unavailable*, fix the connection first (above). If it
  says *No tracks yet*, downloads index as they complete; pre-existing files
  in `Music\Brave Music Downloader` are indexed by the helper's reconcile
  pass — restart the helper by reloading the extension. Files without BMD's
  embedded source comment are left unindexed by design.

## Track missing from library / "File missing"

- **Symptoms:** a track is listed but flagged *File missing*, or a finished
  download never appears.
- **Cause:** the file was moved/deleted outside BMD, or its filename no
  longer resolves (custom `BMD_OUTPUT` changes).
- **Fix:** re-queue the track to restore the file. Library health (*Run
  checks* in the Library) lists missing files and size drift without
  changing anything.

## Player does not start / playback interrupted

- **Symptoms:** pressing Play shows the bar but no sound; the bar's error
  line says playback failed; playback stops when the dashboard tab closes.
- **Likely cause:** file missing/unsupported (error line says so), helper
  restarted (media token rotated — the player re-sessions once
  automatically), or the dashboard surface that owned playback was closed.
- **Fix:** check the error line in the playback bar first. For a missing
  file, re-queue the track. Playback persistence lives in an open dashboard
  tab (no Side Panel in 3.0.x) — reopen the dashboard and press Play; the
  popup mini-player mirrors the same state while a dashboard tab is open.

## Artwork missing

- **Symptoms:** fallback tile in library rows/player; artwork_source empty.
- **Cause:** the source video had no artwork, artwork download was disabled
  in Settings, or MusicBrainz matching is off (opt-in).
- **Fix:** enable *Save cover artwork* (Settings → Audio output); for an
  existing track, Metadata tab → Artwork → paste an HTTPS image URL or
  *From MusicBrainz* (requires matching; failures are reported in the tab).

## Metadata changes fail to save

- **Symptoms:** *Save tags* errors, or "not saved" status.
- **Diagnose:** the status line carries the helper's message; out-of-range
  BPM/year and malformed keys are refused in the page before sending.
- **Fix:** correct the flagged field. If the file was moved/locked since
  indexing, re-check *File present* on the Overview tab, then retry. A WAV
  whose ID3 injection fails keeps its audio and records `metadata_error`
  on the job — remove the file in Explorer and re-queue to rewrite it cleanly.

## Audio processing fails (normalize/limit/trim/convert)

- **Symptoms:** *Process*/*Convert copy* ends in an error status.
- **Likely cause:** source file missing, undecodable audio, or output-limit
  reached (queue history full — clear finished jobs first).
- **Fix:** read the status line; the original is untouched on failure
  (processing is temp-validated before any swap). Retry after fixing the
  cause; *Restore backup* remains available either way.

## Restore backup fails

- **Symptoms:** "No backup exists for this track" or a swap error.
- **Cause:** no `.bmd-backup` beside the file (never processed, or already
  restored — restore is a swap, so a second restore toggles back), or the
  backup was moved/deleted outside BMD.
- **Fix:** none needed if you already restored. Otherwise re-run the
  processing operation to create a fresh backup; never delete `.bmd-backup`
  files manually unless you mean to discard the pre-processing original.

## AI assistant unavailable

- **Symptoms:** chat errors, "not enabled", provider timeouts.
- **Diagnose:** Configuration panel state — *None* disables the fields by
  design; cloud providers need a saved key (the status line warns when one
  is missing); endpoints must be HTTPS (HTTP loopback only).
- **Fix:** enable a provider, save, and send again. Connection failures are
  reported verbatim (provider unreachable vs rejected key). Disabling the
  assistant never affects downloads, library or playback.

## Analytics unavailable

- **Symptoms:** blank cards or the unavailable message on Analytics.
- **Cause:** helper disconnected (settled message shown), or empty library
  (counts legitimately read "No tracks yet"; analysis percentages read
  no-data until tracks are analysed).
- **Fix:** restore the connection. "No tracks have been analysed yet" is a
  state, not an error — deep analysis is per-track from the Library.

## Dependency missing or mismatch

- **Symptoms:** Diagnostics tool card reads *Missing*, *Attention required*
  (system copy / hash mismatch), or *Unknown* (integrity not recorded).
- **Fix:** run setup **Repair** — it restores only marked components from
  their pinned, hash-verified sources and keeps your data. A tool that
  merely *exists* on PATH is not treated as healthy by Diagnostics; the
  private pinned copies are.

## Installation or repair failure

- **Symptoms:** setup exits non-zero; "Files are in use"; exit code 3.
- **Diagnose:** exit codes — 3 = installer damaged (re-download, compare
  `SHA256SUMS.txt`, verify with `Setup.exe /SELFTEST`), 8 = unsupported
  Windows (needs Windows 10/11 64-bit), 5 = a newer version is installed.
  Full table: [`app/README.md`](../app/README.md). Install log:
  `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`.
- **Fix:** *Files are in use* → close Brave completely (check the tray),
  then run setup again; setup stops the helper right before swapping
  folders and names the locking program when it can. Installs are
  transactional: a failed setup restores the previous install — re-run
  Repair rather than reinstalling from scratch.
- **Escalate:** a bug report with version, install method, Diagnostics
  summary text and log tails (no API keys — BMD never logs them). Security
  issues follow [`SECURITY.md`](../SECURITY.md), not a public issue.
