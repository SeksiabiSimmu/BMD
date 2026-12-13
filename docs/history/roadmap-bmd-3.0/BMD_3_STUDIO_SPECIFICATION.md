# BMD 3.0 — Metadata Studio & Audio Studio Specification (Prompt 8, as implemented)

## 1. Shared job model

One worker, four job kinds dispatched by `helper._run_job`: `download` (existing pipeline, untouched), `retag`, `process`, `rename`. All share queue/priority/cancel (three-layer)/watchdog/retry machinery. `store.enqueue_side_job` creates side jobs; `store.complete_side_job` finishes them atomically (job state + tracks upsert + history row, one transaction). Retry of side jobs skips the download-only duplicate-output guard. Processing history = the jobs table itself (kind/op/params/result in payload) plus `metadata_history` for tag undo.

## 2. Original-file protection (normative, implemented)

- Work always happens on a `.processing-<job>.<ext>` temp **in the destination folder**, claimed `O_EXCL` (pre-planted links refused, existing pattern).
- Output is validated before commit (`ffprobe` codec/duration via `validate_wav` for encodes, same-codec equality for stream-copy retags).
- Commit is `bmdfs.replace_with_backup`: hardlink backup `<name>.bmd-backup` (same folder, zero extra disk on NTFS) → atomic `os.replace` → fsync. Failure before replace leaves the original byte-identical and removes the just-made backup; failure after leaves a restorable backup.
- Conversions never replace: `commit_new_file` into a unique destination; the original and its track row are untouched.
- Rename moves only within OUTPUT (all segments sanitised, depth ≤3, collision → `(2)`), never overwrites.
- `audio.restore_backup` swaps current↔backup via the same replace path (repeatable toggle).

## 3. Metadata Studio

- **Edit surface:** title/artist/album/album_artist/genre/year/track_no/composer/isrc/bpm/key (validated host-side in `helper.validate_metadata_fields`: lengths, year 1000–2999, track 0–999, bpm 30–300, key regex; `year` accepted as alias for the internal `date`; empty clears). Only *changed* fields are sent (UI diffs against the loaded track).
- **Writers:** WAV → copy + ID3-chunk re-injection (`embed_wav_metadata`, existing); FLAC/MP3 → stream-copy with `_metadata_args` (existing field mapping, cover as attached pic). Untouched fields are preserved because tags are seeded from the tracks row, never blanked.
- **Artwork:** keep (extract embedded), remove, URL (https-only, JPEG magic + ≤6 MB via the existing HTTPS-only opener), MusicBrainz (existing conservative match + CAA fetch; falls back to existing art when no usable cover).
- **Batch:** `metadata.batch` validates *all* tracks before creating any job; one `batch_id` stamps every history row. Row checkboxes in the library list drive selection.
- **Undo:** `metadata_history` stores before/after tag sets per retag; `metadata.undo` (single, latest) and `metadata.undo_batch` create inverse retag jobs (tag fields; artwork bytes are not restorable from history — documented limit, the `.bmd-backup` file swap covers it).
- **Filename tools:** `metadata.parse_filename` (pattern `{tokens}` → fields, pure) fills the edit form for review; `tracks.rename` renders `{artist}/{album}/{album_artist}/{title}/{genre}/{year}/{track}/{track_no}/{disc_no}/{bpm}/{key}/{camelot}/{format}` templates with per-segment sanitisation.
- **Validation:** `metadata.validate` reports missing title/artist/album, out-of-range year/BPM, malformed key, camelot≠key mismatch, malformed ISRC — shown in the detail panel before editing.

## 4. Audio Studio

Ops are `process` jobs (or `convert`): **normalize** (existing measured two-pass loudnorm, −16 LUFS), **limit** (single-pass loudnorm with explicit user true-peak ceiling −6…0 dBTP — labelled dynamic, not linear), **trim** (leading and/or trailing silenceremove; trailing via reverse trick), **cleanup** (experimental: highpass 80 Hz + dynaudnorm + leading trim — heuristics, labelled as such), **convert** (wav/flac/mp3, mp3 bitrate 128/192/256/320; new file + new track row). **Restore backup** swaps the `.bmd-backup`. Before/after comparison shows format/size and (for loudness ops) measured LUFS/true-peak before vs after, captured on the job payload. Presets are UI-level op+params bundles (normalize/limit/trim/cleanup with the shown defaults) — no new processing code paths.

## 5. Licensing & dependency review

No new shipped dependencies. Filters used are FFmpeg built-ins (`loudnorm`, `silenceremove`, `areverse`, `highpass`, `dynaudnorm`) from the already-pinned Gyan essentials build (GPLv3 — see `FFmpeg-SOURCE-OFFER.txt`, `THIRD-PARTY-NOTICES.txt`, and outstanding RC-05 from Prompt 1; this prompt changes nothing about that posture). `mutagen` remains dev/test-only (read-back verification). Python stays stdlib + pinned NumPy (unchanged). No restoration-specific black-box binaries were adopted (declipping/auto-restoration ML tools were considered and rejected: opaque licensing/quality claims, unneeded for the supported ops).

## 6. Failure behaviour (tested)

Corrupt/unreadable source → job `error`, original byte-identical (hash-asserted). Cancel mid-process → existing three-layer cancel via `command()` job ids (side jobs are real jobs rows, so the seam Prompt 7 lacked is sound here). Validation failures never create jobs. Estimated output is shown pre-commit in the UI (op/format/bitrate/TP ceiling summary line via the status text + compare panel after completion).

## 7. Schema

v4 adds only `metadata_history(id, track_id, job_id, batch_id, created, before_json, after_json)` (+ indexes), additive migration with verified backup (`.pre-3.0-v3.bak`); incompatible pre-existing shapes are dropped-and-recreated (history is disposable; current tags live on `tracks`/in files). Also fixed en route: corrupt-page `UnicodeDecodeError` during store open now classifies as corruption → quarantine (found by the existing bitrot test against the grown schema).
