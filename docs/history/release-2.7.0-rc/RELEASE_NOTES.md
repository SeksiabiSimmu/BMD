# Brave Music Downloader — Release Notes (2.7.0 RC candidate, post-2.7.0 snapshot)

> **Status banner (Phase 23):** Version 2.7.0 was already published on 2026-12-09.
> This candidate contains everything in 2.7.0 **plus** the changes below. It must be
> published under a new version number chosen by the maintainer (2.7.1 or 2.8.0);
> do not reuse 2.7.0 or its download links. No download URLs are asserted here.

## What's new for users

### Fixed: short-track analysis heard the file tail (Phase 20 binary-cap correction)
The helper's binary capture cap was fixed at 50 s of audio while the decoder requests
up to 120 s, so for files over ~50 s the detectors silently analysed the **last**
50 s instead of the opening. The cap is now derived from the decode constants and the
full documented opening stretch reaches the detectors.

**Expect different BPM/key tags on re-downloads of longer tracks.** On the 200-track
validation corpus: BPM changed on 49/200, key on 93/200, E1 classification flipped on
19. No detector thresholds or policies changed — the audio analysed is now the audio
that was always documented. Human-labelled accuracy validation of either span is
still pending (0 human labels collected); treat tags as best-effort measurements.

### New: experimental browser tempo/key preview (opt-in, off by default)
The popup gains a clearly labelled preview that analyses a locally picked audio file
on-device (Web Audio decode + Worker). It never writes tags and never replaces the
Python helper's results; unchecking the option fully disables it. Browser decoding
differs measurably from the FFmpeg production decode, so preview values can differ
from the tags the helper eventually writes. The Python implementation remains the
only authoritative one for file tags.

Also in this snapshot (carried from the 2.7.0 line): structured/contested tempo
reporting, 50–300 BPM range with full-track sampling, honest key refusal, HPCP+EDMA
key detection with KK fallback, clean download filenames (no `[videoId]` suffix,
never overwrites), and wider embedded metadata (composer/publisher/ISRC/disc) across
WAV/FLAC/MP3 with artwork fixes.

## Compatibility & installation

Windows 10/11 64-bit, Brave (Chromium-based; extension loads unpacked in Developer
mode — no store listing). Double-click `BraveMusicDownloader-Setup.exe`; the
installation manager downloads only missing pinned tools (Python, yt-dlp, Deno,
FFmpeg, numpy — each SHA-256-verified), no administrator rights needed. Offline PC:
use `BraveMusicDownloader-Setup-offline.exe`. Upgrading reuses unchanged tools and
preserves music, settings and history. Full steps: `INSTALLATION.md`.

**The installer is not code-signed.** Windows SmartScreen may warn; verify the
SHA-256 in `SHA256SUMS.txt` first (`Get-FileHash`), then "More info → Run anyway".

## Known issues & accuracy limits

- BPM/key accuracy is **not human-validated**; synthetic-fixture parity is not
  real-world accuracy. Key detection refuses ambiguous/modal harmony rather than
  guessing; when it answers it can still be wrong.
- Browser preview: experimental, desktop-Chromium evidence only (Firefox full-pipeline
  parity and Safari unmeasured); values may differ from helper tags.
- Unsigned installer / SmartScreen variance on other machines; clean-VM install not
  re-run for this candidate (temp-root suite validation instead).

## Internal engineering (not user-visible)

Phase 14–22 golden/parity suites, HPCP key-path integration tests, metadata-embed
read-back tests, FFmpeg GPL license/readme now installed with the tools
(`tools/licenses/`), reproducible byte-identical rebuilds verified.
