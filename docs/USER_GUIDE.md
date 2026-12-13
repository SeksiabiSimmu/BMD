# User guide

Brave Music Downloader (BMD) saves audio you own or have permission to save
from YouTube as WAV, FLAC or MP3 with embedded tags, BPM, musical key and
artwork. The Brave extension is the whole application; a small helper on your
own PC does downloading and conversion. There is no account and no server.

For installation, upgrades and uninstall, follow
[`app/README.md`](../app/README.md) (it ships with the app). This guide covers
day-to-day use of the 3.0 surfaces. Download only content you own or have
permission to save.

## Getting a track

- **Page button:** on a YouTube watch page, click *Download this track* under
  the player. The right-click menu (*Queue current track* / *Queue linked
  YouTube track*) and `Alt+Shift+M` do the same.
- **Popup:** queue the current track, preview a playlist and select tracks,
  pick the output format (WAV/FLAC/MP3).
- **Dashboard:** queue single tracks or whole playlists, watch the queue,
  filter and page through history, cancel/retry jobs, boost a queued job to
  high priority, and change audio settings (format, metadata embedding,
  loudness normalization, artwork, MusicBrainz matching, notifications,
  bandwidth preset).

The chosen format applies everywhere. Metadata and artwork are embedded in
the file: WAV carries an ID3v2.3 `id3 ` chunk, FLAC Vorbis comments, MP3 ID3v2.
Filenames are clean (no source-id suffix); a different video that cleans to
the same title lands as `Name (2).wav`, `(3)`, … — existing files are never
overwritten.

## Library and player

Every completed download is indexed in the library: tags, BPM/key, loudness,
artwork source, file presence. Search is full-text plus filters
(artist/album/format/key/BPM range) with facets and storage statistics.
Duplicate candidates are shown, never auto-merged: exact-file-hash matches
are proof; same-recording candidates from the acoustic fingerprint are
heuristics to review yourself. Playlists and smart collections organise
tracks without moving files.

The integrated player (dashboard bar + popup mini-player) plays your library:
play/pause/next/prev/seek/volume, repeat/shuffle, queue contexts from the
library and playlists, cached waveform and artwork, Media Session controls
and position resume. Audio streams from a token-gated loopback service in
the helper — never over Native Messaging. Playback needs an open dashboard
tab to persist (there is no Side Panel in 3.0.x); the popup mini-player
mirrors and controls the same playback.

## Audio intelligence

Per-track deep analysis (Library → track → Run deep analysis) measures
BS.1770 loudness (LUFS) and true peak, clipping + dynamic range, silence
intervals, spectral band features, and an acoustic fingerprint. Quality
indicators are factual measurements, not a composite score. Production
BPM/key detection is unchanged: BPM/key are measurements that can be wrong
or refused, confidence is a score (not a probability), and accuracy is not
human-validated — see
[`evaluations/BPM_KEY_AUDIT.md`](../evaluations/BPM_KEY_AUDIT.md).

## Metadata Studio and Audio Studio

- **Metadata Studio:** edit tags in place (WAV ID3 re-injection, FLAC/MP3
  stream-copy), replace/remove artwork (URL or MusicBrainz), batch editing,
  filename→metadata parsing, template renaming, validation issues, and undo
  (single + batch) from recorded history. Originals are backed up
  (`.bmd-backup` hardlink) until you replace them.
- **Audio Studio:** normalize, explicit true-peak limiting, silence trim,
  conversion (WAV/FLAC/MP3, incl. MP3 bitrate choice) to new files, and
  backup restore — always temp-validated, atomic, with before/after loudness
  comparison.

## AI assistant and DJ recommendations (optional)

The AI assistant is off by default and needs your own OpenAI-compatible
endpoint or a local Ollama. It answers questions about your library;
suggestions arrive as action cards showing their parameters and nothing runs
without your click. Keys are write-only, stored only on this machine, and
never shown back. DJ recommendations are deterministic Camelot/tempo
compatibility suggestions with the reasoning shown — heuristics, not
assistant output.

## Analytics

Local-only dashboard: library/storage/format distribution, BPM and key
histograms, top artists, download history and success rate, analysis
completion and metadata completeness. Nothing leaves this machine: the only
network destinations BMD ever uses are the pinned tool downloads during
setup, YouTube via yt-dlp, MusicBrainz matching when you enable it, and your
own AI provider when you configure one.

## When something's wrong

Start with [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) (Diagnostics deep
check, logs, Repair) and the *Troubleshooting* section of
[`app/README.md`](../app/README.md).
