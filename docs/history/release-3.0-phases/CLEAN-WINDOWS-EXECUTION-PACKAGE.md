# Clean-Windows execution package — BMD 2.7.2 (RC-01)

Exact procedure for the outstanding real-installer validation. Execute only
in an approved disposable Windows 10/11 x64 environment (snapshot before
Step 1, discard/revert after Step 9). Never on the owner's production
profile. Candidate artifacts: verify SHA-256 against the release
`SHA256SUMS.txt` first (`Get-FileHash`), then
`BraveMusicDownloader-Setup.exe /SELFTEST` (expect exit 0).

## Prerequisites

- Disposable VM/Sandbox, internet access (online setup downloads pinned
  tools), snapshot taken. Brave installed (test target) with a throwaway
  profile; note its version.
- Artifacts under test: candidate `BraveMusicDownloader-Setup.exe` (2.7.2),
  published 2.7.1 `BraveMusicDownloader-Setup.exe` (upgrade leg), extension
  zip. Record all SHA-256 hashes.
- Evidence folder (outside the VM image if possible): collect `Install.log`,
  registry exports, shortcut listings, screenshots per step.

## Step 1 — Clean GUI install (2.7.2)

1. Double-click `BraveMusicDownloader-Setup.exe` (no args). Manager opens:
   record component assessments (Brave, program files, tools, NM, extension).
2. Choose **Install**; accept any Brave-close prompt. Expect pinned downloads
   with hash verification, shortcuts created, ARP registered, manager ends
   with extension-load instructions.
3. Assertions:
   - `%LOCALAPPDATA%\BraveMusicDownloader\app` layout complete; `tools\`
     contains yt-dlp/ffmpeg/ffprobe/deno + `tools\licenses\`
     (`THIRD-PARTY-NOTICES.txt`, `FFmpeg-SOURCE-OFFER.txt`, FFmpeg LICENSE/README).
   - `install-manifest.json` owned components match the lock pins.
   - Registry: `reg query HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.bravemusic.downloader`
     and the Chrome equivalent both return the installed
     `…\app\bridge\com.bravemusic.downloader.json` path; JSON inside has
     `allowed_origins` exactly `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/`
     and `path` = the installed `BraveMusicNativeHost.exe`.
   - ARP: `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\BraveMusicDownloader`
     exists with DisplayName/DisplayVersion 2.7.2/UninstallString.
   - Start Menu: `Brave Music Downloader` folder with shortcuts whose targets
     resolve inside the install dir (no temp paths).
   - `BraveMusicDownloader-Setup.exe /DIAGNOSE` report written; all ok.

## Step 2 — Extension + first real use

1. Brave (throwaway profile): `brave://extensions` → Developer mode → Load
   unpacked from the installed `app\extension` (or the candidate extension
   zip). Expect pinned ID `lliokngbogdlnnjffdfgdjabpmjpobab`, popup Connected
   v2.7.2.
2. Queue a short lawful test track via the page button on music.youtube.com;
   verify completion, file plays (ffprobe), tags present, history row exists.
   Verify the YTM volume slider is intact (button floats, no layout crush).
3. Verify MusicBrainz default OFF: the job's stored payload has
   `musicbrainz:false`; enable the toggle and confirm matching is attempted.

## Step 3 — Seed preservation data

Record hashes of: the downloaded music file(s), `queue.sqlite3`, one
extension setting (e.g. format), `install-manifest.json`.

## Step 4 — Upgrade (genuine baseline → candidate)

1. Revert to snapshot; install published **2.7.1** (`/S`), repeat Step 2
   briefly (health ok), seed as in Step 3.
2. Run candidate 2.7.2 setup (GUI Install over existing). Expect reuse of
   unchanged tools, version transition recorded, no duplicate install state.
3. Assert: seeded music hash unchanged, history+library intact, setting
   intact, NM registration still correct, hostcheck/diagnostics ok,
   extension still Connected v2.7.2 after Brave restart.
4. Interruption leg (optional, bounded): during a second `/REPAIR` run,
   kill setup mid-download; rerun setup → completes, state consistent.

## Step 5 — Silent install (fresh snapshot)

1. `BraveMusicDownloader-Setup.exe /S` — expect exit 0, no windows.
2. Repeat Step 1 assertions (layout, registry, ARP, shortcuts, NM JSON).
3. `BraveMusicDownloader-Setup.exe /S` again (idempotent reinstall over
   itself): exit 0, no duplicate registrations/shortcuts.

## Step 6 — Uninstall (default preserve)

1. `BraveMusicDownloader-Setup.exe /UNINSTALL` (or ARP uninstall).
2. Assert: app folder removed; NM keys (both browsers) removed; ARP entry
   removed; Start Menu folder removed; seeded music, `queue.sqlite3`,
   settings all preserved byte-identical; no orphan processes
   (`BraveMusicNativeHost`, `yt-dlp`, python helpers) remain.

## Step 7 — Reinstall

1. `BraveMusicDownloader-Setup.exe /S`. Assert registrations recreated,
   seeded library entry resolves (no re-download needed), extension loads
   in Brave with same ID and settings intact, one download completes.

## Step 8 — Failure capture

Any assertion failure: stop, record exact step/exit code/log tail, preserve
`Install.log` (`%LOCALAPPDATA%\BraveMusicDownloader\Install.log`) and
`helper.log`, screenshot, registry exports. Do not retry-fix mid-run;
report as FAIL with evidence.

## Step 9 — Cleanup

Revert snapshot / discard VM. Verify nothing persists on the host operator
machine. Attach evidence bundle (logs, exports, hashes, screenshots,
versions) to the release record; close or keep-open RC-01 accordingly.
