# Brave Music Downloader — release notes (draft for maintainer review, not published)

## What's new

- **Structured tempo result.** BPM detection now reports competing metrical
  interpretations explicitly: when a track is read at contention between e.g.
  87 and 174 BPM, the completion notice says so (`BPM: 87 (alternative 174,
  contested)`) instead of presenting one number as certain. The embedded TBPM
  tag still carries the dominant reading.
- **Wider tempo range (50–300 BPM).** Fast material above 200 BPM (hardcore,
  uptempo DnB) is no longer folded to half tempo; slow material below 50 BPM
  folds upward and is documented as out of range.
- **Full-track analysis.** Tracks longer than ~2.5 minutes are now sampled with
  windows spread across the whole recording (ffprobe-guided), so long
  intros/breakdowns no longer decide the tempo or key alone.
- **Swing-aware detection.** Swung subdivisions are recognized as subdivisions
  of the beat rather than doubles of the tempo.
- **Honest key refusal.** Key detection declines to name a key when the harmony
  is ambiguous or modal (no key tag is written) rather than guessing.

## Reliability improvements

- Missing/broken FFmpeg or FFprobe, corrupt or empty audio, and analysis
  failures degrade to "no BPM/key tag" — downloads themselves never fail
  because optional analysis could not run.
- Rescued low-confidence tempo readings (very soft tracks) are reported
  internally with low confidence and are **never** written to TBPM.
- Release gates now also cover the root README version statement; a Windows
  CRLF false-alarm in that gate was fixed in the test harness.

## Detection behaviour to know about

- Real-world accuracy is substantially lower than synthetic test tones:
  on a 600-track EDM benchmark (GiantSteps+), key detection was exact on
  ~25% of tracks and refused ~54% (about half of answered tracks exact).
  On a 100-track library-music set, BPM was exact on 34% and the published
  tempo was the reading or the named alternative on 57%.
- Confidence values are scores, not calibrated probabilities. A strong
  periodic signal with a near-tied octave rival is labelled low confidence
  even when the periodicity itself is crystal clear.

## Installation changes

None. Native messaging, permissions and the download workflow are unchanged.

## Dependencies

Unchanged and still pinned in `tools.lock.json` (Python 3.12.10, yt-dlp,
Deno, FFmpeg — verified by SHA-256 at install time). No new runtime
dependencies; the helper remains standard-library Python.

## Compatibility

- TBPM/TKEY tag formats unchanged; files written by older versions remain valid.
- Detection range 50–300 BPM (previously 60–200).
- Windows 10/11 64-bit; Brave is the tested browser (other Chromium-based
  browsers use the same unpacked-extension flow).

## Known limitations

- Live in-browser verification of this exact build is still outstanding
  (headless Chromium could not be run in the validation environment);
  unit/integration suites and real helper-path runs pass (85 app tests,
  48/52 synthetic BPM audit, 36/36 synthetic key audit).
- Installers are unsigned; SmartScreen behaviour on first run is unverified.
- No LICENSE file is included yet — default copyright applies until the
  maintainer adds one (see README).
