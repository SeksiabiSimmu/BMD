# BMD Phase 3 — Security Assurance, Runtime Resilience & Failure-Recovery Engineering

Date: 2026-12-12. Tree: `main` @ `c985435` + uncommitted Phase 2 + Phase 3 work.
**No commits, tags, pushes or publication. Published v2.7.1 and repo `dist/`
untouched. BMD was not installed anywhere; no Sandbox/Hyper-V changes.**
Classifications: PASS (directly verified) · PARTIAL (limited conditions) ·
FAIL (reproducible defect — none left open unfixed, see §4/§5) · BLOCKED
(infrastructure/approval) · UNKNOWN (insufficient evidence).

## 1. Executive summary

Three independent read-only audits (runtime trust boundaries, reliability/
recovery, failure-injection inventory) plus live experiments found the runtime
fundamentally sound — no remotely triggerable Critical/High issue exists — and
**two HIGH demonstrated defects**, both fixed with failing-first regression
tests:

1. **Cancel-while-queued wedge (HIGH, was CONFIRMED-BY-CODE):** a stale
   in-memory cancel event poisoned every later retry of that job into a
   permanent `running` state, blocking deduplication and the history cap.
   Fixed at three layers (DB-authoritative entry check in `process_job`,
   `clear_cancel` on retry dispatch, `running`→`queued` rescue in `finally`).
2. **Corrupt queue DB = permanently dead helper (HIGH):** any unreadable
   database killed host startup forever with no recovery path. Fixed with
   quarantine-and-rebuild (bytes preserved, never deleted), a fail-closed
   migration-backup refusal, corrupt-row placeholders, and harsher
   classification later found by review (page-level corruption).

Plus Medium fixes: NM broken-pipe/recursion crashes, cached-download
size-only trust → SHA-256 markers, two-source cache deadlock → self-heal,
crash-between-commit duplicate → committed-path recovery, invisible analysis
failures → `analysis_error` job field, hash mismatch ignored by
`requirements_ok` → surfaced, runtime tool hash verification (existence-only
→ recorded-hash fail-closed with TTL cache), installer post-commit registry
inconsistency, InstallLock empty-window steal race, journal tamper surface
(key allowlist + value/shape validation), 429 rate-limit handling in the
installer downloader, temp-output symlink planting, PYTHON* environment
injection (helper + launcher scrubbed), deterministic encode/FS-deletion
routing through `bmdfs`.

Independent security re-review: **CONDITIONAL PASS** — no new Critical/High;
its one Medium (page-corruption classification) and eight LOWs were then
fixed in-diff and re-tested (§15). Final validation: **Python discover 690
tests OK (skipped=3, strict), JS 181/181, browser 18/18 in Chromium and in
real Brave (incl. a real browser-restart recovery test), Ruff clean, gitleaks
clean, diagnostic builds ×2 byte-identical.**

Not claimed: clean-VM validation (still BLOCKED, §17), forced SW termination
via CDP (not achieved; idle-survival + restart recovery verified instead),
installer/long-install races beyond the fixed windows (residuals in §18).

## 2. Verified starting baseline

Re-verified at Phase 3 start and unchanged since Phase 2 close:
`main` @ `c98543593330ee6c10c07af0f5d873c685034cc9`, `VERSION` 2.7.1 in HEAD /
2.7.2 in the Phase 2 working tree, **50 modified + 6 untracked, 0 staged**,
published v2.7.1 artifacts hash-identical (`93d4fb55…`/`633bfbf1…` rechecked at
both ends). Phase 2 report and Phase 35 plan read in full. Environment:
Serena MCP still unavailable (no semantic-analysis evidence claimed);
GitHub MCP verified in Phase 2; test execution used the Phase 2 temp
environment (venv Python 3.12.10 + `requirements-dev.txt`, hash-verified
ffmpeg/zig, Playwright Chromium + real Brave) — disposable fixtures only,
real user DB/profile/music never touched. Delegated disjoint scopes:
security-auditor (trust boundaries), general-purpose (reliability audit),
Explore (failure-injection inventory), debugger/researcher roles were
embedded in the audit prompts; final independent review by security-auditor
again (not the implementer).

## 3. Architecture and trust-boundary assessment

Chain: Brave/Chrome extension (popup/dashboard/content) → MV3 service worker
(sole native caller, sender-checked) → Native Messaging (framed JSON over
stdio, browser-enforced pinned extension ID `lliokngbogdlnnjffdfgdjabpmjpobab`)
→ C# `NativeLauncher` (byte pipe forwarder, Job Object `KILL_ON_JOB_CLOSE`,
x64 layout — matches the documented 64-bit-only support) → `native_host.py`
(schema-validated dispatch, singleton lock, worker/watchdog/maintenance
threads) → `helper.py` (single worker; yt-dlp → decode/analyse → encode →
atomic `bmdfs.commit_new_file` → `store.commit_done`) → SQLite
(WAL + synchronous=FULL). Installer: C setup launcher (self-hash container) →
`Setup.ps1` → `installer_core.py` (staged transactional install, journal,
ownership manifest). Trust boundaries are exactly as Phase 2 mapped them;
the effective local boundary is the Windows user session (any same-user
process can speak framed JSON to the launcher — inherent to Native Messaging,
now documented in the audit and `SECURITY.md`'s model).

## 4. Security findings (all dispositioned)

No Critical/High in the Phase 3 audit or re-review. Fixed with tests:
nested-JSON `RecursionError` host crash; broken-pipe host death on reply
(all three write sites); runtime tool execution without integrity check →
recorded-hash verification (TTL-cached, fail-closed, stat-failure closes);
`PYTHONPATH`/`PYTHONHOME`/etc. inheritance into embedded Python (scrubbed in
helper `tool_env()` and in the C# launcher); environment-first `taskkill`
resolution → literal `C:\Windows` first with existence check; predictable
`.processing-*` temp names followable via planted link → O_EXCL claim +
link refusal; `.id3tmp` same issue → claim + refusal; `_HttpsOnly` accepted
port 80 on HTTPS → rejected (archive http→https upgrade retained); installer
journal trusted for arbitrary registry values → key allowlist + value shape
(manifest filename) + directory shape (`app.old-*/app.staging-*`, never the
live app) validation; `InstallLock` empty-window steal + unconditional
unlink-on-exit → fresh-empty refusal + owner-checked release; corrupt-DB
classification missing page corruption (review M1) → all-rows quick_check.
Verified sound (no change): extension-ID chain end-to-end, SW sender checks,
URL canonical-rebuild, argv-only subprocesses (no `shell=True` anywhere),
redirect gating, Lucene escaping, parameterized SQL, `bmdfs` deletion
boundaries, junction-safe commits, PO1.2-era pinning; PowerShell nested
junction deletion probed live — victim survives (safe by runtime proof).
Residual LOWs accepted/documented: hash-cache TTL window (§18), append-only
`tool_env` PATH tail, same-user tamper of install tree/jobs (window of trust
is the user session), cover-art magic-byte acceptance (parser surface is
inherent to ffmpeg/yt-dlp by design).

## 5. Runtime resilience findings

Two HIGHs fixed (above). Mediums fixed: crash between file-commit and
`commit_done` duplicated the output → `committed_path` recorded under lock
immediately after the atomic commit + `_finish_recovered_commit` (OUTPUT-
contained, size+magic+ffprobe-validated) completes bookkeeping on retry
without re-encoding; size-only cache trust → SHA-256 marker (legacy markers
rebuild once); two-source cache deadlock → ambiguous sources purged and
re-downloaded within the retry budget; analysis failure invisibility →
`analysis_error` on the job; hash mismatch invisible to `requirements_ok` →
integrity issue + `requirements_ok=false` (and `tool()` now refuses the
mismatched binary outright, with diagnostics surfacing it as integrity
failure rather than "missing"); disk-full/permission classification →
preflight retained + ENOSPC-classified permanent via existing hints at
attempt 2 (documented behavior pinned, see §7); watchdog blind to
pure-Python wedges → stuck-worker ERROR log (thread-kill would be unsafe;
restart+recovery is the cure); migration proceeding without verified backup
→ refusal (DB untouched, retryable). Concurrency: single worker +
store-lock serialization proved sound; concurrent same-title jobs pinned
(distinct files, both indexed); cancel-during-finalize pinned
(canceled wins, file intact, retry finishes the same file once).

## 6. Native Messaging findings

Live abuse probes (real subprocess, temp roots): valid health, malformed
JSON, oversized prefix, partial frame+EOF, params as list/string, unknown
method, string id, missing method, top-level list, invalid UTF-8, pipelined
frames — every case answered with the correct error frame or a clean
session end, **no hangs, exit 0 on EOF**, oversized prefix ends the session
(by design, browser redials). Code fixes added: `RecursionError` and
broken-pipe paths (above). Host-kill E2E (new test): real host process
hard-killed mid-download via the process tree; restarted host recovers the
job from SQLite (`recover_interrupted`) and completes it exactly once.
Residuals: dispatch is single-threaded, so a 120 s preview or deep
diagnostics delays reading a cancel frame (worker still checks DB state at
stage boundaries; architecture change deferred to Phase 4 §20);
malformed-ID replies use `id:null` (SW ignores them; shipped SW always
sends valid ids); Job Object assignment-after-spawn sub-ms window
(accepted, x64-only support matches the 144-byte layout).

## 7. Download recovery findings

Failure matrix now executed (fake yt-dlp modes + loopback installer server):
http_403/429/500 → transient, 3 attempts, clear error, **no output file**;
http_404 → permanent, 1 attempt (new `http error 404` hint);
disconnect → only `.part` remains in the per-job cache (resumable, never
mistaken for complete); part_then_ok resume (pre-existing) unchanged;
destination-exists → never overwritten (`(2)` naming, sequential + raced
link attempts covered by existing tests); cancel mid-download kills the
process tree and now **keeps the cache** so retry resumes (module contract
restored; sweep reaps by age). Installer downloads: 429 now retries within
the existing bounded budget (sequence-server tests), persistent 429 fails
after 3 attempts, hash verification still gates promotion; range-resume on
drop (pre-existing) unchanged. ENOSPC mid-encode: ffmpeg failure is
transient on attempt 1 and permanent on attempt 2 via the space preflight
(existing behavior pinned by test; temp outputs cleaned by `finally` +
sweep ≥1 h). Claim discipline: resume is yt-dlp `--continue` into the
per-job cache dir with a hash-verified completion marker — nothing stronger
is claimed.

## 8. Audio pipeline findings

Adverse-input coverage verified/extended: garbage/truncated/silent/short
fixtures (pre-existing) degrade to no-tags, never fake success; **new**:
analysis exceptions now record `analysis_error` on the job (distinguishes
"no tempo found" from "decoder broken"); decode/probe failures degrade
per-field (pre-existing, pinned); FFmpeg encode failure leaves no completed
file (killed-encode test pre-existing + temp-claim hardening §4); WAV embed
failure keeps audio + `metadata_error` (pre-existing) and its temp is now
claim-protected and boundary-unlinked; `find_existing` size-only trust
mitigated at the done-from-existing boundary by magic + ffprobe duration
(`_mark_done_existing` returns False → forgotten + real download; library
scan semantics preserved). Known unchanged limits: ≥0.5 s output required
(legit <0.5 s clips fail as empty), single-pass loudnorm fallback message,
no accuracy claims (0 human labels; parity ≠ accuracy — unchanged).

## 9. SQLite integrity results

Disposable-fixture results (new tests): garbage DB → quarantined (bytes
preserved incl. WAL sidecars) + fresh DB opens empty; **page-level
corruption** (interior bytes flipped, valid header) → quarantined too
(review M1 fix, all-rows quick_check); mixed good/bad rows → corrupt rows
become visible `error` placeholders in `page()`/`get()`, `next_queued()`
skips-and-persists them without blocking the queue, `recover_interrupted`
same; kill mid-v0-migration (mocked power loss) → rollback, `user_version`
still 0, rows intact, next open migrates cleanly; migration without
verifiable backup → refuses before touching data (connection closed);
newer-schema refusal now also closes the connection (no leaked lock).
Pre-existing verified: WAL + FULL + busy_timeout, transactional migration
with verified atomic backup, `commit_done` single-transaction index+done,
dedup, recovery requeue. Residual: quarantine leaves `.corrupt-*` copies in
the data dir indefinitely (same ACLs; surfacing in Diagnostics UI is a
Phase 4 nicety); single-row payload corruption from external tamper is
placeholdered, original bytes lost only if the row is rewritten by an update.

## 10. Concurrency findings

Proved: concurrent-mutation invariants (pre-existing 4-thread test),
same-title two-video downloads (new), cancel-during-finalize consistency
(new), host-kill/restart exactly-once completion (new, real subprocess),
singleton lock + installer-busy interplay (window widened 30 min → 4 h with
dead-pid immediate-clear preserved; existing tests updated deliberately).
Fixed race: InstallLock empty-window steal. Accepted residuals: dispatch
head-of-line blocking (§6), PID-reuse false-busy bounded at 4 h, watchdog
cannot kill a wedged Python thread (now logged; restart is the cure),
cancel-event map bounded by history size (now cleared on retry/entry).

## 11. Installer recovery results

Existing stage-hook matrix (6 stages × InstallError + SimulatedCrash +
commit-point roll-forward) still green. New: post-commit cleanup failure no
longer reverts the registry under the new app (committed journals
finish-forward; test pins registry + cleanup); tampered journals refused on
keys, values, shapes and non-dict entries (tests); lock takeover/exit
ownership (tests); live-setup busy window (test). Rollback remains
re-runnable by journal design; failed installs leave no misleading
registrations (pre-existing tests). No real-binary install/uninstall was
performed (production prohibition) — temp-root evidence only, as before.

## 12. Dependency failure results

Missing tool → permanent `MissingTool` at attempt 1 (pre-existing, pinned).
Hash-mismatched app tool → **refused at runtime** (new), diagnostics shows
integrity failure + `requirements_ok=false` (new). Recorded `--reuse-system`
path shape-validated (absolute local `<name>.exe`; relative/UNC/wrong-name/
script paths → `MissingTool`, new tests). Corrupted archives/downloads fail
hash checks pre-promotion (pre-existing + 429 sequencing new). Repair never
deletes a working binary before its replacement verifies (staging model,
pre-existing). `python`/`native_host.py` hash verification at launch remains
the C# launcher residual (same-user boundary; documented §18).

## 13. Browser lifecycle results

Real-Brave spike (temp profile): SW registers under the pinned ID; RPCs
answered (graceful helper-unavailable errors, machine has no installed
helper); SW **survived 45 s idle** with a worker present throughout
(keepalive design works as intended — idle termination did not occur);
full browser shutdown + relaunch on the same profile → SW re-registers and
RPCs answered again. Permanent regression test added
(`test_zzzz_browser_restart_recovers_service_worker`, sorts last in its
class) and passing in Chromium (18/18) and Brave (18/18 with restart).
Forced termination via CDP (`ServiceWorker.stopAllWorkers`) was attempted
and **not achieved** through Playwright's CDP surface in this session —
reported honestly as unproven mechanics, not substituted with fake-timer
claims: fake-timer unit tests (pre-existing) still pin keepalive
arm/clear, reconnect/backoff, ambiguous-outcome semantics. In-flight job
state lives in SQLite/host, not SW memory (verified by host-kill E2E).

## 14. Performance and resource results

`scripts/perf_baseline.py` (scratch dirs, pinned ffmpeg), two runs vs
Phase 6 baselines (same machine): spawn→health 389/330 ms (baseline 109;
gross threshold 2000 — elevated environment-wide today: `import helper`
measured 160–300 ms on three interpreters vs 101 ms Phase 6, ffmpeg timings
elevated ~1.8×; no code-attributable regression identified, no optimization
made per profile-first discipline); store page 0.89/0.77 ms (≤50),
update 0.89/1.11 ms (≤25); idle CPU 0.0% of one core (5 s sample, no busy
loop); diagnose/hostcheck 3/1 ms. No leaks/growth observed: queues are
capped (MAX_HISTORY + manual clear), logs rotate (3×512 KB), caches sweep
by age, process trees killed on cancel (pinned by tests).

## 15. Independent security review

Security-auditor re-review of the full Phase 3 diff: **CONDITIONAL PASS** —
no new Critical/High; one Medium (M1 page-corruption classification) and
eight LOWs (L1 hash-cache TTL spoof, L2 journal values/shapes, L3 quarantine
split-rename, L4 `.id3tmp` claim, L5 recovered-commit probe parity, L6
recursion in local parsers, L7 BadMessage pipe write, L8 lock unlink race).
**All eight LOWs and the Medium were fixed in-diff after the review with
regression tests** (§4/§9/§11/§12); the one judgment call reversed on
evidence was journal previous-value validation (install-root containment →
manifest-filename invariant, preserving legacy outside-root registrations
per the pre-existing exact-restore test). Verdicts per area in the review:
test-hook safety PASS (allow_shims default-off, unreachable via dispatch;
sitecustomize confined to one test's subprocess env; tests never ship),
429 boundedness PASS, O_EXCL claim PASS, env scrubbing PASS (both sides),
quarantine otherwise PASS, committed-path validation PASS (now ffprobe-
parity), no gate bypasses found. Residuals accepted in §18.

## 16. Tests executed and results

| Suite | Result |
|---|---|
| Python discover (strict, Chromium) | **690 ran, OK, skipped=3** (Wine class needs Wine; browser helper-state case) |
| JavaScript `node --test "tests/js/*.test.js"` | **181/181 pass** |
| Browser vs real Brave | **18/18 OK** (incl. restart recovery) |
| Ruff 0.17.7 | clean |
| Gitleaks 8.30.1 | tree clean (history clean in Phase 2; tree re-scanned) |
| Release gates `--gate-only --require-pinned` | PASS at 2.7.2 |
| `release_gate.py` on final artifacts | 7 PASS, git-state FAIL (uncommitted by authorization), signing WARN |
| Diagnostic builds ×2 (final tree) | **byte-identical**: Setup 352,550 B `2cef8254…`, extension zip `c9dd467b…` (20 files), payload 37 files/585,474 raw |
| NM framing probes (throwaway script) | 12/12 cases correct (clean errors/exits) |
| SW lifecycle spike (temp Brave profile) | idle survival + restart recovery observed; CDP forced-stop not achieved |

New Phase 3 tests: 35 in `ResilienceTests`, 8 installer (429×2, lock race×2,
recovery×4 incl. long-running-lock ×1 — counted in class totals), 1 browser
restart, plus updates to 4 pre-existing tests whose contracts changed
deliberately (cancel-before-register, cancel-cache retention, encode-marker
fixture, abandoned-lock horizon, rollback seed path). Simulated vs real:
host-kill and browser-restart are real process/browser lifecycles; most
failure injection is fixture-simulated (fake yt-dlp modes, loopback server,
mocked crashes) and each asserts its terminal state — no simulated result is
claimed as clean-VM proof.

## 17. Changes made and affected files

Production: `store.py`, `helper.py`, `native_host.py`, `music_metadata.py`,
`audio_core.py`, `installer_core.py`, `NativeLauncher.cs`. Tests/support:
`test_app.py`, `test_installer.py`, `test_browser.py`, `support.py`,
`installer_support.py`. Docs: this report, Phase 35 plan hash refresh,
README size (344 KB). No version change (still 2.7.2 candidate). Payload
budget re-frozen twice with recorded reasons (585,474 raw / 73,767 zip).

## 18. Remaining risks

Same-user tamper of the install tree remains the outer boundary: tool-hash
cache TTL window (30 s, then re-verified), hash-then-exec swap race,
`host-paths.txt`/launcher python unverified, journal shape checks assume
same-user attacker (defense-in-depth, not a privilege boundary).
Dispatch head-of-line blocking (cancel delayed by ≤120 s preview/deep
diagnostics) — architectural, deferred. PID-reuse false-busy bounded at 4 h.
Quarantined DB copies accumulate silently (consider Diagnostics surfacing).
Corrupt-payload placeholders lose the original row bytes when persisted.
CDP forced SW termination unproven (idle+restart paths verified instead).
Phase 35 clean-VM matrix still BLOCKED (needs owner-approved disposable
Windows; plan updated with final diagnostic hashes). Installer unsigned;
FFmpeg legal confirmation still reserved to maintainer/legal (Phase 2 §6).

## 19. Blocked investigations

Clean-VM/real-install validation (no disposable Windows; approval needed);
CDP `ServiceWorker.stopAllWorkers` through Playwright (API surface did not
expose a working attach/stop path in the timebox — manual procedure is in
the Phase 35 plan); GitHub CI rerun (needs push — unauthorized); Serena
semantic analysis (MCP still disconnected).

## 20. Recommended Phase 4 scope

1. Owner commits Phase 2+3; clean-tree CI (all tiers + security) green;
   tag/publish 2.7.2 only on explicit go-ahead, after legal confirmation §6.
2. Execute the Phase 35 plan in an approved disposable Windows environment
   (incl. seeded 2.7.1→2.7.2 upgrade, real Brave E2E, uninstall/reinstall).
3. Dispatch concurrency redesign evaluation (frame-reader thread + bounded
   dispatch queue) to remove head-of-line cancel delay — only with the
   NM test matrix extended first.
4. Surface quarantined-DB state in Diagnostics UI; `--require-hashes` for
   dev deps; real SW forced-termination via DevTools protocol harness.
5. Signing evaluation (certificate) or formal unsigned risk acceptance.

Phase 3 ends with a verified security-and-reliability baseline for Phase 4 —
not a public release, and not a production-readiness declaration.
