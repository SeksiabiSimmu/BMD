# Brave Music Downloader — Known Issues (2.7.0 RC candidate)

1. **Version identity (publication blocker, user decision):** 2.7.0 is already
   published/tagged. This candidate must ship as a new version (suggested 2.7.1 or
   2.8.0) with version literals updated everywhere the builder checks them
   (`scripts/build_release.py:check_versions`). Internal consistency at 2.7.0 is
   currently perfect — that is precisely why it cannot be re-published as-is.
2. **Unsigned installer:** no code signing; SmartScreen/antivirus variance possible on
   other machines. Disclosed in README and release notes.
3. **BPM/key accuracy not human-validated:** 0 human labels collected (annotation
   workflow dry-runs green; recruitment not started). Synthetic/golden parity is not
   real-world accuracy. **Binary-cap correction changes results:** vs the old
   tail-hearing behaviour, BPM changed 49/200, key 93/200 on the validation corpus.
   Neither span is human-validated; the corrected span is the documented opening.
4. **Browser preview is experimental:** off by default; Chromium evidence only.
   Firefox key-pipeline parity measured for decode only; Safari/WebKit unmeasured.
   Preview values can differ from authoritative Python helper tags (different decode).
5. **Brave+reported no global re-test:** end-to-end native-messaging in the user's
   real Brave profile was not re-run this phase (native host previously removed
   pending authorization). Isolated Brave/Chromium extension tests pass; manual
   procedure in `brave-integration-report.md`.
6. **Clean-VM install/upgrade not re-run** for this candidate (suite + temp-root
   installs substitute; standing caveat since 2.6.1).
7. **CI observations:** Playwright pip-installed unpinned in CI (dev-only); JS CI step
   lists files explicitly rather than globbing `tests/js/*.test.js`.
8. **Minor hardening opportunity:** installer's loopback-HTTP carve-out in
   `check_url` (test servers only; production lock is HTTPS + hash-pinned).
9. **Permissive-tool license texts** (Python PSF, numpy BSD, Deno MIT) are not bundled
   as separate files; only FFmpeg's GPL text is (fixed this phase). No legal barrier,
   bundle opportunistically.
10. **Platform limits unchanged:** Windows 7 / 32-bit unsupported; no store listing
    (Load unpacked); offline installer ~200 MB.
