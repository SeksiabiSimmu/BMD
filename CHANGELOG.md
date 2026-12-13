# Changelog

## 3.0.1

Patch release on 3.0.0 (protocol v2 / schema v5 unchanged; detectors and
installer behaviour unchanged). Post-release hardening from independent
reviews, plus the documentation consolidation merged after 3.0.0.

### Fixed
- Extension/helper compatibility: a matching 3.0 helper that negotiated
  protocol 1 (caller offered no range) was wrongly reported incompatible;
  acceptance is now capability-based (`protocols_supported`), pinned equal
  across extension and host by cross-boundary tests, with an actionable
  repair message for genuinely old helpers.
- Library keyset paging no longer drops NULL-sortkey tracks (BPM/duration/
  title sorts, both page-boundary transitions, non-ASCII titles).
- Streaming PCM decode in intelligence and waveform-peaks paths enforces its
  time budget with a timed reader thread and process kill on expiry, instead
  of blocking forever on a stalled decoder; abandoned streams clean up
  without wedging reader threads or masking consumer exceptions.
- Media-server token check compares as bytes: a non-ASCII token answers the
  designed 404 instead of dropping the connection.
- Non-object Native Messaging frames answer `malformed_request`, not
  `internal` with an exception traceback.

### Changed
- `release_gate.py --run-tests` derives its Python suites from the CI
  standard tier in `ci.yml` (it had drifted behind), and a malformed tree
  reports NOT READY instead of escaping as a traceback.
- Documentation consolidated: live guides under `docs/` (README map,
  USER_GUIDE, TROUBLESHOOTING, ARCHITECTURE, DEVELOPMENT), frozen records
  under `docs/history/`; README gains 3.0 highlights and per-release
  verification status; GitHub issue/PR templates and a code of conduct added.

### Security
- No protocol, permission or dependency changes. Residual documented items
  stand (DNS-rebinding TOCTOU on artwork fetch, same-user filesystem races,
  plaintext AI key at rest in the user profile, player ownership window,
  fingerprint false positives); the fixes above close the token-check and
  malformed-frame edges.

## 3.0.0

BMD 3.0: the complete browser extension. Protocol v2 (negotiation, structured
error codes, request-id idempotency, threaded slow lane), schema v5, integrated
music library with search/playlists, in-extension player with loopback media
streaming, audio intelligence (loudness/clipping/spectral/fingerprinting on the
preserved production detectors), Metadata & Audio Studios with protected
originals, optional AI assistant (off by default), DJ recommendations and local
analytics. See docs/history/roadmap-bmd-3.0/ for the specification and audit trail.

### Added
- Music library (FTS search, facets, playlists/smart collections, duplicate
  candidates, consistency checks) on schema v2-v5 additive migrations.
- Integrated player with loopback-token media streaming, waveform/artwork
  caches, queue/repeat/shuffle and cross-surface playback state.
- Audio intelligence: LUFS/true-peak, clipping, silence, spectral features,
  chroma fingerprinting; production BPM/key detectors unchanged.
- Metadata Studio (batch tags/artwork, filename tools, undo history) and
  Audio Studio (normalize/limit/trim/convert/restore with backup-protected
  atomic commits).
- Optional AI assistant (OpenAI-compatible/Ollama, off by default, confirm-only
  action cards), deterministic DJ recommendations, local analytics.
- Queue priority, bandwidth presets, protocol-v2 negotiation/idempotency.

### Changed
- Extension requires a protocol-2 helper (2.7.x helpers report incompatible
  with a setup-repair hint). Version unified to 3.0.0 across all literals.


## 2.7.2

Remediation release on top of 2.7.1 (Phase 2 audit fixes). Detector thresholds
and policies are unchanged; BPM/key accuracy remains not human-validated
(0 human labels collected). 2.7.2 is the first release containing the
YouTube Music shadow-host button fix, which landed on main after the 2.7.1
release was published from an earlier commit.

### Changed
- **MusicBrainz lookup is now opt-in (off by default).** Fresh installs no longer
  send track title/artist anywhere; enable "Match MusicBrainz metadata" in the
  popup or dashboard to turn matching on. Preferences already stored by the user
  are preserved exactly as they were - nothing is silently reset.
- **Fail-closed tool execution.** The helper runs only the app-managed copies of
  yt-dlp/ffmpeg/ffprobe/deno, or the exact system path recorded at install time
  for an explicit `--reuse-system` install. A missing pinned binary is now a
  clear, repairable error instead of silently executing whatever PATH resolves,
  and diagnostics flags recorded system binaries as not app-managed.
- **Third-party license distribution completed.** Setup now installs a
  consolidated `THIRD-PARTY-NOTICES.txt` (including Deno's MIT text and yt-dlp's
  Unlicense) and `FFmpeg-SOURCE-OFFER.txt` with GPLv3 corresponding-source
  directions under `tools/licenses/`; the standalone extension archive now
  carries BMD's MIT `LICENSE`. Uninstall removes the license files setup
  installed.

### Fixed
- **YouTube Music button no longer crushes the volume slider** (carried from
  main into this release): the button floats in a shadow-DOM host above the
  player bar instead of widening it, and an enqueue the worker never answers
  now times out cleanly instead of sticking on "Queuing...".
- Broken CI standard tier (same-step PATH): the locked-FFmpeg step now invokes
  the binary by full path.
- Silent failures now log: tempo/key analysis failures and update-check
  failures leave a log line instead of vanishing.

### Packaging / security
- CI gains hash-pinned gitleaks (blocking), Ruff (blocking), Dependabot, and
  advisory pip-audit over dev dependencies; Python/Node toolchain versions are
  exact-pinned and `release.json` records the source commit and tree cleanliness.
- The installer remains **unsigned** (unchanged); verify SHA-256 via
  `SHA256SUMS.txt`, then SmartScreen "More info → Run anyway".

## 2.7.1

Post-2.7.0 hardening release. Detector thresholds and policies are unchanged;
BPM/key accuracy remains not human-validated (0 human labels collected).

### Changed
- **Clean download filenames.** Files no longer carry the source video id suffix
  (`Song [dQw4w9WgXcQ].wav` → `Song.wav`); a trailing bracketed identifier is removed
  only when positively identified (this video's own id, or an 11-character
  digit+letter token), so legitimate bracketed title text (`[ExtendedMix]`,
  `[Official Video]`, `(VIP Remix)`) is preserved. Accidental duplicate extensions
  are prevented, and a different video that cleans to the same title lands as
  `Name (2).wav`, `(3)`, … — existing files are never overwritten. Video ids remain
  in the job/library records for deduplication and history.
- **Wider embedded metadata.** Composer, publisher, ISRC and disc totals are now
  carried through whenever the source provides them (MusicBrainz additionally
  supplies disc totals; absent stays absent, never invented): WAV gets them in
  the ID3 chunk (TCOM/TPUB/TSRC, TPOS total) alongside FFmpeg's RIFF INFO list,
  FLAC gets Vorbis comments, MP3 gets ID3 frames (ISRC as `TXXX:isrc`, as FFmpeg
  writes it). A failed WAV metadata embed is recorded on the job
  (`metadata_error`) with the audio preserved, instead of only a log line.
  The library scan also re-indexes clean-named files after a database loss by
  recovering the video id from the embedded Source comment.
- **Experimental browser tempo/key preview (opt-in, off by default).** The popup
  gains a clearly labelled preview that analyses a locally picked audio file
  on-device (Web Audio decode + Worker). It never writes tags and never replaces
  the Python helper's results; unchecking the option fully disables it.
  Browser decoding differs measurably from the FFmpeg production decode, so
  preview values can differ from the tags the helper eventually writes.

### Fixed
- **Short-track analysis heard the file tail instead of the opening.**
  The binary capture cap in the helper (`helper.command`) was fixed at
  1,600,000 bytes (presumed 50 s) while `decode_mono` requests up to 120 s
  (3,840,000 bytes), so analysis silently received the last 50 s for files
  over 50 s. The cap is now derived from the decode constants and the full
  documented opening stretch reaches the detectors. Expect BPM/key tags on
  re-downloads to differ in some cases (on the validation corpus: BPM
  changed on 49/200 tracks, key on 93/200, E1 flips on 19) — no detector
  thresholds or policies changed; the spanning audio is the documented one.
  Human-labelled accuracy validation of either span remains pending.
- **MusicBrainz covers never reached the FLAC/MP3 encoder** (the fetched bytes were
  never written to the temp cover file), so encodes with a MusicBrainz cover failed.
  Covers are now written, decode-probed before encoding, and dropped with a warning
  when unusable — the audio is never lost to artwork. The `Unknown artist`
  display fallback is no longer embedded as a tag, and interrupted WAV embeds
  (`.id3tmp` leftovers) are swept by the library scan.

### Tests
- Filename unit tests (id shapes, legitimate brackets, Unicode, reserved names,
  collisions) and `tests/test_metadata_embed.py`: real encodes read back with
  ffprobe (and mutagen where available) for WAV/FLAC/MP3 tags, artwork, BPM/key,
  Unicode, placeholder absence, re-embed replacement, and post-embed decodability.

### Packaging / security (Phase 24)
- FFmpeg's GPLv3 LICENSE and README now install with the tools
  (`tools/licenses/`) in the online flow; the lock refresh preserves this.
- CI pins Playwright and globs the JavaScript suites instead of enumerating
  files, so new suites cannot be silently skipped.

### Final polish pass (completing 2.7.1 before publication)

- **Online-only installer.** The separate offline setup and the standalone
  `Application.zip`/`Setup.ps1` folder outputs are gone: the one setup exe
  downloads its SHA-256-pinned tools over HTTPS during installation (Setup.ps1
  and Application.zip exist only embedded in it). Stale artifacts of older
  layouts are removed from any output folder at build time, so only the newest
  release is ever handed out.
- **Notify-only update check (opt-in, off by default).** A dashboard toggle asks
  the helper to compare against the latest GitHub release (cached for a day;
  redirect- and URL-validated). Nothing is downloaded or installed by BMD
  itself — the dashboard links to the exact release tag page so the user can
  verify `SHA256SUMS.txt` first.
- **Reliability hardening.** Transactional job+library commits and a verified
  pre-migration database backup; a watchdog backstop for a wedged worker
  thread; the native launcher now runs the helper in a Job Object so no orphan
  processes survive it; hung native ports are dropped and redialled with a
  persisted backoff; a jobs-cache invalidation bug and a cancel-registration
  race are fixed; an oversized native reply now errors that one request
  instead of killing the host; the service worker keeps itself alive with a
  periodic cheap API call while a request (preview/diagnostics) is in flight,
  so idle termination cannot drop it mid-flight.
- **Installer and security hardening.** Every redirect hop is revalidated
  (HTTPS-only, loopback only under the test flag) in both the Python and
  PowerShell download paths; signed-URL query parameters are stripped from
  logs and error messages; stale temp-work sweeps unlink junctions instead of
  following them; component destinations from the payload lock are validated
  against the staging folder before any copy/delete; the rollback journal's
  previous-app path is boundary-checked; CI actions are pinned by commit SHA.
- **UX and performance.** Settled disconnected states in popup/dashboard,
  focus retention, two-step clear confirmation, settings revert on failed
  saves, tablist accessibility, and installer diagnostics that probe the
  singleton lock directly instead of waiting out the helper's startup lock
  (measured during development: one diagnose path ~15 s → ~1 s). Two new CI
  gates check Markdown links and Python import cycles.

Known limits unchanged: the installer remains unsigned (verify via the
published `SHA256SUMS.txt`, then SmartScreen "More info → Run anyway"), and
the service-worker keep-alive plus the launcher Job Object still need
verification in a real Brave profile and on a clean VM respectively — see
`RELEASE_NOTES.md`.

## 2.7.0

Detection you can interrogate, and a release you can reproduce. The full BPM/key
evidence base is `BPM_KEY_AUDIT.md` (Stages 1–8); figures quoted there are results
of those evaluations, not guarantees for arbitrary audio.

### Added
- **Structured tempo result.** Detection now reports competing metrical
  interpretations explicitly (primary/rival candidates with double-time,
  half-time, triplet or subdivision relationships, an eight-way ambiguity label,
  decomposed confidence, signal quality, coverage and swing flags). When evidence
  cannot settle the tempo, the completion notice names the rival
  (`BPM: 87 (alternative 174, contested)`) instead of presenting one number as
  certain; the embedded `TBPM` tag still carries the dominant reading and
  `detect_bpm()` semantics are unchanged for plain callers (rescued
  low-confidence readings are withheld, never tagged).
- **Wider tempo range (50–300 BPM) and full-track sampling.** Fast material above
  200 BPM is no longer folded to half tempo, and tracks longer than ~2.5 minutes
  are sampled with windows spread across the whole recording (ffprobe-guided).
  Swung subdivisions are recognised as subdivisions of the beat.

### Changed
- **Honest key refusal on real material.** Key detection declines to name a key
  when harmony is ambiguous or modal (no key tag written). On the 600-track
  GiantSteps+ EDM benchmark it answered 46% of tracks and was exact on about a
  quarter of all tracks (about half of answered ones) — versus perfect scores on
  synthetic test tones. Treat BPM/key tags as best-effort measurements.
- **Release build keeps one release per folder.** `build_release.py` now removes
  every previous `BraveMusicDownloader-*` output from the output directory before
  writing (newest release only), including the offline installer in online-only
  builds.
- **Page-button errors are visible on the button.** The YouTube page button now
  shows a short reason (reload tab / helper unavailable / timed out …) instead of
  a bare “! Error”, detects an orphaned content copy after an extension reload,
  and treats a missing background reply as a failure rather than “already queued”.
- **The installer no longer ships the Stage 5/6 research modules.** `beat_tracker.py`
  and `timbre.py` stay in the tree with their experiments as evidence, but
  production never imports them, so the payload excludes them (`RESEARCH_ONLY`
  in `scripts/build_release.py`).
- **Licensed under MIT.** The repository now carries a `LICENSE` file (MIT,
  maintainer decision); bundled tools keep their own licenses.

### Fixed
- **Mutating requests survive a helper that dies before answering.** A fresh
  connection whose helper exits while waiting for the previous helper’s lock never
  read the request, so those are now replayed (bounded: 5 tries / 45 s, waiting
  out the dial back-off) instead of being reported lost after one attempt.
  Connections that answered keep the single-replay behaviour; idempotency in the
  helper is unchanged. A request no helper ever answered is now reported as not
  sent (repair hint) rather than as an unknown outcome.
- **Analysis can no longer be failed by a missing tool.** Missing/broken FFmpeg
  or FFprobe, corrupt or empty audio and analysis exceptions degrade to “no
  BPM/key tag”; downloads themselves never fail because optional analysis could
  not run.
- **Release gate covers the root README version statement**, and a Windows CRLF
  false alarm in that gate’s test harness was fixed. Repository cleanup: this
  changelog plus `ARCHITECTURE.md`, `SECURITY.md`, `DEVELOPMENT.md` and
  `CONTRIBUTING.md` document the current tree; the `.serena/` tool cache is ignored.

### Security
- No permission, protocol or dependency changes. `tools.lock.json` pins are
  unchanged (Python 3.12.10, yt-dlp, Deno, FFmpeg; SHA-256 verified at install).

### Tests
- The browser suite now runs against real Chromium and Brave binaries
  (Playwright, unpacked extension, isolated profiles): 16 checks cover MV3
  registration, the service worker, permissions, page rendering, the content
  script, and both helper states (absent, and installed against an isolated
  temporary host). Separately, one framed protocol-level live download was run
  through the native bridge against that temporary install. A stale
  button-contract expectation in that suite (bare
  “! Error” text and reset timing after the short-reason UI) was corrected to
  the shipped behaviour; see `tests/test_browser.py`.

### Known limitations
- Installers remain unsigned; SmartScreen and antivirus behaviour on first run
  are unverified on other machines — verify downloads against `SHA256SUMS.txt`
  (see `SECURITY.md`). Clean-VM install/upgrade was validated through the
  simulated installer suites, not a disposable VM.

## 2.6.1

A clean-up pass after 2.6.0: the file itself is the whole deliverable, and the key tag is worth trusting.

### Added
- **Musical key detection is measured and written into every file.** The key estimate was redesigned: a bass-weighted chroma (the bass carries the chord root, so the low octaves weigh most) is matched against the Krumhansl-Kessler profiles, and the answer is accepted in two stages — first the tonic must beat every other tonic (whatever that tonic's mode), then major against minor of the winning tonic. Relative keys (C major / A minor) share every pitch class, so a song that never emphasizes its root is reported as unclear instead of guessed: a missing key tag now means "could not be told", never a coin flip. Measured on synthetic tonal material (48 progressions transposed through all 12 keys: major, natural minor, harmonic minor with its dominant chord, plus modal borrowings), the old detector returned the wrong key's relative on natural-minor material and refused 13 of 36 clear cases; the new one names all of them correctly and refuses only the genuinely ambiguous loops. The key travels in a `TKEY`/`INITIALKEY` tag; the completion message says "Key: Am".

### Changed
- **No more `.metadata.json` and `.cover.jpg` sidecars.** Every fact a sidecar held is inside the audio file itself (FLAC Vorbis comments, MP3 ID3v2, WAV `id3 ` chunk), so the sidecars duplicated it and drifted out of date the moment a tag was edited elsewhere. The helper writes the file and nothing else; a metadata failure (a failed ID3 injection, say) no longer leaves a stale sidecar claiming a cover is embedded. The library scan no longer counts orphan sidecars, and the Windows acceptance checks now verify the tags in the file instead of the JSON next to it.
- **The extension's pages share one module.** The popup and the dashboard used to carry their own copies of the request wrapper, the YouTube link rules and the settings code, and the copies had drifted apart. Both now load `common.js` (requests, link rules, settings, list rendering) and `poller.js` (queue refresh only while the tab is visible); the service worker stays a single file and remains the only code that talks to the helper.
- The store description of the extension is shorter (127 characters) and says what it does; the setting labels of the dashboard now match the popup's word for word.
- `ARCHITECTURE.md` and `TESTING.md` were rewritten from the sources: they still described a "V0.1" design with a localhost server and a Deno execution layer that never existed. `BUILDING.md`, `README.md` and `app/README.md` no longer quote test counts that go stale; the PowerShell script defines 58 cases, not 44, 49 or 54, and the C core test runs 672 checks, not 670. The planning artifacts of an earlier tool (`.superpowers/`, `docs/superpowers/`) were removed. In the final cleanup pass, `ARCHITECTURE.md`, `BUILDING.md`, `TESTING.md` and the other separate guides were consolidated into `README.md` and removed.

### Fixed
- **The offline installer could not install.** On a real PC every installation ended with "Setup did not complete (exit code 3): The bundled Python is not the version pinned for this release." The setup program unpacks the Python archive into its work folder under its entry name, which is `python` - so the archive is a file exactly where `Initialize-Python` puts the interpreter folder, and the first operation that needed an interpreter of its own removed that "leftover folder", that is, the archive itself. Under Windows PowerShell 5.1 the removal went unnoticed and the next operation found no archive and reported the wrong version; under PowerShell 7 the same defect stops with "Access to the path … is denied". Reproduced with the real script in a work folder laid out as the setup program lays it out, on a PC with an earlier installation (status check, install, re-check, install) and on one without. The archive is now left where it is and the interpreter takes a folder of its own (`python-2`); an archive that is missing has a message of its own; `Test-Sha256` answers `false` for a path that is not a file, on every PowerShell version, instead of raising whatever `Get-FileHash` raises there. The PowerShell harness gained four cases that build the setup program's layout (the archive as `<work>\python`, several operations in one work folder, a path with spaces, parentheses and a non-ASCII character), and the engine a test that installs Python from an archive of that name. Not covered by any test before: every earlier case kept the archive outside the work folder, under another name.
- **The popup's last line touched the bottom edge of the window.** The bottom padding of the page's body lies above the content that runs past the body's height limit, so the disclaimer ended flush with the popup's border. The gap now belongs to the footer, which is always the last element.
- **The popup's Queue tab showed "Loading…" and a "0" badge for as long as the helper was unreachable**, although nothing had been read. It now says that the queue is unavailable and points to the connection panel, which holds the reason; the badge shows a dash until the first successful read.
- The popup and the dashboard printed "Helper unavailable: Native helper unavailable…" when the helper was gone, the same reason twice. The helper's message is now shown once.
- **A pasted watch link with a video id of the wrong length was accepted by the popup and the dashboard** (`?v=short`): the pages' link rule now checks the id's length and form, as the service worker and the helper always did.
- The service worker refused `https://youtu.be//<id>`, which the helper accepts; the two rules now agree, and `tests/test_link_rules_agree.py` keeps them in step.
- The toolbar badge could read "x0" when the helper's counters were not numbers; anything that is not a number now counts as zero.
- The page button on YouTube lost keyboard focus while a track was being queued, because it was disabled; it now keeps its state in `aria-disabled`, keeps the focus, and its accessible name follows its state. After the extension is reloaded or updated, the button says that the tab must be reloaded instead of a raw error.
- Completion notices were not shown for jobs queued from the popup, the dashboard or the page button, only for jobs already watched at an alarm; the queue is now read back at once after every request that changes it.
- Errors of the `storage`, `contextMenus`, `notifications` and `alarms` APIs that were silently dropped are now reported with a message that says what failed; no code path in the service worker ends in an unhandled rejection.
- A test left an open download file and a temporary folder behind (`ResourceWarning` in `test_setup_flow.py`); it now closes what it opens.
- **A mutating request that left the browser was reported as if nothing had been sent.** The 2.6.0 retry rework dropped the unknown-outcome mapping: a queue request posted on a connection that died without an answer failed with the raw disconnect message, and the dashboard lost its "check the queue" guidance exactly when it mattered. The one idempotent replay stays (enqueue dedups per video and by existing file; cancel, retry and clear act on known states), and only requests that actually left the browser are replayed at all — one that the browser never started is still reported as not sent, with the browser's own reason (the regression the first real-browser run caught). 3 JavaScript tests corrected to the intended contract.
- `audio_core.py` had CRLF line endings from an earlier edit on Windows; the file would have been refused by the release gate's LF-only payload check. Normalized (and the working tree's `.gitattributes` keeps it LF from now on).

- **Deleting a folder no longer follows a Windows junction out of its boundary.** `bmdfs.safe_rmtree` walked with `os.walk(followlinks=False)`, which does not stop at junctions on Windows (a junction is not a symlink to Python), so the target's contents were deleted and the walk then failed. The tree is now removed by hand: a link or junction is unlinked as a link, never descended into.
- **The installation manager no longer reports a healthy install as broken native messaging.** When Brave's helper is already running it holds the singleton lock, so the manager's probe could not start a second helper and reported "Another Brave Music Downloader helper is already running" as BROKEN (with Repair offered). Setup's own probes now pass `BMD_ALLOW_DURING_INSTALL=1` like the install-time host check, and "already running" is reported as what it is: a helper started by the browser.
- **Setup.ps1's manager error path referenced an undefined variable** (`$script:ManageDebug`, never assigned), which would have masked the real failure when the status report was missing. The message now names the report path.
- **Completion notices reached only the first 50 queued jobs.** `watchJobs()` read the queue with the server's default page of 50; it now asks for the maximum page (200).
- **Loading more dashboard jobs could merge a stale page into a filtered list.** A page requested before a filter change (or clearing finished jobs) was merged when it arrived. Paging now carries a generation that `resetPaging()` advances, and late replies from an old generation are dropped. The popup's and dashboard's "Select all" checkbox also showed as checked with an empty selection (`0 === 0`); it now shows checked only when a non-empty selection is complete.
- The fabricated 2026-12-02 QA stubs (`FINAL_SYSTEM_QA_REPORT.md`, `PERFORMANCE_BASELINE.md`, `INSTALLER.md` and the unimportable `utils/`, `tools/`, `src/`, `test_harnesses/` modules that claimed conceptual passes) were removed. The final cleanup pass removed the historical QA/performance reports and the benchmark harness too; this changelog is the remaining record, and `README.md` (Status) states what was verified and what still needs other machines.
- **Production polish pass.** A mutating request that timed out after leaving the browser is now reported as ambiguous (outcome unknown) instead of a definite failure, matching the disconnect path. The dashboard queue refresh no longer drops a refresh requested while one is in flight, and discards replies captured before a filter change. A `chrome.storage.local` failure no longer bricks popup/dashboard startup or fails an enqueue that has safe defaults, and the queue watch can no longer reject unhandled (a non-string job title is coerced before slicing). Accessibility: primary-button contrast raised to at least 4.5:1, the popup format `<select>` is labelled, Cancel/Retry buttons and progress bars name their track, the page button has a `:focus-visible` outline, decorative glyphs are hidden from assistive technology, selection/connection counts are live regions, Enter submits the URL fields, and `forced-colors` / `prefers-reduced-motion` are honoured. Release gates: host permissions are now checked as an exact set (an extra host such as `*://*/*` fails), CI builds with `--require-pinned`, and `.gitignore` covers local secrets, logs, databases and build outputs before the first commit.

## 2.6.0

The setup program becomes an installation manager: it checks what is on the machine before it offers anything.

### Added
- **Deep-QA pass on a real Windows 10 PC with the product live**: the browser end-to-end suite ran against real Brave for the first time on Windows and caught a **P0**: a database migrating up from the 2.0.x songfinder era kept its own 3-column `library` table, and every download then failed at commit ("table library has 3 columns but 4 values were supplied", retried 3/3). The migration now replaces an incompatible leftover `library` table on every open (its rows are only cached path hints; the index rebuilds from the music folder). Regression tests cover both the old-database migration and the already-migrated case. The helper's worker loop also gained a clean stop flag (`WORKER_STOP`): native-host shutdown and tests stop it deterministically instead of leaving a daemon thread that could claim later work. Setup.ps1 now captures the engine's stdout/stderr and writes them to the log, so a silently failing engine run names its real problem.
- **Double-clicking the setup file opens an installation manager**, not an immediate installation. It assesses the machine first and shows a component table - the Brave installation, the program files, the installation record, Python, yt-dlp, Deno and FFmpeg (each executed for its version), Native Messaging (registration, manifest, launcher and a live helper round trip), the extension's link to the helper (via the helper's own contact marker), the Start menu entries and the Installed-apps entry - each marked green (working), yellow (needs attention), red (missing or broken) or grey (not applicable). Install, Repair and Uninstall sit under the table; every operation is followed by a fresh assessment, and the manager stays open for repeated operations. Uninstall asks once and keeps music, settings and history; Install is incremental - healthy components are reused and only missing or changed ones are fetched (the engine always did this; the manager now shows it). An older installed version is offered an update; a newer installed version is never downgraded. A legacy pre-2.3 installation is recognized conservatively, and an interrupted previous setup is reported so Repair can finish or roll it back.
- The engine gained a read-only `manage-status` report behind the manager: component states, ownership from the installation record (or conservative recognition when the record is missing), the version comparison against this setup, and the recommendation. 9 new engine tests; 3 new PowerShell-harness cases; 1 new JavaScript test.
- `/MANAGE` opens the manager explicitly. `/S` keeps its documented meaning: install silently. `/UNINSTALL`, `/REPAIR`, `/DIAGNOSE`, `/SELFTEST` and `/EXTRACT` work exactly as before.
- A timestamp-fragment YouTube URL (`watch?v=<id>&t=42s#start`) is accepted and canonicalized instead of refused, on both the extension and the helper side.
- **WAV downloads now carry their metadata inside the audio file.** After encoding, an ID3v2.3 `id3 ` chunk is injected with the title, artist, album, date, genre, track, BPM and cover art, so tag editors and players see them without the sidecar files (the `.metadata.json` and `.cover.jpg` stay as provenance). The rewrite streams through a 1 MiB buffer instead of loading the whole file, replaces any previous chunk, and replaces the file atomically.
- After a successful install, the extension folder in Explorer and `brave://extensions` open automatically, so the one browser step needs no folder navigation.

### Changed
- `(no option)` now opens the manager instead of installing right away. Scripts are unaffected: `/S` installs silently as before.

### Fixed
- **The dashboard called healthy FFmpeg and FFprobe broken.** Diagnostics asked every tool for `--version`, but FFmpeg and FFprobe only understand `-version` and exit non-zero for the other form; each tool now gets the flag it actually supports.
- **The manager's status check failed after an install** with "an item with the specified name ...python\python already exists". The work folder still held Python from the previous assessment (and a junction copy can leave a nested `python` folder), so the next call could not copy it again. Each operation now records where its work Python came from and reuses it when it serves the next one, replacing it cleanly otherwise; a folder that cannot be removed (a file briefly held open) falls back to a second folder instead of failing.
- **The manager window could not be closed after Install or Repair.** Closing was refused on the swap-in phase flag alone, and the manager never cleared it. Closing is now refused only while the engine that does the swap is actually running, a refused close is remembered, and the window closes itself as soon as the engine has stopped. The status table also leaked its row indices into the manager's return value, so closing the manager logged an "Exit code 0 1 2 ..." array instead of the real code; the rows are now added without returning their indices.
- **The manager did not show how to finish the extension step.** After a successful Install or Repair it now opens the extension folder and `brave://extensions`, as the non-manager flow already did, the status line names the exact folder to pick under Load unpacked, and an Open Brave button keeps the two steps one click away.
- **A talkative engine could hang setup, and its ellipses arrived as wrong letters.** Setup read the engine's output only after it had exited, so an engine that wrote more than a pipe buffer's worth waited for a reader that never came - and setup waited for the engine; both streams are now read from the first moment, each on a thread of its own. The pipes also decoded the engine's console code page instead of UTF-8, so every `…` became a wrong letter in the install log (`Registering the native messaging helperà` in this machine's own log); both sides now speak UTF-8.
- **Install and repair asked nothing while Brave was open**, then failed a minute later with "Files are in use" - and the extension had to be reloaded in Brave anyway. The manager now asks once to close Brave completely before it installs or repairs over an existing installation.
- **The manager called a healthy older installation broken.** The native-messaging probe expected the new version's helper to answer; an older helper is an update waiting to happen, not broken messaging. The probe now expects exactly the installed version's answer, and a newer one is never called broken either.
- **Uninstalling could delete a music folder placed inside the cache directory.** The uninstaller removes the whole cache folder, so a custom output folder (`BMD_OUTPUT`) inside it went with the cache. Cache pruning now preserves the configured music folder and its ancestors while still removing everything else around it.
- **The manager window crashed on launch under Windows PowerShell 5.1** (the install log showed `Exception calling "ConvertFromString" ... "Token is not valid."`): WPF's BrushConverter requires a `#` prefix on hex color strings; the status table's color literals now carry it, and a real render of the manager window under PowerShell 5.1 is part of the verification.
- **The manager showed the Brave browser as missing on a healthy install**: the status engine read the browser fact under the wrong key (Setup.ps1 writes it as `path`); the engine now accepts either key.
- **A WAV metadata sidecar could claim its cover was embedded when injection had failed.** The sidecar now records what actually happened, so a failed ID3 injection is visible instead of silently misreported.

## 2.5.0

The installer rebuilt as one program, and a release build that refuses to hand out a tree that is not ready.

### Windows verification pass (included in the released 2.5.0 files)
The first verification on a real Windows 10 PC (Brave 158), after the suite itself was made Windows-compatible (it had never run there): the installer work folder now survives nothing - the setup script empties its own `%TEMP%` work folder; the helper's worker thread survives a transient store error instead of dying silently; payload files are pinned to LF line endings (`.gitattributes`) and the release gate refuses CRLF files, so builds are byte-identical across platforms again; after an install the extension folder and brave://extensions open for the user. Evidence and remaining Windows gaps: `BUILD_AND_TEST_REPORT.md`.

### Added
- **One setup file.** `BraveMusicDownloader-Setup.exe` is a single Windows program of under 1 MB: a native launcher (written in C in `app/installer/launcher/`, built with Zig 0.14, importing only `kernel32`, `user32` and `shell32`) followed by the files to install. Double-clicking installs. In 2.4.0 the exe first had to be assembled on a PC with a C# compiler (`Build-Exe.cmd`), or one ran `Install-Dev.cmd`.
- **Offline installer.** `BraveMusicDownloader-Setup-offline.exe` carries Python, yt-dlp, Deno and FFmpeg (about 200 MB) for PCs without internet access. Nothing from it runs before its SHA-256 has been checked.
- **Command line for both files:** `/S` (also `/SILENT`, `/VERYSILENT`, `/QUIET`), `/CONSOLE`, `/UNINSTALL`, `/REPAIR`, `/DIAGNOSE`, `/SELFTEST`, `/EXTRACT=<folder>`, `/?`, `/LOG=<file>`, `/ALLOWDOWNGRADE`, `/REQUIREBRAVE`, `/NOSHORTCUTS`, `/REMOVEHISTORY`, `/ALLOWUNVERIFIED`. Exit codes 0–12 tell scripts and users exactly what happened (3 installer damaged, 7 Brave is not installed, 9 nothing is installed to remove, …). `/SELFTEST` checks a downloaded installer without installing anything.
- **Smart update with the offline file.** On an upgrade the offline installer copies an unchanged tool straight from the old installation instead of unpacking it again; a tool whose pinned hash changed comes from the installer file and is still checked against the pin.
- **Release gates with reasons.** `scripts/build_release.py` checks the tree before it builds: one version in nine places (extension manifest, helper, installer engine, setup script, setup program, its manifest, changelog, README, `VERSION`), the extension ID in three, the permission list, no version number written into an HTML page (the pages read it from the manifest; a literal went stale with every release before this one), no binaries or build debris in the payload, ASCII-only PowerShell for Windows PowerShell 5.1, JavaScript and Python syntax, no stale instructions. It stops with the file and the reason. `--require-pinned` refuses a lock whose tools are not pinned.
- **Reproducible builds.** The same sources, Zig version and lock always give byte-identical installers. `SHA256SUMS.txt` and `release.json` list every file with its hash and say plainly that nothing is signed.
- **The extension as its own archive.** `BraveMusicDownloader-extension-<version>.zip` holds the extension folder alone (`manifest.json` at the root of the archive), built as reproducibly as the installers. It is not a second way to install the program: without the helper that the setup file installs, the extension shows "Disconnected" and queues nothing.
- **The extension in a real browser, in the test run.** `tests/test_browser.py` loads the unpacked extension into Chromium through Playwright where that is installed (skipped elsewhere): the pinned ID, the version and the permissions the browser really grants, popup and dashboard rendered by the browser at 1280, 640 and 375 px, the page button on YouTube-shaped pages, and nothing in the console.

### Changed
- **Tools pinned and cross-checked.** yt-dlp 2026.11.23, Deno 2.9.8, FFmpeg 9.1, Python 3.12.10. Each hash was computed from the real download and compared with something the publisher published separately: the release's `SHA2-256SUMS` (yt-dlp), its `.sha256sum` (Deno), the `.sha256` on gyan.dev (FFmpeg), and python.org's Sigstore bundle, verified against the release manager python.org names for 3.12 (Rekor log index 194017046). Setup now refuses any tool file that does not match the pin, on every PC.
- `scripts/refresh_tool_lock.py` reads GitHub's latest release from the redirect of its `latest/download` link instead of the GitHub API (which allows 60 anonymous requests per hour), and refuses to pin a download it could not cross-check. `scripts/sigstore_verify.py` is new.
- Removed the old C# route: `SetupStub.cs`, `installer_launcher.c`, `kernel32.def`, `user32.def`, and with them `Build-Exe.cmd` and `Install-Dev.cmd`.
- `BUILDING.md` describes the new build (Zig 0.14, one command) and the optional browser suite; `docs/INSTALLATION.md` and `docs/RELEASE.md` are new.

### Fixed before release
- **A signed installer was rejected by its own readers.** A signing tool starts the certificate table on an 8-byte boundary and pads with up to seven zero bytes after the container's footer; both readers took anything after the footer as damage, so signing the finished installer made it unusable. The setup program's C core and `payload_container.py` now find the footer through the PE header's certificate-table entry and accept exactly that zero padding. Any other byte after the footer is still refused with exit code 3. Covered on both readers, in the compiled C core and with the compiled setup program.
- **The dashboard did not fit a narrow window.** Its narrowest layout was 763 px wide whatever the window: in a half-screen options tab on a 1280 px monitor, part of the page lay outside the window. Below 900 px the sidebar now wraps its entries and the pages fit at 640 and 375 px as well, measured in a real Chromium.
- **A stale version label.** The popup and the dashboard showed a version written into the page when it was built (it said v2.4 in this release's first builds, and v2.0 at 2.3). Both now show the version of the installed package, read from the manifest.
- **"Check the queue before trying again" when nothing was installed.** When the browser could not start the helper at all (no host registered, or a registration that names another extension), a click on the page button said the helper "disconnected before confirming this action", so the user was sent to look for a job that could never have been queued. Nothing posted on such a connection can have reached a helper, so the button now says what happened and "Run the Brave Music Downloader setup again to repair it". A connection that answered before it dropped still reports an unknown outcome.
- **The Overview described WAV whatever the format chosen.** Its "Audio profile" panel now follows the saved format (24-bit PCM WAV, 24-bit FLAC, MP3 at 320 kbps) and changes with the dropdown on the settings page.
- **The WAV cover was described wrongly.** The pages and the README said the cover is embedded or saved as `cover.jpg`; the helper writes `<track>.cover.jpg` next to the track. Text corrected in the popup, the dashboard and the README; the helper is unchanged.
- **A failing progress display could fail a setup that had succeeded.** `Invoke-EngineRun` in `Setup.ps1` reads the progress file once more after the engine has exited (everything, when the engine ended before the first poll). A display that failed during that last read threw, and setup reported a failure although the engine's result was a success. That read is now guarded like the ones during the run: the display is switched off, the reason goes to the log, and the result is the engine's. PowerShell case `engine-run-display`.
- **Setup paused once more after its last attempt.** Both download retry loops of the installer engine waited after the final try as well, before saying that the download failed. On a PC without a network the first download is tried three times: pauses of 1 and 2 seconds between the tries, and until now a third, useless one of 3 seconds at the end. A pause now only follows a try that another one comes after.
- The Overview says why "Recent activity" is empty while the helper is disconnected, instead of showing nothing.
- `bmdfs.read_json` is covered by tests for files written by other editors: a byte-order mark, CRLF line ends and non-ASCII text are accepted, and a torn, empty or non-UTF-8 file gives the default instead of an error.

### Tests
- Python: 133 → 306 tests. New since 2.4.0: the 2.5.0 setup flow (downgrade guard, offline bundle, "Programs and Features" entry, cancel channel, result file, diagnosis), the installer container, the compiled launcher core (a native test compiled from the same C file: 670 checks, plus a C-versus-Python parity test), the real setup program under Wine (14 tests: self-test, extraction, damaged, truncated and signed files, the hand-over to PowerShell, every exit code), the 44 PowerShell cases of `tests/ps/Test-Setup.ps1` run through PowerShell 7, the release build (gates with reasons, byte-identical rebuild, the extension archive, read-back of the built installer with the parser the setup program uses), and the extension in a real Chromium (15 tests, Playwright).
- JavaScript: 67 → 72 (the version from the manifest, the audio profile that follows the format, the honest empty state, the "not sent" report of a request to a host the browser never started).
- Not verified here, because no Windows PC was available: the complete installation on Windows with Windows PowerShell 5.1, SmartScreen, the uninstaller, live YouTube downloads in Brave. The list is in `WINDOWS_QA.md`; what each installation case was tested with is in `docs/QA-REPORT-2.5.0.md`.

## 2.4.0

Formats, embedded metadata, a smart installer and a simpler UI — plus a full code, security, performance and permission audit.

### Added
- **Output formats: WAV, FLAC and MP3.** Choose per download from the popup or dashboard; the format travels with the enqueue RPC and is stored in the job. WAV stays 24-bit PCM (lossless, the original product behaviour); FLAC is 24-bit lossless compressed (~50% smaller); MP3 is 320 kbps CBR for compatibility. The file extension and library index follow the chosen format. An unknown format is rejected at the native-host boundary.
- **Embedded metadata.** Title, artist, album, date, genre, source URL and **BPM** are written into the file itself (FLAC VORBIS_COMMENT / MP3 ID3v2 `TBPM`), plus a JSON sidecar. **Cover artwork is embedded inside the file** for FLAC and MP3 (a real attached-picture stream); WAV keeps a `cover.jpg` sidecar because RIFF `LIST/INFO` cannot hold a picture portably.
- **BPM detection.** A pure-Python autocorrelation over the decoded mono envelope (no numpy, no extra tool) runs once per track before the encode and is folded into the 60-200 BPM musical envelope. Best-effort: it never blocks a download.
- **Smart installer.** On update, the installer reads the previous `install-manifest.json` and reuses any component whose pinned SHA-256 still matches and whose files are present — unchanged Python/yt-dlp/FFmpeg/Deno are copied from the old app instead of re-downloaded (~200 MB saved). A changed or missing component is repaired automatically. The manifest records `update.reused` / `update.repaired`, and Setup.ps1 prints "Reused unchanged components: …" / "Repaired/updated components: …".
- **Simpler dashboard and popup.** The default UI shows only the format dropdown and the queue; metadata, normalize, MusicBrainz, artwork, organize, trim and notifications are behind an "Advanced options" toggle that remembers its open/closed state across sessions.

### Fixed (audit findings)
- The right-click menu and keyboard shortcut always enqueued **WAV** regardless of the saved output format (a hard-coded `format:'wav'` in the service worker); they now use the saved format (WAV/FLAC/MP3) and fall back to WAV for an unrecognized stored value.
- The popup's host-version gate used `minor >= 0`, which is always true — it accepted helpers older than the current RPC contract (a 2.2 helper answers `health` but rejects the `format` enqueue parameter). The floor is now 2.3.0, the first helper that accepts `format`.
- The dashboard prefilled the quick-download field from any tab whose URL merely *contained* "youtube.com/" (e.g. `https://example.com/youtube.com/x`); it now parses the hostname and prefills only from real YouTube tabs.
- Dead code: the `wav_command()` back-compat wrapper (its comment claimed callers that no longer existed) and its stale import were removed after reference verification.

### Changed
- **Removed the `tabs` permission.** The extension only reads the active tab's URL/title, and the YouTube host permissions already expose those fields for YouTube tabs; the sensitive `tabs` permission (URL/title access to every site) was unnecessary and is gone. `tabs.query` and the context menu/shortcut behavior are unchanged.
- Format-neutral user-facing copy: the extension name dropped the "(WAV)" suffix; the page button reads "↓ Save"; menus, notifications and the quick-download panel no longer say WAV when the chosen format may be FLAC or MP3.
- Version floors: the popup rejects helpers older than 2.3.0 with a clear "run setup again" message instead of failing later on the first format request.

### Tests
- Python: 125 → 133 (format pipeline for FLAC/MP3, embedded artwork, BPM, unsupported-format rejection, smart-installer reuse/repair, legacy-name upgrade compatibility).
- JS: 57 → 67 (format dropdown persistence and enqueue flow, advanced toggle, saved format restore, the audit fixes above).

### Performance (Phase 2 work, each measured before and after — see `docs/PERF-PHASE2.md`)
- Download progress is stored at most 4 times per second instead of on every yt-dlp output line (the first and last tick and all state changes are always stored): 67 -> 9 database updates per 3-minute track.
- The library scan at helper start writes in batches of 1,000 files in one transaction and no longer rewrites unchanged rows or holds every path in memory: 100,000 files, first scan 18.5 s -> 2.2 s, rescan 2.7 s -> 1.5 s, extra RAM 88 MB -> 14 MB.
- Reconnect is quicker: a starting helper polls the single-instance lock every 50 ms (was 200 ms) and the extension's one read-only retry waits 100-200 ms with jitter (was a fixed 350 ms).
- The dashboard stops polling while its tab is hidden and refreshes at once when shown again; refreshes can no longer overlap.
- The deep dependency check streams the hash instead of loading the whole tool into memory (+300 MB for a 300 MB file before) and reports "unknown" instead of a false mismatch when no per-file hash was recorded.

### Fixed (Phase 2)
- The popup's "Check connection" step compared the helper's version to a hard-coded `'2.0'`, so a freshly installed 2.3.0 helper reported "incompatible" and left the popup permanently "Disconnected" — the same symptom reported from a real Windows 10 PC. The popup now checks the helper's version against a real floor and reports its version; the manifest already pins the allowed extension id, so the host is trusted once it answers.
- A dead fourth argument to the preview `api()` call (a timeout the function signature never accepted) has been removed; the background already applies the 140 s preview timeout.

## 2.3.0

Rebuilt from the 2.0.1 installer source to the 2.3 feature set. The original 2.3 working tree was not available, so this is a re-implementation checked by new automated tests.

### Added
- Setup now ends with a real native-messaging round trip through the compiled launcher (`--check-host`); if the helper does not answer, the install is rolled back with the helper's own error output.
- `installer_core.py hostcheck` explains a "Disconnected" dashboard: registry keys, manifest, allowed extension ID, launcher, host-paths and a live round trip (command in the README).
- The dashboard translates common connection errors (blocked ID, missing registration, timeout, helper exited) into what to do.
- Helper log `%LOCALAPPDATA%\BraveMusicDownloader\logs\helper.log` (rotating): job attempts, retries, errors, startup maintenance; its path is shown in Diagnostics.
- Resumable downloads and replay of the WAV step from a cached source (per-job cache, `yt-dlp --continue`).
- Atomic, validated WAV commit that never overwrites an existing file; stale `.processing-*` temp files are cleaned up.
- Persistent native port with back-off, one read-only retry after a disconnect, and no automatic replay of state-changing requests.
- Host singleton lock waits briefly so a quick reconnect does not collide with the previous host.
- Paged queue history (keyset pagination), server-side state filters, "Load more" in the dashboard.
- SQLite: WAL + `synchronous=FULL`, composite indexes, schema versioning, pre-migration backup, library index.
- Diagnostics: tool source (private/system), ownership, database health, cache size, free space; "Run checks" forces a reconnect.
- Retry policy with permanent vs transient failures; free-space check.
- Transactional installer with journal, rollback, crash recovery, verified/resumable downloads, ownership manifest.
- Uninstaller with ownership checks, dry run, safe deletion boundaries, optional history removal.
- Release builder with consistency/permission/binary gates, deterministic payload and checksums; tool-lock pinning script.

### Changed
- Python runtime is 3.12.10 (last 3.12 release with Windows binaries), verified by its PSF code signature or a pinned hash.
- Cache moved to `%LOCALAPPDATA%\BraveMusicDownloader\cache` (removable); queue database stays in `%APPDATA%\BraveMusicDownloader`.
- Sender check for the native bridge compares scheme and host and accepts the popup and dashboard with a hash or query.

### Fixed
- **Upgrade failed with "Files are in use"** while Brave and the dashboard were open (seen on a real Windows PC): the browser restarts a dropped helper within seconds, and each new helper held the app folder open during the swap. Setup now stops helpers before every rename attempt (up to 40 tries), the helper declines to start while a live setup holds its lock (stale or dead locks are ignored), and the error names the program holding files when Windows can tell us. The failed run had rolled back cleanly.
- **"Disconnected" after a successful setup:** the native launcher copied the browser's requests to the helper with `Stream.CopyTo`, which leaves small writes in the pipe's 4 KB buffer; the browser keeps its end open, so the helper never received the first request. The launcher now forwards and flushes every chunk (both directions). The bug dates from 2.0.1 and could not show up without running the launcher on Windows.
- Setup could stop with `CERTIFICATE_VERIFY_FAILED` while fetching a checksum or download (seen on a real Windows PC, intermittently). The bundled Python cannot fetch an intermediate certificate a server forgot to send, so on a certificate-trust error setup now retries through Windows' own TLS stack (still verified; verification is never disabled). Checksum fetches also retry on transient errors.
- Unexpected setup errors now give a plain message (traceback goes to the log) and the rollback message no longer says "interrupted" for an ordinary failure.
- Checksum files in PowerShell `Get-FileHash` layouts (Deno's Windows `.sha256sum`) are now accepted; unreadable checksum files are reported with their first characters. Found on the first real Windows run.
- A malformed (but complete) native message no longer terminates the helper.
- Removed the unused localhost HTTP server and token file from the helper.
- Removed instructions that referred to scripts that no longer exist.

### Not verified
Windows installer/uninstaller execution, registry behavior, live YouTube extraction, Windows process-tree cancellation, power-loss recovery, SmartScreen/antivirus. See `WINDOWS_QA.md`.
