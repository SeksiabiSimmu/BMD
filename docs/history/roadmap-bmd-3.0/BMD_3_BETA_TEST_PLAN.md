# BMD 3.0 — Beta Test Plan (Prompt 11)

Scope: validate the complete 3.0 implementation (Prompts 4–10, version 3.0.0) in realistic Brave/Windows conditions without altering the tester's everyday configuration. No new features; blockers/criticals found are fixed and retested.

## Environment constraints (verified by inventory)

- Test machine is the user's everyday Windows host with BMD 2.7.2 already installed (`%LOCALAPPDATA%\BraveMusicDownloader`) and Brave installed. **No real install, no registry writes, no profile changes** were made during beta validation.
- No Windows Sandbox (`WindowsSandbox.exe` absent) and no VM tooling available → clean-install validation is executed at temp-root engine level (the same transactional engine the GUI drives) plus `/SELFTEST`/`/EXTRACT` on the real built installer. A true clean-VM run remains RC-01 (carried, still owed).
- Playwright Python was ephemeral (`uv run --with playwright==1.66.0`); Chromium from the local Playwright cache (`chromium-1259`); Brave from `Program Files\BraveSoftware\Brave-Browser\Application\brave.exe` via `BMD_TEST_CHROMIUM` (actual Brave binary, isolated test profile).
- The installed 2.7.2 helper remains registered for the pinned extension ID on this machine, so browser tests classify it as an *incompatible* (protocol-1) host — several checks therefore skip by design rather than click against the real queue.

## Test matrix vs execution route

| # | Area | Route | Evidence target |
|---|---|---|---|
| 1 | Clean install | Temp-root installer suites + built `/SELFTEST` + `/EXTRACT` payload inspection | Windows report |
| 2 | Upgrade 2.7.2 → 3.0.0 | Temp-root upgrade flows (schema v1→v5 DB fixture migration in suites) | Regression report |
| 3–6 | Extension install, NM registration, host startup, reconnection | Real Chromium + real Brave (packaged build), SW lifecycle, restart-recovery test | Browser report |
| 7–8 | Downloads + recovery | Existing pipeline suites (fake tools + real ffmpeg lanes), crash-requeue tests | Execution report |
| 9 | Library indexing | Seeded 10k library + reconcile tests | Perf baseline (Prompt 10) |
| 10 | Player | HTTP contract tests + PlayerService unit tests (no audible-device test possible headless) | Execution report (gap noted) |
| 11–12 | BPM/key, LUFS/TP | Preserved-detector suites (82) + synthetic benchmark | Benchmark report (Prompt 7) |
| 13–14 | Metadata edit, conversion | Real-ffmpeg studio tests (round-trips read back independently) | Execution report |
| 15 | AI provider failure | Stub/gateway failure tests, disabled-path tests | Execution report |
| 16 | DB migration | v0/v1/v2→v5 fixtures in suites, upgrade-preservation assertions | Regression report |
| 17–18 | Browser/host restart | `test_zzzz_browser_restart_recovers_service_worker`, subprocess host-kill/restart tests | Execution report |
| 19 | Disk exhaustion | Existing permanent-error classification tests (MIN_FREE_BYTES gate) | Execution report (cited) |
| 20 | Uninstallation | Temp-root uninstall suites (ownership-scoped, history/music preserved) | Windows report |

## Classification

Blocker = release cannot proceed / data loss · Critical = core path broken · High = major feature impaired · Medium/Low = documented defects with workarounds. Any blocker/critical found is fixed minimally and its regression path retested before acceptance.
