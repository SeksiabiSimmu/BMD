# BMD 3.0 — Beta Test Execution Report (Prompt 11)

Execution against the matrix in `BMD_3_BETA_TEST_PLAN.md`. Environment: dev host (user's everyday Windows, BMD 2.7.2 installed — untouched), Chromium 1259 + actual Brave binary, temp-root installer layouts. No VM available.

| # | Case | Result | Evidence |
|---|---|---|---|
| 1 | Clean install | ⚠️ engine-level pass | Temp-root transactional install suites green; built installer `/SELFTEST` rc=0. Real clean-VM GUI/silent install **not executed** (no VM/Sandbox) — RC-01 carried |
| 2 | Upgrade 2.7.2→3.0.0 | ⚠️ engine-level pass | v1→v5 DB migration fixtures preserve jobs/library; temp-root upgrade flows green. Real-profile in-place upgrade not executed (would alter user install) |
| 3 | Brave extension install | ✅ pass | Unpacked 3.0 extension loads in actual Brave + Chromium; pinned ID verified in-browser |
| 4 | NM registration | ⚠️ contents proven, live registration not written | Installer suites assert manifest/allowed_origins/launcher contents via FakeRegistry; no HKCU writes made on this host |
| 5 | Host startup | ✅ pass | Spawn→health 177 ms (perf baseline); subprocess restart test (new `boot_id`, state survives) |
| 6 | Reconnection | ✅ pass | SW backoff/drop-port suites + browser-restart SW recovery test in both browsers |
| 7 | Downloads | ✅ pass (simulated/live-tool lanes) | Full pipeline suites incl. real-ffmpeg lanes; no live YouTube download attempted against the user's real queue/profile |
| 8 | Recovery | ✅ pass | Crash-requeue, corrupt-payload placeholders, quarantine incl. `UnicodeDecodeError`, cancel-mid-studio original-intact |
| 9 | Library indexing | ✅ pass | Reconcile/commit population tests; 10k-track search ≤4 ms |
| 10 | Player | ⚠️ contract-level pass | Media HTTP contract + PlayerService state machine tested; **no audible-device playback test** (headless); Brave listen-through pending manual beta |
| 11 | BPM/key | ✅ pass (preserved) | Detector suites green; `audio_core.py` diff empty; synthetic benchmark recorded |
| 12 | LUFS/true peak | ✅ pass | Loudnorm round-trips in normalize/studio tests with real ffmpeg |
| 13 | Metadata editing | ✅ pass | FLAC/WAV retag round-trips read back via ffprobe, undo verified |
| 14 | Audio conversion | ✅ pass | WAV→MP3-192 conversion, original hash-identical, new track row verified |
| 15 | AI provider failure | ✅ pass | Disabled-refuses, stubbed failure scrubbing, >1 MiB refusal, loopback Ollama stub success |
| 16 | Database migration | ✅ pass | v0/v1/v2→v5 fixtures: history + library preserved, backups verified, downgrade refusal intact |
| 17 | Browser restart | ✅ pass | `test_zzzz_browser_restart_recovers_service_worker` in Chromium **and** Brave |
| 18 | Native host restart | ✅ pass | Subprocess kill/restart with `boot_id` change + job/media-session recovery tests |
| 19 | Disk exhaustion | ✅ by existing gates | `MIN_FREE_BYTES` permanent-classification tests (pre-existing); no destructive fill test run on the host disk |
| 20 | Uninstallation | ⚠️ engine-level pass | Temp-root uninstall suites (ownership-scoped; music/settings/history kept by default). Real-profile uninstall not executed |

## Defects found & fixed during beta execution

1. **Browser test harness timeout (test-only):** diagnostics wait predicate didn't know the new "Incompatible helper" state → 60 s ERROR instead of clean skip against the installed 2.7.2 host. Fixed predicate; retested green in both browsers.
2. All Prompt 10 fixes predate this run and were re-verified (restore_backup toggle, version 3.0.0 coupling, security mediums) — no new blocker/critical defects found in execution.

## Counts

Browser: **14 ok / 4 skipped / 0 fail ×2 browsers**. Python combined **270 OK** + installer **97 OK** + setup/manage **54 OK**. JS **203/203**. Release gates pass at 3.0.0; built installer `/SELFTEST` rc=0.
