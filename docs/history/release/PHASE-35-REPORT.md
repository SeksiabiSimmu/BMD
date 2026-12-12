# BMD Phase 35 — Release Readiness & Installation Validation

Date: 2026-12-12 · Target 2.7.1 · Repo `BMD-main-final` @ `e9f4580` (local only)
Method: independent execution and inspection this phase; inherited results are
labelled as such. No source, artifacts, index, or host installation modified.

## 1. Executive summary

Everything that could be executed without a disposable Windows environment
**passed**: full Python suite (590 tests OK), JS suite (159/159), both
installer `//SELFTEST`s, an isolated-profile real-Brave extension test, DB
and security code review via Serena symbols, and DB performance spot-checks.
**No defects were found.**

However, the designated critical gate — clean installation of the real
online/offline `Setup.exe` binaries on a disposable Windows system (§5), plus
real upgrade (§6), matching-ID native-host E2E (§7), and real uninstall (§10)
— **could not be executed**: this machine has no Hyper-V, no Windows Sandbox,
no Docker, and no WSL distro, and running the installers on the owner's
everyday installation is prohibited. The shipped executable's end-to-end
install path (real registry, shortcuts, ARP, network download) has therefore
still never been run on a clean machine, a standing caveat since 2.6.1.

**Final verdict: D. BLOCKED** — required testing unavailable due to
infrastructure (no disposable Windows environment). All executable
substitutes pass; §17 lists the unblock path.

## 2. Repository and artifact integrity — PASS

- Branch `main`; HEAD `e9f45802ab70a183aa8ef88ef1038f1293f15c80`; parent
  `9416491011813db336d66622e8e155b00b4cca99` ✓
- Tracked modifications (staged + unstaged): **0** before and after testing.
- `VERSION` = 2.7.1. Artifact SHA-256 (full) match `../../../evaluations/release/artifact-manifest.json`:

| Artifact | SHA-256 |
|---|---|
| Setup.exe (online) | `2967562eb212bb1f65b9cbde06667b902693866f77030937bfaab903b10b1db3` |
| Setup offline | `922496f8a759ba21adf1f8931c80800b061e4d029534cdcf0819914f605a359b` |
| Extension ZIP | `325a47f8f304c67790b1895c1b603a8c779525b17e4494ac9db55f46af990de5` |
| Application.zip | `ba06a454c10fddb56b59a4968b85735bf6578a45d0b5d3ac2603f4cae7c4e385` |
| Setup.ps1 | `bf74236b481e7b0f2b65ee0dc28ab183f964dda1085d995e340577308222149f` |

- Remote `main` (GitHub MCP `get_commit`) is still `9416491…`: the 2.7.1
  commit is local-only; CI has not run on it (push not authorized).

## 3. MCP environment health — PASS (Serena transport caveat, §4)

- Mimosa: still absent (plugin cache, config grep 0, `.mimosa/` gone);
  git hooks samples-only; no gate returned.
- Live this session: Context7 (resolve+query OK), Playwright (tabs OK),
  Sentry (`whoami` OK), Sequential Thinking (OK), GitHub MCP (`get_me`,
  `get_commit` OK).
- Serena server 2.1.0 healthy; in-harness HTTP transport was down at session
  start — root-caused in §4. A Phase-35 test instance was left running
  (loopback only); see §4 for the permanent-fix command.

## 4. Serena transport investigation — ROOT CAUSE FOUND (fix documented, not applied to config)

Evidence chain:

1. ZCode config: `serena` = `{type: http, url: http://127.0.0.1:9121/mcp,
   isolation: workspace}` — **no command**, so ZCode cannot spawn the server.
2. At session start: no serena process, nothing listening on 9121
   (connection refused); ZCode log 2026-12-12T00:51Z: *"Version negotiation
   probe failed: fetch failed"* → `ERA_NEGOTIATION_FAILED`.
3. Serena docs (Context7 `/oraios/serena`, 020_running.md): *"you control the
   server lifecycle yourself"* in streamable-HTTP mode; the ZCode client
   doc assumes the server is **already running** on port 9121.
4. Verification: starting `serena start-mcp-server --transport
   streamable-http --host 127.0.0.1 --port 9121` → HTTP `initialize`
   succeeds (Serena 2.1.0, protocol 2024-11-05, session established).
   With `--context zcode --agent-interface tools` it exposes 21 tools
   incl. `find_symbol`/`get_symbols_overview`, which were used for §9/§11.

**Fix (for owner approval; no config was changed):** run permanently:

```
serena start-mcp-server --transport streamable-http --host 127.0.0.1 --port 9121 --context zcode --agent-interface tools
```

then ZCode reconnects at next task start. (Alternative: switch the ZCode
entry to stdio command mode.) A Phase-35 instance with exactly these
arguments was left running on loopback (PID recorded in session; stop with
`taskkill /IM serena.exe /F`). All Serena memories/indexes/caches/config
preserved; nothing reinstalled. This issue did not block BMD testing.

## 5. Online installer — BLOCKED (no disposable Windows); substitutes PASS

Real execution of `BraveMusicDownloader-Setup.exe` needs a clean Windows
system (§5): **not available** — Hyper-V feature/cmdlets absent, `hvhost`
stopped, `WindowsSandbox.exe` absent, Docker absent, WSL has no distros.
Host execution would be a production install on the everyday environment
(existing install present) — prohibited.

Executed substitutes this phase:

- `Setup.exe //SELFTEST` — **PASS** (0.07 s): embedded `Setup.ps1` +
  `Application.zip` SHA-256 verified.
- Installer logic via Python suite temp-root installs (590-test run, §15):
  dependency detection/download (loopback fixture server with real
  Range-resume + SHA-256 discard-on-mismatch), FFmpeg install,
  license/README placement from the pinned lock, native-host registration
  (fake-registry layout), interrupted-install recovery, power-loss-at-any-
  point recovery, crash-after-commit roll-forward.
- NOT TESTED (needs VM): real-network download, real HKCU registration,
  Start-Menu/desktop shortcuts, permissions on a clean profile, GUI flow.

## 6. Offline installer — BLOCKED (same infrastructure); substitutes PASS

- `BraveMusicDownloader-Setup-offline.exe //SELFTEST` — **PASS** (0.68 s):
  all 7 pinned payloads SHA-256-verified (python, yt-dlp, deno, ffmpeg,
  numpy, Setup.ps1, Application.zip).
- Suite temp-root installs from bundled components pass; interrupted
  download/install recovery tests pass.
- NOT TESTED (needs VM): no-network end-to-end install, missing-dependency
  behavior on a real clean system, recovery from interrupted real install.

## 7. Upgrade testing — BLOCKED for real binaries; suite-level PASS

- Previous-version (2.7.0) installers are not present locally (old release
  files were cleaned; only 2.7.1 `../../../evaluations/release/dist-rc/` exists). A real 2.7.0→2.7.1
  upgrade additionally needs the VM of §5. Per instructions, this is
  documented as a limitation — no result invented.
- Suite-level (executed, passing): `test_upgrade_replaces_old_app_and_keeps_user_data`,
  legacy-extension-name (pre-2.3) upgrade, upgrade surviving a respawning
  helper during swap, component reuse ("Reusing ffmpeg from the previous
  install… Updated 9.9.9 -> 2.7.1" observed in this run's log), and
  `DowngradeRefused` protection.

## 8. Brave extension E2E — PASS (extension side); native-host link BLOCKED

Executed this phase in **real Brave** (`Program Files\brave.exe`), headless,
disposable profile in `%TEMP%`, loading the release extension ZIP extracted
to a temp copy (evidence: `../../../evaluations/release/phase35-evidence/popup-brave-isolated.png`):

1. Extension loads from release ZIP (19 files) — PASS
2. MV3 service worker registers — PASS
3. Popup renders with all controls — PASS
4. **Browser preview disabled by default** (`browserPreview` unchecked) — PASS
5. Host-unavailable error state is graceful and explicit ("Could not connect
   to Brave Music Downloader", Queue disabled with hint) — PASS

Deviation (deliberate, safety): the temp copy's manifest `key` was stripped
so its ID cannot match the owner's registered native host — preventing any
connection to the owner's real helper from the test profile. Consequently
the matching-ID native-host chain (§7 steps 9–15: connect, reconnect,
restart recovery) is **BLOCKED** without a VM/temp install; it is covered at
suite level (`native_roundtrip`, `hostcheck`, `test_launcher_native` in the
590-test run). Preview *enabled* behavior was not exercised end-to-end
(needs a working host + media page); suite browser tests cover preview
logic with `BMD_TEST_BROWSER=1` (passed in §15 run).

## 9. Native Messaging E2E — BLOCKED (see §8); protocol review PASS

- `native_host.py`: length-prefixed packets, 1 MiB `MAX_MESSAGE` cap,
  strict dict params, method dispatch (`health` advertises version/features),
  singleton lock. Installer verifies the host manifest's `allowed_origins`
  contains exactly `chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/`
  (installer_core.py:1011/1168/1581/1743). Registration targets HKCU
  Chrome + Brave `NativeMessagingHosts` keys (installer_core.py:66-67).
- Live matching-ID round-trip: BLOCKED pending VM (§17).

## 10. Download reliability — PASS (suite-executed)

Within the 590-test run (all passing), incl.: atomic 24-bit WAV creation
(`test_full_job_creates_valid_24bit_wav_atomically`), resume via Range with
partial-file reuse, cancel kills process leaving no children/temp files,
killed encode leaves no WAV and retry completes, duplicate/state rules,
non-ASCII paths. Completion atomicity: `bmdfs.commit_new_file` (Serena
body) — hard-link commit that **never overwrites** an existing destination;
downloads are hash/record-finalized before success is reported.
No copyrighted material downloaded; suite fixtures use synthetic media.
Live-network download reliability (real platform, throttling, mid-download
network loss): NOT TESTED (needs VM + network scenario; §17).

## 11. Database and user data safety — PASS

- `store.py` (Serena + source): WAL + `synchronous=FULL`, `busy_timeout`,
  `BEGIN IMMEDIATE` migrations with pre-2.3 backup, newer-schema refusal,
  `recover_interrupted` requeues `running` jobs on open, history cap 5000,
  `info()` exposes integrity (`quick_check`) — live bench: `integrity ok`.
- Temp-DB bench (§14): enqueue 1000 jobs 15.5 ms; page(50) 0.30 ms avg.
- Cleanup boundaries: `bmdfs.require_within` containment; uninstall pruning
  excludes protected paths (§12). Disposable DBs only were used.

## 12. Uninstall and recovery — BLOCKED for real binary; suite-level PASS

- Suite (passing): default uninstall **keeps music/settings/history,
  removes cache** (`test_installer.py:1022`), interrupted uninstall is
  re-runnable, uninstall finishes an interrupted install first, pre-2.3
  layout uninstall, real-payload install→host→uninstall
  (`test_release.py:239`).
- Deletion boundaries verified in code: `_owned_rel` rejects absolute/
  drive/`..` paths; `_prune_cache_excluding` never enters protected paths
  (music dir/settings/history) and uses `safe_rmtree`/`safe_unlink`
  containment. Dependencies removed only where ownership is recorded.
- Real `Setup.exe` uninstall/reinstall on clean Windows: BLOCKED (§17).

## 13. Security review — PASS (no new findings)

| Area | Evidence | Result |
|---|---|---|
| Installer integrity | `//SELFTEST` both exes; `download_verified`: SHA-256 before `os.replace`, mismatch discards partial, fsync, size caps, incomplete-read detection (installer_core.py:509) | PASS |
| Dependency pinning | `tools.lock.json` pinned versions+hashes; `resolve_expected` refuses unpinned unless explicit `--allow-unverified` (default off) | PASS |
| URL/TLS | `check_url`: HTTPS only (loopback-http carve-out for tests); no unverified SSL contexts anywhere; Setup.ps1 `Get-VerifiedDownload` hash-checks before use | PASS |
| Archive extraction | `safe_extract`: rejects absolute/drive/`..`/symlink members, entry-count and expanded-size caps, `require_within` containment (installer_core.py:644) | PASS |
| Atomic replacement | `download_verified` + `bmdfs.commit_new_file`/`write_json_atomic`; staging-dir swap with rollback (`_replace_dir`, `rollback`, `recover_interrupted`) | PASS |
| Native Messaging origin | `allowed_origins` pinned to the single extension ID; verified at install and diagnose | PASS |
| Extension permissions | MV3; storage/contextMenus/notifications/alarms/nativeMessaging; host_permissions limited to YouTube domains; stable ID via manifest `key` | PASS |
| Secrets in logs | No token/secret logging found in helper/installer; download URLs query-stripped in errors (`_strip_url_queries`) | PASS |
| Phase-27 SSRF fix | `scripts/sigstore_verify.py` https+python.org allowlist; regression test `test_fetch_refuses_non_python_org_and_non_https_urls` (test_release.py:822) — **passed this phase** within 590 | PASS |

No replacement security gate introduced; Mimosa not reinstalled.

## 14. Performance measurements — PARTIAL (VM-bound items NOT MEASURED)

Measured this phase (repeatable, this machine):

| Metric | Result |
|---|---|
| Online `//SELFTEST` | 0.072 s |
| Offline `//SELFTEST` | 0.681 s |
| Store DB init (fresh WAL+migrate) | 7.9 ms |
| Enqueue 1000 jobs | 15.5 ms |
| `page(limit=50)` | 0.30 ms avg (×20) |
| Store reopen (existing schema) | 0.7 ms |
| `store` module import (subprocess wall, median ×3) | 0.055 s |
| Brave cold persistent-profile launch + SW + popup (headless) | 3.2 s total script elapsed |
| Python suite (590 tests) | 295 s |
| JS suite (159 tests) | 40 s |

NOT MEASURED (needs VM/install): real installer duration, native-host
connection latency to a live matching-ID host, idle RSS/CPU of the installed
helper (spawning the repo host outside the suite sandbox would touch real
user-data paths), download throughput. No bottlenecks observed in measured
paths; no optimizations attempted.

## 15. Tests executed vs inherited

**Executed in Phase 35 (independent):**

- Python: `python -m unittest discover -s tests` (`BMD_TEST_BROWSER=1`,
  pinned venv: Python 3.12.16, numpy 2.5.5, Playwright) —
  **Ran 590 tests in 295.4 s, OK (skipped=14)**. Log:
  `../../../evaluations/release/phase35-evidence/python-suite.log`. (+1 vs Phase-25 baseline = Phase-27
  SSRF regression test.)
- JavaScript: `node --test "tests/js/*.test.js"` (portable Node 24.24.0 in
  %TEMP%) — **159/159 pass**, 40 s.
- Extension static gate: within `test_release.py` (part of the 590) — pass.
- Installer `//SELFTEST`: online PASS, offline PASS.
- Real-Brave isolated-profile extension test (§8): PASS (extension side).
- Temp-DB performance/safety bench (§11/§14): PASS.

**Inherited (not re-executed):** Phase 25 clean-profile Brave checks beyond
§8 scope, rebuild byte-identity (artifacts unchanged since; hashes match),
SELFTEST history. **Skipped:** the standing 14 conditional Python skips.
**Blocked:** §5/§6/§7-native/§10 real-binary items (no VM).

## 16. Environmental limitations

- No Hyper-V / Windows Sandbox / Docker / WSL distro on this machine
  (feature absent, `Get-VM` unavailable, `WindowsSandbox.exe` absent);
  enabling requires admin + component install + likely reboot — outside
  Phase-35 authorization scope to perform unprompted.
- Previous-version installers (2.7.0) not present locally.
- Real-network long-haul download scenarios not exercised.
- Serena in-harness tools unavailable until the §4 server is reconnected
  by a new ZCode task (server side verified working; symbol queries were
  issued over direct HTTP MCP instead).

## 17. Remaining release blockers (prioritized)

1. **Provision a disposable Windows environment** (owner action: enable
   Windows Sandbox, or a Hyper-V VM; admin + reboot expected). This unblocks
   every item below.
2. **§5 clean installs in the VM:** online installer (real network:
   download, checksum verify, FFmpeg + license/README placement, shortcuts,
   Start Menu, HKCU native-host registration, diagnostics) and offline
   installer (network disabled; interrupted-install recovery).
3. **§6 upgrade:** install 2.7.0 (from the GitHub v2.7.0 release assets,
   fetched inside the VM), seed settings/history/library, upgrade to 2.7.1;
   verify preservation + interrupted-upgrade recovery.
4. **§7/§9 full native E2E in the VM** with the matching extension ID:
   popup↔host↔helper chain, preview enable path, reconnect and
   browser/app restart recovery.
5. **§10 real uninstall/reinstall cycle in the VM** incl. repeated and
   interrupted uninstall.
6. (Optional, unrelated to release) Start the Serena HTTP server per §4 so
   in-harness symbol tools work in future tasks.
7. Only after 2–5 pass: owner-authorized tag `v2.7.1`, push, GitHub release
   with `../../../evaluations/release/dist-rc/` attachments. (CI will then run on the pushed commit;
   currently remote `main` is `9416491…`.)

Standing non-blocking caveats (unchanged): artifacts unsigned; accuracy not
human-validated (0 labels); Firefox/Safari parity open.

## 18. Evidence references

- `../../../evaluations/release/phase35-evidence/python-suite.log` — full 590-test run.
- `../../../evaluations/release/phase35-evidence/popup-brave-isolated.png` — real-Brave
  isolated-profile popup (preview unchecked; graceful host-unavailable state).
- `../../../evaluations/release/artifact-manifest.json` — expected artifact hashes (§2).
- Phase reports §: PHASE-25 §H/J (FFmpeg, baseline tests), PHASE-27 §3 (SSRF),
  PHASE-34 §§2–6 (Mimosa/MCP/state at commit).
- Serena symbol bodies cited inline (`safe_extract`, `check_url`,
  `download_verified`, `commit_new_file`, `recover_interrupted`, `_owned_rel`,
  `_prune_cache_excluding`) retrieved via direct MCP over HTTP this phase.
- Temp artifacts (not persisted in repo): portable Node 24.24.0 extraction,
  Brave E2E script/screenshot source, DB bench dir — all under `%TEMP%`.

### Category status summary

| Category | Status |
|---|---|
| Repo & artifact integrity (§3) | PASS |
| MCP health (§4) | PASS* (Serena transport caveat documented+fix verified) |
| Online installer (§5) | BLOCKED (no VM); substitutes PASS |
| Offline installer (§6/§5) | BLOCKED (no VM); substitutes PASS |
| Upgrade (§6) | BLOCKED (no VM / no old binaries); suite PASS |
| Brave extension E2E (§8) | PASS (extension side); native link BLOCKED |
| Native Messaging E2E (§9) | BLOCKED (matching-ID needs VM install) |
| Download reliability (§10) | PASS (suite + atomicity code) |
| Database & user-data safety (§11) | PASS |
| Uninstall & recovery (§12) | BLOCKED (real binary); suite PASS |
| Security review (§13) | PASS, no new findings |
| Performance (§14) | PARTIAL — measured items PASS; VM-bound NOT MEASURED |
| Test suites (§15) | PASS (590 OK / 159 JS, executed) |

**Final verdict: D. BLOCKED** — no defects found; release approval should
wait for the §17 VM-based installation gates. The release decision remains
the owner's.
