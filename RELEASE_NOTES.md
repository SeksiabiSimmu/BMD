# Brave Music Downloader 2.7.1 — release notes

2.7.1 is a hardening release on top of 2.7.0. Detector thresholds and policies
are unchanged. BPM/key accuracy remains **not human-validated** (0 human labels
collected); treat tags as best-effort measurements.

## Fixed

- **Short-track analysis heard the file tail instead of the opening (Phase 20).**
  The helper's binary capture cap was fixed at 50 s of audio while the decoder
  requests up to 120 s, so files over ~50 s were analysed from their last 50 s.
  The cap is now derived from the decode constants; the full documented opening
  stretch reaches the detectors. **Expect BPM/key tags on re-downloads of longer
  tracks to differ in some cases** (validation corpus: BPM changed on 49/200,
  key on 93/200, E1 flips on 19). No thresholds changed.
- **MusicBrainz covers now reach the FLAC/MP3 encoder** (previously the fetched
  bytes were never written to the temp cover file); unusable covers are dropped
  with a warning instead of failing the encode.

## New / changed

- **Experimental browser tempo/key preview (opt-in, off by default).** On-device
  estimate from a locally picked file; labelled experimental, never writes tags,
  never replaces the Python helper's authoritative results. Browser decoding
  differs from the FFmpeg production decode, so preview values may differ.
- **Clean download filenames** — no `[videoId]` suffix; legitimate bracketed
  title text preserved; existing files are never overwritten.
- **Wider embedded metadata** — composer, publisher, ISRC and disc totals across
  WAV/FLAC/MP3 whenever the source provides them.

## Packaging / security

- FFmpeg's GPLv3 LICENSE and README now install with the tools
  (`tools/licenses/`) in both online and offline setups.
- All tools remain SHA-256-pinned; `--require-pinned` release gate enforced.
  CI pins Playwright and globs JS suites so none can be silently skipped.
- The installer is **not code-signed** (unchanged); verify SHA-256 via
  `SHA256SUMS.txt`, then SmartScreen "More info → Run anyway".

## Compatibility & upgrade

Windows 10/11 64-bit, Brave with the extension loaded unpacked (Developer mode).
Upgrading from 2.7.0 reuses unchanged tools and preserves music, settings and
history. Extension/native-host version checks accept the 2.7.1 pair; a 2.7.0
helper is reported out of date by the manager rather than silently mismatched.

## Known limitations

- BPM/key not human-validated; key refuses ambiguous/modal harmony rather than
  guessing; confidence values are scores, not probabilities.
- Browser preview: Chromium evidence only (Firefox full-pipeline key parity and
  Safari unmeasured); experimental and off by default.
- Clean-VM install/upgrade validated via automated temp-root suites, not a
  disposable VM. Power-loss mid-install, no-Brave PCs, Windows 7/32-bit refused.
