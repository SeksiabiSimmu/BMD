# Brave Music Downloader 3.0.0 — release notes

BMD 3.0 is the complete browser extension: the Brave extension is now the whole
application — download manager, music library, player, audio intelligence,
metadata/audio studios, optional AI assistant and local analytics — with the
Python helper remaining an internal local engine. Protocol v2 and database
schema v5 are additive and backward-compatible for data; detectors, the
download pipeline and installer behaviour are preserved from 2.7.2.

## New

- **Music library.** Every download is indexed (tags, BPM/key, loudness,
  artwork source) and searchable (full-text + filters for artist/album/format/
  key/BPM range), with facets, storage statistics, duplicate candidates
  (exact-file hash proof vs heuristic same-recording candidates, never
  auto-merged), playlists and smart collections.
- **Player.** Persistent playback bar in the dashboard (+ popup mini-player):
  play/pause/next/prev/seek/volume, repeat/shuffle, queue contexts from the
  library and playlists, cached waveform and embedded artwork, Media Session
  controls, position resume. Audio streams from a token-gated loopback
  service in the helper — never over Native Messaging.
- **Audio intelligence.** Versioned deep analysis per track: BS.1770 loudness
  and true peak, clipping + dynamic range, silence intervals, spectral band
  features, and a chroma fingerprint for acoustic near-duplicate detection —
  objective measurements with factual indicators, no composite quality score.
  Production BPM/key detection is unchanged.
- **Metadata Studio.** Edit tags in place (WAV ID3 re-injection, FLAC/MP3
  stream-copy), replace/remove artwork (URL or MusicBrainz), batch editing,
  filename→metadata parsing, template renaming, validation issues, and
  undo (single + batch) from recorded history. Originals are backed up
  (`.bmd-backup` hardlink) until you replace them.
- **Audio Studio.** Normalize, explicit true-peak limiting, silence trim,
  conversion (WAV/FLAC/MP3 incl. MP3 bitrate choice) to new files, and
  backup restore — always temp-validated, atomic, with before/after
  loudness comparison.
- **AI assistant (optional, off by default).** Ask about your library in
  natural language via your own OpenAI-compatible endpoint or a local Ollama;
  suggestions arrive as confirmable action cards and nothing runs without
  your click. Keys are write-only and stored only on this machine.
- **DJ intelligence.** Deterministic compatibility recommendations and
  playlist chaining from Camelot key, tempo ratio, an energy estimate and
  your tags — with the reasoning shown, labelled as heuristics.
- **Analytics.** Local-only dashboard: library/storage/format distribution,
  BPM and key histograms, top artists, download history and success rate,
  analysis completion and metadata completeness.
- **Queue priority & bandwidth.** Boost queued jobs to high priority;
  optional yt-dlp rate limit preset in settings.

## Changed / hardened

- **Protocol v2:** handshake negotiation with capability discovery, structured
  error codes, per-operation `request_id` idempotency (replays execute at
  most once per host boot), and a threaded lane so `cancel` is answered
  immediately even during a long preview/analysis.
- **Version gate:** the 3.0 extension requires a protocol-2 helper; a 2.7.x
  helper now reports as incompatible with a repair hint instead of failing
  per-request. (Run setup to upgrade the helper, then reload the extension.)
- Database schema v5 (additive; your history, settings and music are kept).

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
- No Side Panel in 3.0.0: playback persistence lives in an open dashboard tab
  (the popup mini-player mirrors state and controls it).
- AI features require your own provider endpoint/key and are never required
  for core functionality.
