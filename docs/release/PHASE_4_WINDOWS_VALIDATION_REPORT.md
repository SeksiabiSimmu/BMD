# BMD Phase 4 — Controlled Windows Validation & Release-Readiness Gate

Date: 2026-12-12. Tree: `main` @ `c985435` + uncommitted Phase 2/3/4 work
(51 modified tracked files, 7→8 untracked incl. this report; see §B).
**No commits, pushes, tags, releases, production installs, or Sandbox/Hyper-V
changes.** Categories: PASS · CONDITIONAL PASS · BLOCKED · FAIL · NOT RUN ·
ACCEPTED RISK. Nothing below claims a test that did not run.

## A. Executive summary

- **Was real Windows validation possible? Partially.** No disposable Windows
  environment exists on this machine (no Sandbox exe, features not queryable
  without elevation, and the operator is non-admin), and the real installer
  cannot be made registry-isolated: its filesystem roots can be redirected by
  env vars, but NM/ARP registration writes the real HKCU hive. Running the
  real `Setup.exe` lifecycle here would therefore touch the owner's profile —
  prohibited. §5.1 clean-install, §5.2 real upgrade, §6 uninstall/reinstall
  with the actual binary remain **BLOCKED** on an approved disposable Windows.
- **What was executed for real:** (1) genuine published 2.7.1 and candidate
  2.7.2 payloads installed/upgraded/uninstalled/reinstalled through the real
  installer *engine* into temp roots (real downloads, real hash verification,
  real launcher compile, FakeRegistry only for the registry backend) with
  seeded-data preservation asserted at every step; (2) the real diagnostic
  `Setup.exe` launcher binary `/SELFTEST` (pass, installs nothing);
  (3) a **real Brave → launcher → host → helper roundtrip** on a temporary,
  self-created then removed HKCU registration with a temp profile: health
  2.7.2, real enqueue, cancel with no orphans, retry completing a **real
  548 MB Big Buck Bunny WAV download** (ffprobe-verified), MusicBrainz-off
  default verified in the persisted payload; (4) full local CI-equivalent
  suites (690 Python OK strict, JS 181/181, Brave browser suite 18/18,
  Ruff/gitleaks-history clean, release gates); (5) two diagnostic builds,
  byte-identical and hash-identical to Phase 3's final builds.
- **Two containment incidents during validation itself** (both found and
  fixed/dispositioned, §D P4-23/P4-24): a PS-harness Start Menu write into
  the real profile (harness now APPDATA-redirected, sentinel-verified), and
  one accidental default-paths host start that wrote a test job row into the
  owner's pre-existing queue DB (row/marker/empty dirs surgically removed;
  pre-existing jobs verified intact; reconcile side-effects dispositioned).
- **Recommendation: READY FOR PHASE 5 WITH CONDITIONS** (reviewer-concurred,
  conditions strengthened in §N). Not a release authorization.

## B. Verified starting state

Branch `main`, HEAD `c98543593330ee6c10c07af0f5d873c685034cc9`, working-tree
`VERSION` 2.7.2, 0 staged, 51 modified tracked, 7 untracked (`.github/
dependabot.yml`, `FFmpeg-SOURCE-OFFER.txt`, `THIRD-PARTY-NOTICES.txt`,
`requirements-dev.txt`, `docs/release/PHASE_2_…`, `PHASE_3_…`,
`PHASE35-…-PLAN.md`) — byte-identical counts to the Phase 3 completion
report. Remote `origin` = SeksiabiSimmu/BMD; tags `v2.5.0…v2.7.1`, none at
HEAD. Repo `dist/` untouched throughout (hashes re-verified at start and end:
Setup `93d4fb55…`, extension `633bfbf1…`). Phase 2/3 reports and the Phase 35
plan were re-read; Phase 35 plan updated only for diagnostic hashes.
Existing Phase 2 diagnostic artifacts in `%TEMP%` were not overwritten
(Phase 4 used fresh `bmd-p4-*` dirs).

## C. Environment inventory

Windows 11 Pro 10.0.26300 x64, 217 GB free, user `Simon`, **not elevated**.
Brave `159.1.101.63` at `C:\Program Files\BraveSoftware\…\brave.exe`.
No Windows Sandbox executable; Sandbox/Hyper-V feature state not queryable
without elevation and not enabled (per instructions). No disposable VM
exists. No production BMD install present (`%LOCALAPPDATA%\BraveMusicDownloader`
absent; production NM keys absent; only `com.bravemusic.downloader.test` and
unrelated hosts registered). Python on PATH is the Store stub; working
interpreters are the Phase 2 temp venv (3.12.10 + `requirements-dev.txt`) and
uv CPython 3.12.16; .NET Framework csc present (launcher builds genuinely);
.NET runtime 10.0.16. Serena MCP still unavailable — no semantic evidence
claimed. GitHub API read-only used for CI status (§J).

## D. Validation matrix

| ID | Item | Env | Result | Evidence |
|---|---|---|---|---|
| P4-01 | Clean online install, real `Setup.exe`, clean Windows | — | **BLOCKED** | No disposable env; installer not registry-isolatable (§E) |
| P4-02 | Engine baseline install, genuine 2.7.1 payload/engine, real downloads | temp root + FakeRegistry | **CONDITIONAL PASS** | Lifecycle log: manifest 2.7.1, files present, hostcheck ok (2.7.1 engine), real pinned downloads hash-verified |
| P4-03 | Upgrade 2.7.1→2.7.2 seeded (music hash, history, library, settings) | temp root | **CONDITIONAL PASS** | All preservation asserts PASS; tools reused unchanged; hostcheck ok |
| P4-04 | NM registration contents (manifest JSON, allowed_origins, launcher path) | temp root + FakeRegistry | **CONDITIONAL PASS** | hostcheck lines all `ok` (both engines); real-HKCU backend unexercised |
| P4-05 | Real Brave NM roundtrip (temp registration, since removed) | Brave 159 temp profile | **PASS** | Health 2.7.2, enqueue→running, cancel (no orphans), retry→done, keys verified removed after |
| P4-06 | Real download completion + output verification | temp app (real pinned tools) | **PASS** | BBB WAV 548,436,760 B, pcm_s24le 48 kHz 6 ch, 634.6 s (ffprobe) |
| P4-07 | MusicBrainz default OFF, fresh profile | temp DB payload | **PASS** | Persisted job payload `musicbrainz: false` |
| P4-08 | Preview (playlist) live | Brave roundtrip | **NOT RUN** | No known-good playlist fixture identified (page scrape found no list id); watch-URL rejection behavior verified instead |
| P4-09 | Uninstall (default preserve) temp-root | temp root | **CONDITIONAL PASS** | App gone, NM keys gone (FakeRegistry), seeded music/hash, DB, settings intact; no failures |
| P4-10 | Reinstall temp-root | temp root | **CONDITIONAL PASS** | Manifest 2.7.2, seeded library/history readable, hostcheck ok |
| P4-11 | Launcher binary `/SELFTEST` | diagnostic exe, temp cwd | **PASS** | Exit 0, both entries hash-match, nothing written |
| P4-12 | Setup.ps1 GUI/Console/Silent real runs, shortcuts, ARP real backend | — | **BLOCKED** | Same isolation boundary as P4-01; covered only by mocked ps harness in suites |
| P4-13 | Audio pipeline adverse cases | local suites | **PASS** | Suites in discover run (Phase 3 tests incl. garbage/truncated/silent) |
| P4-14 | DB corruption/quarantine, cancel wedge, cache integrity (Phase 3 fixes) | disposable fixtures | **PASS** | Targeted suites green within discover |
| P4-15 | Dispatch head-of-line latency | subprocess host, temp app | **ACCEPTED RISK** | Idle cancel 16 ms; cancel behind deep-diagnostics 1,625 ms (≈ its 1,390 ms duration); worst case bounded by 120 s preview timeout host-side / 20 s cancel budget extension-side. Named Phase 5 item (§I) |
| P4-16 | PID-reuse 4 h bound | code + existing tests | **ACCEPTED RISK** | pid_alive + 4 h mtime window; no creation-time/exe identity check; false-busy ≤4 h, dead pids clear immediately |
| P4-17 | Tool hash-cache TTL | code + Phase 3 tests | **ACCEPTED RISK** | 30 s TTL re-verification, keyed incl. expected hash; same-user tamper window documented |
| P4-18 | Local CI-equivalence suites | this host | **PASS** (local only) | §J table |
| P4-19 | GitHub CI on final tree | GitHub | **BLOCKED** | Needs owner push; last run at `c985435` = pre-fix failure (run 48948447982); CodeQL + AI security scan at same sha = success |
| P4-20 | Artifact reproducibility ×2 | temp dirs | **PASS** | Byte-identical; hashes equal Phase 3 final (`2cef8254…`) — payload unchanged since |
| P4-21 | License/notice payload contents | diagnostic exe parse | **PASS** (contents) | 37 entries incl. notices/offer/LICENSE; legal sufficiency **BLOCKED** §M |
| P4-22 | Code signing | — | **BLOCKED** | Unsigned by design, disclosed; decision reserved to owner |
| P4-23 | Test-harness Start Menu containment | this host | **FAIL → fixed** | Pre-fix harness created real shortcuts (reviewer-found); APPDATA redirect added; sentinel re-run: real Start Menu byte-identical before/after (47 entries) |
| P4-24 | Accidental production DB write (roundtrip v1) | owner Roaming DB | **FAIL → remediated** | Test job row + contact marker + 2 empty Music dirs removed; pre-existing 2 jobs intact; library empty = correct post-reconcile state for an empty Music folder; `reconcile-state.json` stamp rewritten by design (left in place). v2 rerun fully isolated via `BMD_*` env |

## E. Installation and upgrade results

The real `Setup.exe` clean-install path was **not** executed (P4-01 BLOCKED):
`Setup.ps1` resolves roots from `%LOCALAPPDATA%`/`%APPDATA%` of the running
user and the engine writes HKCU NM + ARP keys through the real registry
backend; there is no per-process registry isolation short of a disposable
Windows. What ran instead is the next-best genuine evidence: the published
2.7.1 `Application.zip` extracted (read-only container parse) from the
untouched repo `dist/` installer, installed by its own genuine 2.7.1 engine
(`builder=build_launcher_windows`, real csc compile, real pinned downloads
with hash verification), seeded (real ffmpeg-generated WAV hashed, queue job
+ library row, settings marker), upgraded by the candidate 2.7.2
payload+engine (all components reused unchanged; manifest 2.7.2; seeded
music hash identical; history/library/settings intact; hostcheck ok under
the new engine), uninstalled (app removed, registrations removed in
FakeRegistry, seeded music/DB/settings preserved byte-identical), and
reinstalled (healthy hostcheck, seeded data readable). A real finding fell
out of the first attempt: the candidate engine correctly refuses the older
payload shape (`REQUIRED_PAYLOAD` license entries) — harmless in practice
because engine and payload always travel together. The launcher C binary was
exercised only via `/SELFTEST` (P4-11); its install-unpack-launch path,
Setup.ps1's Python bootstrap/guarded download, Brave detection, WPF GUI and
shortcut creation remain unexercised on a real install (P4-12 BLOCKED).

## F. Native Messaging and Brave results

Mock (JS vm) and automated-browser (Playwright Chromium/Brave, temp
profiles) results are in the suites (18/18 both). Real-Brave separated:
registration was a temporary self-made HKCU key pair (Brave+Chrome) pointing
at the temp-root installed manifest, created for the test and **deleted and
verified absent afterwards**; Brave ran with a throwaway profile and the
temp-app extension. Health returned version **2.7.2** over the real
launcher→host path; enqueue of a real YouTube track started a real download;
cancel completed with zero orphaned `yt-dlp.exe` and zero orphaned launchers
after browser shutdown; retry then completed the download (P4-06). One
fixture limitation: live playlist *preview* was not run (no verified-good
playlist URL; watch URLs are correctly rejected by the playlist-only API).

## G. Download and audio results

Real download (P4-06): Big Buck Bunny (`aqz-KE-bpKQ`, Blender Foundation) via
the temp-installed pinned yt-dlp/ffmpeg, cancel mid-download (no output
file, no orphans, cache retained), retry to completion inside the bounded
window: one WAV, 548,436,760 bytes, `pcm_s24le`, 48,000 Hz, 6 channels,
634.624 s (ffprobe). Deterministic adverse-audio coverage is suite-level
(Phase 3 §8). No loudness/BPM accuracy claim is made (0 human labels).

## H. Uninstall and reinstall results

Temp-root engine evidence (P4-09/P4-10): uninstall report `failed=[]`; app
folder removed; both NM registrations removed from the (fake) registry;
seeded music byte-identical; `queue.sqlite3` and settings marker preserved;
reinstall reproduced a healthy install with the seeded library entry and job
still readable and hostcheck ok. Real-registry/ARP/shortcut cleanup on a
clean machine remains P4-01/P4-12 BLOCKED. The harness-containment defect
found by the reviewer (real Start Menu writes by `test_setup_ps`, P4-23) is
fixed and sentinel-verified; the three transient shortcuts observed
mid-suite were already gone by report time (a later suite step removed them)
and the harness can no longer create them in the real profile.

## I. Residual risk assessment (Phase 3 residuals re-assessed)

- **Dispatch head-of-line (P4-15):** measured, not theoretical. Idle cancel
  16 ms; cancel queued behind deep diagnostics answered at 1,625 ms (the
  diagnostics itself took 1,390 ms hashing pinned tools). Worst cases by
  code: preview subprocess timeout 120 s; deep diagnostics bounded by
  per-tool probe timeouts (extension budget 45 s, cancel budget 20 s —
  the extension abandons and drops the port first, host notices on write).
  Downloads themselves run on the worker thread and are unaffected; cancel
  *delivery* is what waits. Disposition: ACCEPTED RISK for 2.7.2 with a
  **named Phase 5 item** (threaded dispatch for long methods), per reviewer.
- **PID-reuse bound (P4-16):** `installer_busy` checks pid liveness + lock
  mtime < 4 h; no process-creation-time or executable-identity validation.
  Exposure: a reused pid within 4 h of an abandoned lock makes the helper
  decline to start (browser retries; no data risk). ACCEPTED RISK.
- **Hash-cache TTL (P4-17):** 30 s TTL, keyed by path+size+mtime+expected
  hash, re-verifies after expiry; file swap inside the window needs same-user
  write access (the accepted outer boundary). ACCEPTED RISK.
- All other Phase 3 residuals carry forward unchanged (unsigned installer,
  same-user install-tree tamper, `windows-latest` float, frozen evidence
  harnesses, SW forced-termination mechanics unproven by CDP).

## J. CI and supply-chain status

Local (this host, final tree): Python discover **690 ran OK skipped=3**
strict (Wine class + helper-state browser case), JS **181/181**, browser
**18/18 Chromium and 18/18 Brave**, Ruff clean, gitleaks tree **and**
`git .` history (67 commits) clean, doc-links/import-cycles/extension gates
pass, `release_gate.py` on final artifacts: 7 PASS + git-state FAIL
(uncommitted tree — commits unauthorized) + signing WARN. GitHub (read-only
API): no run exists for the Phase 2/3/4 tree; latest CI run is the pre-fix
48948447982 at `c985435` (standard-tier failure since fixed and locally
reproduced); CodeQL ("Push on main") and AI security scan succeeded at the
same sha. Local ≠ CI: clean `windows-latest` runner, exact-pin downloads,
CodeQL default setup and full-history gitleaks job all remain to be proven
by the owner's push. Owner action: commit this tree, push `main`, watch
fast+standard+full+security to green (full tier runs on push, not PRs).

## K. Artifact reproducibility

Two diagnostic builds from the final tree (`build_release.py
--require-pinned`, temp outputs, Zig 0.14.1): **byte-identical**, and
hash-identical to Phase 3's final builds — payload sources are unchanged
since (post-build edits were tests/docs/root-README only, verified by the
reviewer's own container parse: all 37 entries byte-match the tree).
`BraveMusicDownloader-Setup.exe` 352,550 B sha256 `2cef8254…`,
`BraveMusicDownloader-extension-2.7.2.zip` 73,767 B `c9dd467b…`,
`release.json` records `source_commit=c985435…`, `source_dirty=true`
(honest for an uncommitted tree), `signed:false`, payload_files 37.

## L. Security and independent review

Independent challenge review (security-auditor, read-only, did not implement
Phase 4): claim 3 (reproducibility) **CONFIRMED by direct byte/hash proof**;
claims 1/2/4/5 **OVERSTATED** in scope/framing (corrected above and in the
matrix: engine≠Setup.exe surface, containment extended to reconcile state,
120 s bound needs the extension-timeout interaction, local≠CI equivalence);
claim 6 label defensible only with strengthened conditions (adopted in §N).
Missed risks found by the reviewer and dispositioned: **MR-1** (real Start
Menu writes by the ps harness) — harness APPDATA containment added to both
`Test-Setup.ps1` and `InstallBase`, sentinel-verified byte-identical real
Start Menu across a full suite run; **MR-2** (accidental reconcile) —
dispositioned in P4-24 (jobs intact, library empty consistent with the empty
Music folder, stamp file regenerated by design and left in place);
**MR-3** head-of-line extension-budget interaction (P4-15, named Phase 5
item); **MR-4** stale `dist/` must not be published from (noted §N).
No Critical/High product-code vulnerability was identified by either audit.

## M. Remaining blockers

1. **Clean-VM execution (P4-01/P4-12):** approve + provide a disposable
   Windows environment (snapshot-able VM or Sandbox with network), then run
   the Phase 35 plan verbatim incl. GUI *and* `/S` silent modes, shortcut
   creation/removal, real ARP entry, real HKCU registration assertions.
2. **GitHub CI green on the pushed commit** (owner push; full tier on push
   to main; confirm CodeQL default setup enabled — evidence says it ran).
3. **FFmpeg legal confirmation:** maintainer/legal to confirm the §6(d)
   directions mechanism (or direct §6(b)/bundling) for the Gyan essentials
   build incl. bundled GPL libraries — engineering ships the files; the
   legal conclusion is not ours to assert.
4. **Signing decision:** sign (certificate + signtool step already
   documented) or explicitly accept unsigned + SmartScreen guidance.
5. **MR-2 owner acknowledgment:** accidental-run disposition (P4-24) noted
   for the record; no action needed unless the owner wants the stamp file
   or queue DB restored to a pre-2026-12-12 state (impossible to reconstruct
   byte-exact; shown to be data-equivalent).

## N. Final recommendation

**READY FOR PHASE 5 WITH CONDITIONS** — conditions: (1) clean-VM real-installer
run per §M.1 with GUI+silent, shortcut/ARP/registry assertions; (2) GitHub CI
green on the pushed commit incl. full tier + security tier; (3) MR-1 sentinel
re-verification after any harness change (done for this tree); (4) MR-2
disposition acknowledged; (5) FFmpeg legal confirmation; (6) signing decision
recorded. Phase 5 must not publish from the stale in-repo `dist/` (2.7.1);
publish only from a clean-tree rebuild with regenerated checksums. This
recommendation is not permission to publish or deploy.
