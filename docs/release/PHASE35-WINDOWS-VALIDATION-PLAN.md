# Phase 35 — disposable Windows validation plan (prepared in Phase 2, not executed)

Status: **BLOCKED on environment, by design.** No step below was run during
Phase 2, and none may be run on the owner's production Windows profile.
Execution requires a disposable Windows 10/11 64-bit environment (VM snapshot
or Windows Sandbox) created **with the owner's approval** — enabling
Hyper-V/Windows Sandbox is an owner decision, not an agent action.

Installer self-tests (`//SELFTEST`), Wine/stub runs and the temp-root suites are
substitutes only and do not count as evidence for any step here (see
`docs/history/release/PHASE-35-REPORT.md`, verdict D. BLOCKED).

## Prerequisites

- Disposable Windows 10/11 x64 VM or Sandbox, snapshot taken before Step 1,
  internet access (the online setup downloads its pinned tools), ability to
  revert/discard the environment afterwards.
- Brave installed in the VM (the tested target), with a throwaway profile.
- Candidate artifacts under test (regenerate at publish time; hashes below are
  the Phase 2 *diagnostic* build's, for format reference only):
  `BraveMusicDownloader-Setup.exe`, `BraveMusicDownloader-extension-2.7.2.zip`,
  `SHA256SUMS.txt` — verify every file's SHA-256 against `SHA256SUMS.txt`
  before running anything, and run `BraveMusicDownloader-Setup.exe /SELFTEST`.
  (Phase 3 diagnostic reference: Setup.exe sha256
  `2cef82549edb20bb3b0844073f381d60938ee3e528219e0b77bc5f3912ad38ea`,
  extension zip `c9dd467b3efc040759b603447ea0f990349437b97085906b727e838e284e7e48`.)
- The published 2.7.1 (or 2.7.0) setup for the upgrade leg: the v2.7.1 GitHub
  release assets are public and hash-pinned.
- Seeded user data prepared *inside* the VM after first install (Step 2).

## Procedure

### 1. Clean online installation (2.7.2, real binary)
1. `BraveMusicDownloader-Setup.exe /SELFTEST` — expect exit 0, installs nothing.
2. Install: GUI manager (default) or `BraveMusicDownloader-Setup.exe /S`
   (silent). Expect: pinned tools downloaded and hash-verified, per-user install
   under `%LOCALAPPDATA%\BraveMusicDownloader`, shortcuts/manager present.
3. Evidence: `%LOCALAPPDATA%\BraveMusicDownloader\Install.log`, manager
   component list screenshot, `tools/licenses/` contains
   `THIRD-PARTY-NOTICES.txt` and `FFmpeg-SOURCE-OFFER.txt`.

### 2. Seed user data
- Download one test track through the helper (Step 4) so `Music\Brave Music
  Downloader\` holds a file and `%APPDATA%\BraveMusicDownloader\queue.sqlite3`
  holds history/library rows. Note the file's hash. Toggle a recognisable
  extension setting (e.g. format MP3) in the Brave profile.

### 3. Upgrade 2.7.1 → 2.7.2 with seeded data
1. (Order variant: install 2.7.1 first, seed, then run 2.7.2 setup over it.)
2. Run the 2.7.2 setup (`/S` or GUI Install). Expect component reuse/repair,
   no downgrade refusal (2.7.2 > 2.7.1).
3. Assert: seeded music file byte-identical, `queue.sqlite3` history/library
   rows intact, extension setting preserved, `find_existing` resolves the
   seeded track (Diagnostics deep check reports tools hash-matching).

### 4. Native Messaging identity + real Brave round trip
1. `reg query HKCU\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.bravemusic.downloader`
   and check the JSON `allowed_origins` is exactly
   `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/`.
2. In Brave: `brave://extensions` → Developer mode → Load unpacked (extension
   folder from the installed app, or unpack the extension zip). Expect the
   toolbar/pinned ID `lliokngbogdlnnjffdfgdjabpmjpobab`, popup shows
   Connected with version 2.7.2.
3. Queue the current YouTube Music track via the page button; expect a real
   download (helper log + output file), volume slider geometry intact on
   music.youtube.com, and no "Queuing..." hang.
4. Privacy check: with defaults untouched, confirm no MusicBrainz request is
   made (helper log shows metadata match disabled); enable the toggle and
   confirm matching is attempted and failures degrade gracefully.

### 5. Uninstall
- Run the manager's Uninstall (or `BraveMusicDownloader-Setup.exe /UNINSTALL`)
  **without** history removal. Expect: program files and Native Messaging
  registration removed; seeded music, settings (extension storage) and
  `queue.sqlite3` history preserved; anything not owned by the app untouched.

### 6. Reinstall
- Run 2.7.2 setup again. Expect: clean install, Brave load still works with the
  same extension ID/profile settings, seeded library entry resolves without
  re-downloading.

### 7. Failure recovery (manual, bounded)
- Terminate setup mid-download (kill the process during tool fetch), then
  re-run setup: expect recovery to a working install or a clean restore of the
  previous state, never a half-swapped app folder.
- Corrupt one pinned tool file in `tools\`, then run Repair (`/REPAIR`):
  expect hash verification in Diagnostics to flag it pre-repair and pass after.
- Downgrade guard: run the 2.7.1 setup over 2.7.2 — expect refusal; only an
  explicit `/ALLOWDOWNGRADE` proceeds.

### 8. Rollback / cleanup
- Revert to the pre-Step-1 snapshot (or discard the VM). Nothing from this plan
  may touch the owner's production profile, music library or databases.

## Evidence to capture per run
`Install.log`, helper log (`%LOCALAPPDATA%\BraveMusicDownloader\logs\`),
Diagnostics export (deep), registry export of both NativeMessagingHosts keys,
screenshots of manager/Brave states, exit codes, and the before/after hashes
of seeded files. Record machine/Windows/Brave versions with the results.

## Explicitly out of scope
Power-loss simulation, Windows 7/32-bit (refused by design), no-Brave PCs and
SmartScreen behaviour — each needs its own machine class and approval.
