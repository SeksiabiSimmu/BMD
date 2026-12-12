# BMD Phase 23 — Brave Extension & Native-Messaging Integration Report

Date: 2026-12-12 · Authorization boundary respected: **no global native-host
re-registration, no changes to the user's active Brave profile/registry.** All live
tests used isolated profiles/temp dirs.

## What was actually tested (evidence)

1. **Real Brave, isolated profile (this phase):** Playwright `launch_persistent_context`
   with `C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe`, temp
   user-data dir, loads the RC `BraveMusicDownloader-extension-2.7.0.zip` unpacked.
   Results: MV3 service worker registered
   (`chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab/background.js`), popup page
   loads with title "Brave Music Downloader", browser-preview checkbox present and
   **unchecked by default**. (Headless Brave initially lazy-loads the SW; opening the
   popup URL wakes it — normal MV3 behaviour, observed and recorded.)
2. **Chromium E2E in the full Python suite:** `tests/test_browser.py`
   (`ExtensionInChromium`, 16 tests incl. absent-helper error face, popup flows,
   preview lifecycle) ran green under `BMD_TEST_BROWSER=1` with Playwright Chromium —
   part of the 589-test OK run. JS popup/background/dashboard suites (159 tests) also green.
3. **Native host protocol:** covered by unit/integration tests in the suite
   (`tests/test_app.py` native-host cases, installer diagnose checks of
   `allowed_origins` pinning) using temp layouts — not by registering against the
   user's real Brave.

## Explicitly blocked (requires user authorization)

End-to-end "extension → native host → helper analyses a real download" in the user's
installed Brave is **not** re-verified this phase because the native host was
previously removed pending explicit authorization, and this phase does not reinstall
it globally. Category verdict is therefore **Blocked (explicitly)** per the gate table,
not silently passed.

## Exact manual verification procedure (for the authorizing user)

1. Build/install candidate into a throwaway Windows user account or VM (preferred):
   run `BraveMusicDownloader-Setup.exe`, complete Install, confirm the manager reports
   all components green, and that `…\NativeMessagingHosts\` manifest allows only
   extension ID `lliokngbogdlnnjffdfgdjabpmjpobab`.
2. In Brave: `brave://extensions` → Developer mode → Load unpacked →
   `…\extension` folder from the install (or the RC extension zip). Confirm popup opens.
3. Open any YouTube watch page → popup → queue a short track → confirm download +
   completion notice; then run 3 sequential requests, reload the extension, restart
   Brave, restart the helper path (repair), and repeat one request.
4. Toggle "Browser tempo/key preview" on, analyse a local file (expect labelled
   experimental output, no tag writes), toggle off (expect controls inert).
5. Uninstall via the manager; confirm music/settings/history remain and only owned
   files/registry entries are removed.

## Cross-browser evidence on record (Phase 21/22, not re-run here)

Firefox decode measured; full Firefox key-pipeline parity and Safari/WebKit evidence
remain open items in `evaluations/phase22/release-gate.md` (gate 3 conditions) —
recorded as known limitations, not RC blockers for the Windows/Brave product.
