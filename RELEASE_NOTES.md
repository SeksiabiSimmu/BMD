# Brave Music Downloader 2.7.2 — release notes

2.7.2 is a remediation release on top of 2.7.1: it ships the YouTube Music
button fix that landed after 2.7.1 was published, makes the MusicBrainz lookup
opt-in, hardens tool execution, and completes third-party license distribution.
Detector thresholds and policies are unchanged. BPM/key accuracy remains
**not human-validated** (0 human labels collected); treat tags as best-effort
measurements.

## Fixed

- **YouTube Music button no longer crushes the volume slider.** The page button
  previously widened the player bar's control cluster (measured live: the
  volume slider collapsed and its knob was covered). It now floats in a
  shadow-DOM host fixed above the player bar and takes no layout space. Watch
  and Shorts keep the inline actions-row button.
- **A stalled enqueue no longer sticks on "Queuing...".** If the background
  worker dies mid-request, the click now times out cleanly (with the usual
  retry guidance) instead of waiting forever.
- **CI standard tier restored** (locked-FFmpeg step invoked the binary by bare
  name in the same shell that appended PATH). No user-facing change.

## New / changed

- **MusicBrainz metadata matching is now opt-in (off by default).** A fresh
  install sends nothing to MusicBrainz. Turn on "Match MusicBrainz metadata"
  in the popup or dashboard to enable matching; your existing stored choice,
  if you ever made one explicitly, is preserved exactly.
- **Fail-closed tool lookup.** Only the app-managed yt-dlp/ffmpeg/ffprobe/deno
  copies run — or the exact system path recorded when you explicitly installed
  with `--reuse-system`. If a pinned tool goes missing you now get a clear
  "reinstall/repair" error instead of a silent PATH fallback, and Diagnostics
  flags any recorded system binary as not app-managed.
- **Tempo/key and update-check failures are logged** instead of silently
  omitting tags / degrading state.

## Packaging / security

- Setup installs `tools/licenses/THIRD-PARTY-NOTICES.txt` (Python PSF, NumPy,
  yt-dlp Unlicense, Deno MIT — full texts where required) and
  `tools/licenses/FFmpeg-SOURCE-OFFER.txt` (GPLv3 corresponding-source
  directions for the exact FFmpeg build), alongside FFmpeg's GPLv3 text.
  The standalone extension zip now includes BMD's MIT `LICENSE`.
- All tools remain SHA-256-pinned; the `--require-pinned` release gate now also
  verifies the license documents, every version header and the README release
  URLs. `release.json` records the source commit the artifacts were built from.
- CI adds hash-pinned gitleaks and Ruff (blocking), Dependabot, and advisory
  pip-audit for dev dependencies. Shipped runtime tools are unchanged pins.
- The installer is **not code-signed** (unchanged); verify SHA-256 via
  `SHA256SUMS.txt`, then SmartScreen "More info → Run anyway".

## Compatibility & upgrade

Windows 10/11 64-bit, Brave with the extension loaded unpacked (Developer mode).
Upgrading from 2.7.0 or 2.7.1 reuses unchanged tools and preserves music,
settings and history — including your MusicBrainz preference, whatever it was
stored as. Extension/native-host version checks accept the 2.7.2 pair; an
older helper is reported out of date by the manager rather than silently
mismatched.

## Known limitations

- BPM/key not human-validated; key refuses ambiguous/modal harmony rather than
  guessing; confidence values are scores, not probabilities.
- Browser preview: Chromium evidence only (Firefox full-pipeline key parity and
  Safari unmeasured); experimental and off by default.
- Clean-VM install/upgrade validated via automated temp-root suites, not a
  disposable VM. Power-loss mid-install, no-Brave PCs, Windows 7/32-bit refused.
- The extension's service-worker keep-alive is covered by unit tests with fake
  timers; the idle-termination path itself still needs a manual check in a
  real Brave profile (leave it idle over a minute, then click Save).
- Cancelling while a long preview or deep diagnostics check is running waits
  for that operation to finish first (downloads themselves always cancel
  promptly once the cancel is read).
