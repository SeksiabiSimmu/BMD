# BMD 3.0 — Acceptance Criteria

Normative pass/fail criteria per module (MASTER §8) + cross-cutting gates. Format: **Given/When/Then** condensed; each criterion maps to tests in IMPLEMENTATION_PLAN §5. "Existing" criteria must not regress from 2.7.2.

## MOD-01 Overview dashboard
- AC-01.1 Given a connected host with jobs+library, When dashboard opens, Then stat cards show track count, active/done/error counts and free disk from live data.
- AC-01.2 Given no successful `jobs` read yet, When overview renders, Then skeleton shows (never "0 jobs" or error).
- AC-01.3 Given host disconnected/backoff active, When overview renders, Then ConnectionBanner (with retryAfterMs when armed) replaces stats and links Diagnostics.
- AC-01.4 Given `checkForUpdates` off, When overview loads, Then no update banner and no `updatecheck` call is made; given it on + available, banner shows latest with release link (existing behaviour).
- AC-01.5 Given empty library, When overview renders, Then onboarding card offers queue-current and playlist import.

## MOD-02 Download manager
- AC-02.1 (existing) Queue single/playlist, dedup (`existing`/`duplicate`), caps 200/5000, cancel-kills-subprocess, retry×3 transient/permanent classification, crash-resume requeue — all 2.7.2 tests still pass.
- AC-02.2 Given a `preview` (≤120s) in flight on the pipe, When user cancels an unrelated job, Then cancel completes ≤1s (threaded dispatch, G-03) — measured in integration test.
- AC-02.3 Given retag/reanalyse/process jobs queued, When Downloads renders, Then kind badge + stage labels show and cancel/retry follow the same rules as downloads.
- AC-02.4 Given a mutating call that times out after send on an answered connection, When SW replies, Then `ambiguous:true` surfaces "check Downloads" copy and **no** blind replay occurs (existing-background-test pattern).
- AC-02.5 Given errored jobs, When expanded, Then `last_error`/stage-specific errors show URL-query-scrubbed text (existing scrub matrix holds for new kinds).

## MOD-03 Music library
- AC-03.1 Given ≥1 track, When user searches a substring of title/artist/album, Then matching tracks return keyset-paged (≤200/page), newest-first by default sort.
- AC-03.2 Given an FTS-hostile query (`"`, `*`, `OR`, unbalanced quotes), When searched, Then results are literal-token matches or empty — never a SQL/FTS error surface and never a 500-equivalent host error.
- AC-03.3 Given filters (format/key/camelot/BPM range/rating/played), When applied, Then each narrows results and chips are individually removable; clearing all restores the unfiltered set.
- AC-03.4 Given a track whose file was deleted externally, When library renders, Then the row shows "file missing" and `library.get` still returns metadata; play/studio actions are disabled with reason.
- AC-03.5 Given a pre-3.0 (v1) DB, When host starts, Then migration §DB-7 completes, `library` rows appear as `tracks` with identical paths/counts, and a second start is a no-op.
- AC-03.6 Given DB loss (fresh DB + intact OUTPUT), When reconcile runs, Then tracks are rebuilt from embedded tags incl. Source-comment video_id recovery (existing behaviour, extended columns).
- AC-03.7 Search performance: p95 ≤150ms against a seeded 10k-track DB (test harness fixture, CI standard tier acceptable).

## MOD-04 Music player
- AC-04.1 Given a library track with file present, When played from dashboard, Then audio streams via loopback media server (Range seek ≤500ms), bar shows playing state, Media Session metadata set.
- AC-04.2 Given playback started in dashboard, When panel opens, Then panel mirrors state and its pause/next/seek controls affect the dashboard-owned element; given owner surface closed, Then playback stops and all bars clear.
- AC-04.3 Given wrong/absent media token or unknown track_id, When requesting `/media/…`, Then 404 (no oracle), no file bytes; given a path-traversal track_id/row, Then refused (host-side resolution only).
- AC-04.4 Given ≥30s played (or ended), When playback stops, Then exactly one `library.played` record exists and `play_count` increments once; given <30s, Then no record.
- AC-04.5 Given host restart mid-playback (token rotation), When stream errors, Then PlayerService re-sessions once and resumes or shows the error toast — never a silent stuck "playing".

## MOD-05 Audio intelligence
- AC-05.1 (existing) Rescued/sub-gate BPM is never written to tags or shown as the track's BPM; refused key shows "not confident", never a guessed key.
- AC-05.2 Given a completed analysis, When track detail renders, Then BPM primary/alt/contested wording, ambiguity label and confidence-as-score appear; the words "probability"/"% confident" appear nowhere.
- AC-05.3 Given quality data captured, When `quality.report` is called, Then codec/bitrate/duration/loudness/TP/clipping fields present-or-absent honestly (absent ≠ zero-filled).
- AC-05.4 Given golden fixtures, When detectors run, Then Python and JS preview decisions remain identical on identical PCM (existing parity suites green; no accuracy claim beyond fixture-set version is made in UI copy).

## MOD-06 Metadata Studio
- AC-06.1 Given edited fields, When Apply is clicked, Then a confirm dialog lists the exact diff (field: old → new, artwork action) before any job is created.
- AC-06.2 Given Apply confirmed, When retag job completes, Then embedded tags (ffprobe/mutagen read-back per format, `test_metadata_embed` patterns) match, `tracks` row matches, and a `metadata_history` row exists.
- AC-06.3 Given retag failure (corrupt temp/invalid artwork URL), When job errors, Then the original file is byte-identical, `tracks` unchanged, artwork URL non-HTTPS/artwork probe-failure degrades per existing rules (job done w/ `metadata_error` only for the artwork-keep case).
- AC-06.4 Given a previous tag set, When "revert" is invoked, Then a new retag job restores it (history append-only).
- AC-06.5 Given MB re-match, When gates fail (title<0.90 etc.), Then no fields change and the UI says unmatched (existing conservative gates).

## MOD-07 Audio Studio
- AC-07.1 Given trim/normalise on a library file, When the process job completes, Then output validates (ffprobe codec/duration), replaces via atomic-replace, and loudness-after is reported when measured.
- AC-07.2 Given convert FLAC→MP3, When job completes, Then a **new** track row+file exist and the FLAC original is untouched; given convert to an existing-file dedup hit, Then the job finishes as the existing/existing-file path (no overwrite).
- AC-07.3 Given failure/cancel mid-process (incl. kill -9 of host), When next start runs, Then original is byte-identical (or process temp is swept by existing stale-temp machinery) — never a truncated "completed" file.
- AC-07.4 Given reanalyse on a file whose detectors refuse, When job completes, Then previous BPM/key/quality values are retained and the refusal is recorded (existing refusal semantics).

## MOD-08 AI Music Assistant
- AC-08.1 Given no provider configured (default), When Assistant opens, Then disabled state explains opt-in; `assistant.chat` errors `Assistant is not enabled` and **zero** network calls occur.
- AC-08.2 Given a configured fake provider (test stub), When user sends a message with a track attached, Then only that track's whitelisted fields leave the host (stub asserts payload keys ⊆ allowlist; no paths/keys/whole-library).
- AC-08.3 Given provider returns an action card, When it renders, Then it is inert until clicked; clicking dispatches the normal typed method through normal confirm gates; **no test can construct a path where provider text mutates state without a click** (contract test greps the dispatch surface).
- AC-08.4 Given `assistant.configure` with a key, When `assistant.status` is then called (and logs inspected), Then `key_set:true`, the key string appears in **no** response/log/diagnostics bundle.
- AC-08.5 Given provider timeout/error/garbage-JSON, When chat runs, Then a labelled provider-error state shows and no reply is fabricated; conversation row still records the user turn.
- AC-08.6 Given a conversation, When user deletes it, Then its messages are gone from DB and `library.get`-adjacent surfaces (assistant history excluded from diagnostics bundles by construction test).

## MOD-09 Analytics
- AC-09.1 Given jobs+plays across ranges, When `stats.overview(days=30)` runs, Then downloads-by-day sums equal `jobs` counts for the window (fixture-verified), format mix sums to library total.
- AC-09.2 Given zero activity in range, When analytics renders, Then empty states per chart (no zeroes-as-data claims).
- AC-09.3 Given analytics open, When network is monitored (test), Then zero egress calls occur (local computation proof).

## MOD-10 Settings & diagnostics
- AC-10.1 (existing) All 2.7.2 option keys keep names/defaults/semantics; save-revert on storage failure; `musicbrainz` default off; `browserPreview` off-by-default popup-only.
- AC-10.2 Given diagnostics export clicked, When bundle downloads, Then it contains diagnosis.json + redacted log tail + versions/counts, and contains no API keys, no assistant content, no unscrubbed URLs (fixture scan test).
- AC-10.3 Given `sidePanel` permission present, When manifest checker + release gate run, Then exact permission set matches the 3.0 pin (TD-08 atomicity) and no other permission crept in.
- AC-10.4 Given theme=density settings changed in dashboard, When panel opens, Then `storage.onChanged` applies them without reload (cross-surface test).

## Cross-cutting gates (release-blocking)
- AC-X.1 CI fast+standard tiers green in the **pinned** environment (resolves the audit's local golden discrepancy before freeze); JS suites green against **shipped bundles** (TD-05 closed).
- AC-X.2 Whitelist parity: SW methods == host `METHODS` (existing test, extended to all new methods).
- AC-X.3 Job-Object runtime test passes: launcher killed with live child tree ⇒ tree reaped (TD-01).
- AC-X.4 Media server: external-interface bind attempt refused by construction (loopback-only assertion test); token oracle test (AC-04.3).
- AC-X.5 Installer: temp-root engine suites green; **RC-01 clean-VM execution recorded** before release (not waivable by default this time — owner decision recorded if waived).
- AC-X.6 Licence: RC-05 FFmpeg particulars recorded, or an explicit recorded owner override (same honesty rule as 2.7.2).
- AC-X.7 No `TODO/FIXME` debt markers introduced; coverage of new modules ≥ the modules they replace (no suite drops below its 2.7.2 count).
- AC-X.8 Accessibility spot-audit: keyboard-only completion of queue/play/search/edit flows on dashboard+panel; focus visible; dialogs trap/return focus (UI spec §14).
