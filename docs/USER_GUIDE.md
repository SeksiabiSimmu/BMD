# User guide

Brave Music Downloader (BMD) saves audio you own or have permission to save
from YouTube as WAV, FLAC or MP3 with embedded tags, BPM, musical key and
artwork. The Brave extension is the whole application; a small helper on your
own PC does downloading and conversion. There is no account and no server.

For installation, upgrades and uninstall, follow
[`app/README.md`](../app/README.md) (it ships with the app). This guide covers
day-to-day use of the redesigned dashboard. Download only content you own or
have permission to save.

## Getting started

- **Prerequisites:** Windows 10/11 64-bit and Brave (other Chromium browsers
  work the same way, but Brave is the tested target). Follow the install
  steps in [`app/README.md`](../app/README.md); setup needs internet access
  to fetch its pinned tools.
- **First launch:** after setup, load the extension folder it opens in
  `brave://extensions` (Developer mode → *Load unpacked*), then open the
  **Full dashboard → Diagnostics → Run checks**. A healthy setup shows
  **Healthy** with a green connection line.
- **Understanding the dashboard:** the left sidebar is the whole application:
  Overview, Downloads, Music Library, Analytics, AI Assistant, Settings and
  Diagnostics. The connection dot at the bottom of the sidebar (or the
  Overview health strip) always shows whether the local helper is answering.
  The playback bar appears at the bottom whenever playback is active and
  stays available on every page.

## Dashboard navigation

![Dashboard Overview: health strip with connection state and job counts, quick download, recent activity and audio profile](assets/screenshots/overview.png)

- **Overview** — connection state, active/completed/error counts, quick
  download, recent activity, current audio profile, and shortcuts onward.
- **Downloads** — the queue, history filters, bulk actions, and the
  playlist importer (its own tab at the top of the page).
- **Music Library** — search, filters, playlists, health checks, and the
  track detail drawer (intelligence, metadata, audio and DJ tools).
- **Analytics** — local library and download statistics for a chosen date
  range.
- **AI Assistant** — optional chat over your library (off by default).
- **Settings** — output format and download preferences, shared with the
  popup.
- **Diagnostics** — connection, helper/protocol versions, tool integrity,
  and the next step to take when something is wrong.

Keyboard: Tab moves through controls with a visible focus outline; sidebar
buttons are ordinary buttons, and page changes move focus to the page
heading.

## Download management

### Downloading individual tracks

- **Page button:** on a YouTube watch page, click *Download this track* under
  the player. The right-click menu (*Queue current track* / *Queue linked
  YouTube track*) and `Alt+Shift+M` do the same.
- **Popup:** queue the current track, preview a playlist and select tracks,
  pick the output format (WAV/FLAC/MP3).
- **Overview quick download:** paste a video URL and choose *Add to queue*.
  Invalid links are refused in the page with an explanation, before anything
  is sent. The result line reports queued / already-queued /
  already-downloaded counts from the helper's answer — success is only shown
  after the helper confirms.

The chosen format applies everywhere. Metadata and artwork are embedded in
the file: WAV carries an ID3v2.3 `id3 ` chunk, FLAC Vorbis comments, MP3 ID3v2.
Filenames are clean (no source-id suffix); a different video that cleans to
the same title lands as `Name (2).wav`, `(3)`, … — existing files are never
overwritten.

### Queue management

The Downloads **Queue** tab lists jobs with a status chip, progress bar and
percentage, any error message, and the actions that apply to that state:

- *↑ Boost* (queued jobs) raises priority; *Cancel* stops queued/running
  jobs; *↻ Retry* re-queues failed or canceled jobs.
- **Filters** (All / Active / Done / Errors / Canceled) re-query the helper;
  **Load more** pages through history without duplicating rows.
- **Bulk actions** act on the loaded rows and say so ("Cancel loaded
  queued" asks for a second confirming click first). Buttons lock while an
  operation is pending, so double-clicks cannot double-fire.
- **Clear finished** (two-step confirm) removes finished/failed/canceled
  rows from history only — downloaded music files are never deleted.
- If the helper disconnects mid-action, the message says the outcome may be
  unknown and the queue is refreshed so you can see what actually happened.

### Playlist import

On the Downloads page, open the **Import playlist** tab:

1. Paste a playlist URL and choose *Preview*. Only YouTube playlist URLs are
   accepted; anything else is refused in the page.
2. Review up to 200 tracks with durations. Rows already in the queue are
   badged *In queue*.
3. Select all (the checkbox shows a partial state), or untick individual
   tracks. The counter always states "N of M selected".
4. *Add selected tracks* queues them and reports the helper's partition:
   newly queued, already queued, already downloaded — each preview row is
   then badged with its actual outcome.

## Music Library

Every completed download is indexed in the library. The list shows artwork
(or a fallback tile), title, artist, album, format, duration, and BPM/key
when they were detected.

- **Search** is debounced as you type (or press *Search*/Enter); **Format**
  and **Artist** filters and **Sorting** (recently added, title, tempo,
  duration) re-query the helper. **Load more** pages without duplicates.
- **Selecting tracks:** ticking row checkboxes enables batch metadata edits
  ("N selected" bar under the list). Clicking a row opens its detail drawer
  and marks the row current.
- **Playlists & collections:** create a playlist by name, open it to see its
  tracks (manual playlists also offer per-track *Remove*), add the selected
  track from its drawer, and delete a playlist only after the two-step
  confirm. Smart collections are computed from saved searches.
- **Duplicates:** candidates are shown for your review, never auto-merged.
  Exact-file-hash groups are proof; acoustic/title matches are heuristics.
- **Library health:** *Run checks* reports missing files, size drift,
  untagged tracks and duplicate groups. It is reporting only — nothing is
  deleted or changed.

### Track detail drawer

Selecting a track opens a drawer that stays anchored to that track while you
move between its tabs:

- **Overview** — all stored fields (including tempo alternatives, loudness
  and file presence), *Play*, add-to-playlist, and *Remove from library*
  (removes the library entry only; the audio file stays on disk).
- **Audio intelligence**, **Metadata**, **Audio Studio** and **DJ tools** —
  described in their own sections below.

Switching to another track with unsaved metadata edits asks you to discard
or keep editing first; nothing is silently overwritten.

## Music player

![Music Library with the playback bar showing the current track, transport controls, seek, volume and waveform](assets/screenshots/player.png)

The persistent playback bar (dashboard) and mini-player (popup) mirror one
shared playback state; exactly one surface owns the audio at a time.

- **Transport:** play/pause, previous/next (restart-to-zero behavior at the
  track start follows the previous-track convention), shuffle, and repeat
  (off → all → one). Media Session keys work when the browser exposes them.
- **Seek & volume:** the seek slider commits as you drag and announces
  position/duration; volume persists with the rest of the state.
- **Waveform:** peaks are fetched per track and drawn under the controls;
  the bar shows a loading spinner while streaming buffers and an **error
  line inside the bar** (e.g. missing file) rather than failing silently.
- **Persistence:** queue, position, volume, repeat and shuffle survive
  navigation and popup/dashboard switches (stored locally). Playback needs
  an open dashboard tab to persist (there is no Side Panel in 3.0.x); the
  popup mini-player mirrors and controls the same playback. Audio streams
  from a token-gated loopback service in the helper — never over Native
  Messaging.

## Audio intelligence

The **Audio intelligence** tab of the track drawer shows the latest deep
analysis, grouped as Loudness (BS.1770 LUFS, true peak, dynamic range),
Clipping & silence, Spectrum (centroid, rolloff, HF energy, band energies,
measured source codec/bitrate), and Acoustic fingerprint. *Run deep
analysis* measures a track on demand; per-section errors are shown as
themselves, never hidden or averaged away.

BPM and musical key are also shown there, in a *Detection* group, with this
caveat printed on the page: **BPM and key are measured estimates, not
guaranteed facts. Confidence is a score, not a probability.** Tempo has
competing metrical interpretations (87 vs 174 BPM), and key detection
refuses to guess when harmony is ambiguous. Accuracy is not human-validated
(0 human labels) — the evidence base and its limits are in
[`evaluations/BPM_KEY_AUDIT.md`](../evaluations/BPM_KEY_AUDIT.md). Quality
indicators are factual measurements, not a composite score.

## Metadata Studio

![Metadata Studio grouped form: Basic metadata, Artist and album, Track information, BPM and key, Publisher and identifiers, and user tags](assets/screenshots/library-metadata.png)

The **Metadata** tab is a grouped form — Basic metadata; Artist and album;
Track information; BPM and key; Publisher and identifiers; User-defined
tags — and only fields you changed are sent on *Save tags* (library-only
changes, such as your tags, save without touching the file). Issues found by
validation are listed above the form; saving is refused in the page for
out-of-range BPM/year or a malformed key. The status line distinguishes
*Unsaved changes*, saving, saved, and failed (with the helper's message).
*Undo last change* reverses the last edit from recorded history; batch edits
from the list have their own undo for the session.

### Artwork

Existing artwork is shown in the drawer header. To change it: paste an
HTTPS image URL (it previews beside the field before you apply), fetch from
MusicBrainz, or *Remove artwork* (two-step confirm). The helper validates
the image before writing; failures are reported, never applied silently.

### Filename tools

*Parse into fields* reads `Artist - Title`-style filenames into the form —
it asks before replacing unsaved edits. Renaming takes a template; the
resulting filename is previewed live under the field, with unknown
`{variables}` called out (the helper rejects them). Valid variables:
`{artist} {album} {album_artist} {title} {genre} {year} {track} {track_no}
{disc_no} {bpm} {key} {camelot} {format}`. Renaming is two-step confirmed
and moves the file inside your music folder.

## Audio Studio

The **Audio Studio** tab names the input file and says up front how each
operation treats it: processing ops write a validated temp file, back up the
original as `<name>.bmd-backup`, then swap it in — *Restore backup* swaps
back. Conversion instead creates a new file and keeps the original.

- **Normalize** to −16 LUFS (EBU R128), **true-peak limiting** to the stated
  ceiling, **silence trim** (leading/trailing), and experimental **cleanup**
  each explain themselves next to the controls; parameters enable only for
  the operation that uses them.
- **Convert** writes WAV/FLAC/MP3 copies (MP3 bitrate selectable).
- Progress is reported from the job itself, and completion shows a
  before/after comparison (format, size, loudness, true peak, output file).
  There is no A/B playback of backup vs processed audio in 3.0.x — compare
  by the printed measurements and your own listening after Restore/Play.

## DJ intelligence

In the track drawer's **DJ tools** tab:

- *Suggest actions* lists local, rule-based suggestions as cards; each
  *Apply (confirm)* is yours to press, and *Dismiss* discards a card without
  applying anything.
- *Recommend compatible tracks* shows scored cards (score chip plus the
  reasons — Camelot key, tempo distance) with per-track play.
- *Build DJ playlist* sequences a compatible order with transition scores;
  every row can be played before you keep the sequence.

All of these are heuristics over your library's measured BPM/key — review
by ear; nothing changes playlists or files without your explicit action.

## Analytics

Analytics are computed locally from your library and download history — for
the last 30 days, last 90 days, or all time (the downloads chart aggregates
long ranges weekly and says so). You get storage by format, tempo and
Camelot-key distributions, top artists (long names truncate in the row but
show in full on hover), download success, analysis/metadata completeness,
and duplicate-candidate counts. Empty states say what is missing (no tracks
yet, nothing analysed yet) instead of showing zeros as facts. Disconnected
analytics settle to an unavailable message, never a blank page.

Nothing leaves this machine: the only network destinations BMD ever uses are
the pinned tool downloads during setup, YouTube via yt-dlp, MusicBrainz
matching when you enable it, and your own AI provider when you configure one.

## AI assistant

Optional and **off by default**; core BMD features work without it.

- **Configuration** (collapsed above the chat): Enable, Provider
  (OpenAI-compatible endpoint or local Ollama), Endpoint URL, Model, and a
  **write-only API key** — stored only on this computer, cleared from the
  field after saving, and never shown back. Choosing *None* disables the
  fields; Ollama needs no key. Endpoints must be HTTPS (HTTP is loopback
  only); an enabled cloud provider without a key warns instead of failing
  later at chat time.
- **Chat:** attach the selected track and/or current library search only by
  ticking the explicit attach checkboxes — that context, and only that
  context, is sent with your message, and only when you press Send.
- **Suggested actions** arrive as cards with a plain-language explanation of
  what they would do. Nothing runs automatically: *Apply (confirm)*
  executes, *Dismiss* discards. Invalid suggestions are dropped by the
  helper and counted in the status line.
- Conversations can be switched, created (*New chat*) and deleted
  (two-step confirm). The thread auto-scrolls and trims very old rendered
  messages; sending is locked while a reply is in flight.

## Settings

Settings are shared with the Brave popup, page button and keyboard shortcut
and save automatically when changed (the status line confirms each save, or
says plainly when a save failed and the previous value was restored):

- **Audio output:** format (WAV/FLAC/MP3), embed metadata, save artwork,
  normalize loudness.
- **Download behavior:** organize into Artist/Album folders, desktop
  notifications, MusicBrainz matching (opt-in, off by default — titles and
  artists are sent to MusicBrainz when enabled).
- **Advanced options** (disclosure): trim leading silence (off by default),
  and the download bandwidth limit.

If saved settings cannot be loaded, the page warns that defaults are shown
instead of pretending they are your saved values.

## Diagnostics and recovery

Diagnostics opens with a summary verdict — **Healthy**, **Attention
required**, **Missing**, **Incompatible**, **Running check…** or **Unknown** —
plus connection, helper version, protocol, extension ID and save folder,
per-tool integrity cards, library/cache figures, and an optional notify-only
update check. Each state comes with its next step (reload extension, run
checks again, or run setup Repair — which fixes only marked components and
keeps your music, settings and history). See
[`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) for symptom-by-symptom recovery,
and the *Troubleshooting* section of [`app/README.md`](../app/README.md) for
installed-file locations and command-line recovery tools.

## When something's wrong

Start with [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md), organized by symptom
with the least destructive fix first, and the Diagnostics page itself —
its summary line is written to be the first thing you read.
