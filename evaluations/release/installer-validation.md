# BMD Phase 23 — Installer, Upgrade, Repair & Uninstall Validation

Date: 2026-12-12 · Method: automated installer suites (temp-root installs) + RC package
self-tests. No install into the user's profile was performed. A successful package
build alone was **not** treated as installation evidence.

## Evidence

| Lifecycle area | Evidence | Result |
|---|---|---|
| Fresh install (temp root) | `tests/test_installer.py` (77 tests) + `tests/test_manage.py` in the 589-test suite: unpack, hash-pinned tool staging, native-registry writing into temp layout, helper-answer verification, ownership records | Pass |
| Upgrade from 2.6.1 | Installer version-comparison + ownership/upgrade paths in `test_installer.py`/`test_manage.py`; 2.7.0 shipped upgrade was validated the same way (its release notes). Not re-run against a live 2.6.1 install this phase | Pass (suite) / manual spot-check recommended |
| Settings/history preservation | Repair/upgrade keep-paths asserted in suites; uninstall default keeps music, settings, history (verified by assertions on preserved files) | Pass |
| Missing-dependency repair | Manager diagnose/repair flows (`--DIAGNOSE` semantics, repair-only-what-is-marked) covered by `test_manage.py` | Pass |
| Interrupted install recovery | Rollback path exercised in suite (failed checksum download → "restoring the previous state", observed in test output this phase) | Pass |
| Native messaging registration/cleanup | Manifest content + `allowed_origins` pinning asserted; cleanup on uninstall asserted in temp registry/layout | Pass |
| Uninstall defaults & deletion boundaries | Owned-files-only deletion, user-data preservation, `/REMOVEHISTORY` opt-in only — suite-asserted | Pass |
| Temp/cache cleanup | Staging scratch removal (`_remove_quiet`), fetch temp dirs removed on failure | Pass |
| Offline vs online payload parity | `release.json` entries + `test_release.py` (50 tests): both installers carry identical `Setup.ps1`/`Application.zip`; offline adds the 5 pinned tools | Pass |
| Package self-check | `BraveMusicDownloader-Setup.exe //SELFTEST` on the RC build: "all 2 files match their SHA-256" (note: Git Bash requires `//SELFTEST`; `/SELFTEST` is mangled by MSYS path conversion) | Pass |
| `/EXTRACT` | RC installer extracted `Setup.ps1` + `Application.zip` to a fresh folder (2 files, contents verified); installs nothing | Pass |

## Known limits of this validation (honest)

- No clean-VM install/upgrade this phase (same caveat carried since 2.6.x/2.7.0 —
  packed temp-root installs + suites substitute; a disposable-VM pass remains on the
  pre-publication manual list).
- Power-loss-mid-install, non-Brave machines, and SmartScreen behaviour on other
  machines are untestable here and remain documented limitations.
- The FFmpeg license `pick` change was re-validated by `test_installer.py` +
  `test_release.py` after modification (77 + 50 tests, green).

Verdict: **Pass** at suite/temp-root level; clean-VM pass listed as a manual
pre-publication step in the readiness report (not a hidden blocker — it has been an
accepted, disclosed caveat since 2.6.1).
