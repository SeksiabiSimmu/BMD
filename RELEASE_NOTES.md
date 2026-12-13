# Brave Music Downloader 3.0.1 — release notes

BMD 3.0.1 is a patch release on top of 3.0.0: the same complete browser
extension (download manager, music library, player, audio intelligence,
metadata/audio studios, optional AI assistant and local analytics over
protocol v2), with post-release hardening fixes and a reorganised
documentation tree. Protocol and database schema are unchanged (v2 / v5);
detectors, the download pipeline and installer behaviour are unchanged.

## Fixed

- **Helper compatibility check:** a matching 3.0.0 helper could be reported as
  "incompatible: 3.0.0" when it negotiated protocol 1 for a caller that offered
  no protocol range (e.g. a service worker left over from the 2.7.x → 3.0.0
  upgrade before the browser reloads the extension). The extension now judges
  the helper by the protocol-2 *capability* it advertises, and genuinely old
  helpers are rejected with an actionable "run setup" message.
- **Library paging:** tracks with no BPM/duration/title value could become
  unreachable when paging through the library sorted by that field; all rows
  are now reachable in every sort order (including non-ASCII titles).
- **Audio analysis stalls:** a stalled decoder can no longer wedge an analysis
  or waveform job forever — both streaming decode paths enforce their time
  budget, terminate the decoder process on expiry, and surface an honest error.
- **Player media token:** a malformed (non-ASCII) media token now gets the
  designed 404 instead of a dropped connection.
- **Native Messaging errors:** well-framed but non-object requests now answer
  `malformed_request` instead of an internal error.
- **Release gate:** `release_gate.py --run-tests` again covers the full CI
  standard tier (it had drifted behind), and malformed trees report NOT READY
  instead of a traceback.

## Documentation

- Repository documentation is consolidated: `docs/USER_GUIDE.md`,
  `docs/TROUBLESHOOTING.md`, `docs/ARCHITECTURE.md` and `docs/DEVELOPMENT.md`
  are the live guides (map in `docs/README.md`); development reports and the
  3.0 specification trail are archived under `docs/history/`. The README's
  status section now records exactly what was verified for each release.
- Upgrade path for 2.7.x users is documented in the shipped `app/README.md`
  (settings/history carry over; reload the extension after setup).

## Known limitations

- BPM/key accuracy remains **not human-validated** (0 human labels); treat
  tags and confidence scores as measurements, not probabilities.
- The installer remains **unsigned** (owner decision RC-06); verify downloads
  against `SHA256SUMS.txt` and use `/SELFTEST` before installing. If SmartScreen
  warns, choose "More info → Run anyway" only when the checksum matches.
- Source-quality analysis is a per-track, on-demand report in the library
  (codec/bitrate of the analysed file, LUFS/true-peak, clipping, quality
  indicators). It is not a per-download job report: the true source
  codec/bitrate at download time is not persisted, and there is no
  decode-coverage percentage.
- No Side Panel in 3.0.x: playback persistence lives in an open dashboard tab
  (the popup mini-player mirrors state and controls it).
- AI features require your own provider endpoint/key and are never required
  for core functionality.
