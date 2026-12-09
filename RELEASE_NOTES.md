# Brave Music Downloader 2.7.0 — release notes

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
- Mutating requests whose connection died before the helper ever answered are
  replayed (bounded: 5 tries / 45 s) instead of being reported lost; a
  connection that answered keeps the single-replay behaviour. A request no
  helper ever answered is reported as not sent, not as an unknown outcome.
- The YouTube page button shows a short error reason on its face (helper
  unavailable, run setup repair, reload tab) with the full detail in its
  tooltip/accessible name, and detects an orphaned content copy after an
  extension reload.
- The installer payload no longer ships the Stage 5/6 research modules
  (`beat_tracker.py`, `timbre.py`); they remain in the source tree with their
  experiments as evidence.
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

None to the flow: per-user install, transactional setup, repair and upgrade
behaviour are unchanged. This release is published under the MIT License
(see `LICENSE`).

## Dependencies

Unchanged and still pinned in `tools.lock.json` (Python 3.12.10, yt-dlp,
Deno, FFmpeg — verified by SHA-256 at install time). No new runtime
dependencies; the helper remains standard-library Python.

## Compatibility

- TBPM/TKEY tag formats unchanged; files written by older versions remain valid.
- Detection range 50–300 BPM (previously 60–200).
- Windows 10/11 64-bit; Brave is the tested browser (other Chromium-based
  browsers use the same unpacked-extension flow).

## Validation for this release

- Python, JavaScript, browser (real Chromium and Brave builds with the
  unpacked extension, isolated profiles) and production-build suites pass;
  the build is reproducible (two clean builds, identical SHA-256 sums).
- One live end-to-end download was run against an isolated temporary install
  (browser protocol framing through the native bridge to a real WAV encoding).
- Clean-VM install/upgrade was validated through the automated installer
  suites, not a disposable VM.

## Known limitations

- Installers are unsigned; SmartScreen behaviour on first run is unverified
  on other machines. Verify downloads against `SHA256SUMS.txt`.
- The extension is loaded unpacked (Developer mode); there is no store listing.
