# BMD 3.0 — Prompt 8 Implementation Report: Metadata Studio & Audio Studio

Specification/licensing: `BMD_3_STUDIO_SPECIFICATION.md`.

## Delivered

- **Job-kind architecture:** `retag` / `process` / `rename` side jobs on the existing single worker (no second engine), created via `store.enqueue_side_job`, completed atomically via `complete_side_job`; kind-aware retry.
- **Metadata Studio:** validated tag editing (all formats, WAV via ID3 re-injection, FLAC/MP3 via stream-copy — untouched fields preserved), artwork keep/remove/URL/MusicBrainz, batch editing with shared `batch_id`, single + batch undo from `metadata_history`, filename→metadata parsing, template renaming with sanitisation, consistency validation surface.
- **Audio Studio:** normalize (existing two-pass loudnorm), explicit true-peak limiting, leading/trailing trim, experimental cleanup chain, format/bitrate conversion to new files, backup restore; before/after comparison from job results; all FFmpeg built-ins (licensing reviewed — no new dependencies).
- **Original protection everywhere:** temp-in-folder → ffprobe validation → `bmdfs.replace_with_backup` (hardlink backup + atomic replace) or `commit_new_file` for conversions; failures leave originals byte-identical (hash-asserted in tests).
- **UI:** full studio sections in track detail (metadata form with changed-only saves, artwork actions, filename tools, audio ops with TP/trim controls, convert controls, compare panel), batch selection bar in the library, validation/issues line.

## Evidence

- `tests/test_studio_v2.py` (14 tests, CI standard tier): field validation, filename parse/template sanitisation, dispatch rejection matrix, batch atomicity (unknown track ⇒ zero jobs) — plus real-ffmpeg file tests: FLAC/WAV retag round-trips with independent ffprobe read-back (incl. Unicode title), backup existence, tag undo, batch + undo_batch, convert-to-MP3-192 (bitrate via new track, original hash unchanged), normalize raises quiet audio (loudness delta measured), trim shrinks edge silence, rename moves + reindexes, corrupt source → job error with original hash intact.
- Regressions: Python combined suites **234 OK**; JS **199/199** (incl. 3 new studio UI tests); Ruff/checkers/doc-links clean. Three pre-existing schema-version assertions updated 3→4; one genuine robustness bug found & fixed en route (corrupt-DB `UnicodeDecodeError` bypassing quarantine — now classified as corruption, bitrot test green).
- `audio_core.py` encode/decode behaviour reused unchanged except additive imports (`_metadata_args`, `camelot_key`); download pipeline untouched.

## Residuals

Artwork *file-upload* from the user's disk is not offered (URL/MusicBrainz/remove only — NM's 1 MiB cap makes byte upload the wrong channel; selecting a local file would need a different, separately-reviewed path). Tag undo restores fields, not prior artwork bytes (backup-file swap covers audio+art together). Cleanup/restoration is a heuristic filter chain labelled experimental — no ML restoration was adopted. Full CI standard/full tiers not run locally (ffmpeg present here via the installed tools).
