# BMD 3.0 — Browser Compatibility Report (Prompt 11)

Evidence: `tests/test_browser.py` (18 tests) run twice — Playwright Chromium (`chromium-1259`) and **actual Brave** (`Brave-Browser\Application\brave.exe` via `BMD_TEST_CHROMIUM`), extension loaded unpacked from the 3.0 tree, screenshots in `evaluations/beta-shots/`. The suite was extended this milestone to cover the new dashboard pages (library/analytics/assistant headings at 1280/640/375 px).

## Results (identical in both browsers)

- **14 passed, 4 skipped, 0 failed** in each browser.
- Passed incl.: MV3 registration under the pinned ID, minimum-browser-version check, release version exposure, permission exactness, SW alarm registration, SW restart recovery (`test_zzzz_...`), popup fits its width in every state, dashboard all 8 pages fit desktop/half-screen/narrow viewports with no sideways scroll, format profile following settings, content-script button only on watch pages, YouTube Music shadow-host float leaving the volume slider at 100 px, zero console errors/warnings throughout.
- Skipped (by design on this machine): checks that depend on helper state — the installed helper is **2.7.2 (protocol 1)**, which the 3.0 extension correctly reports as incompatible. The click-through enqueue check is skipped because a click would add a job to the user's real queue; empty-state and connected-state checks classify the host as neither absent nor current and skip with that reason recorded.

## Brave-specific notes

- Brave binary exercised directly (not inferred from Chromium): same 14/4/0 result, including SW lifecycle and popup rendering — this *is* Brave validation for browser-compat purposes.
- Not validated in Brave: live native-host connection (would require registering the 3.0 host in HKCU for the pinned ID — a user-config change declined without explicit approval; the temp-root installer suites prove registration contents, and the Chromium runs prove the extension↔host protocol against the installed 2.7.2 host's refusal path). Brave Shields interaction with the loopback media stream was not exercised (player streaming is covered by HTTP contract tests; a Brave+3.0-host live listen remains a manual beta item).

## Known gaps

Safari/Firefox are not supported targets (Brave/Chromium only, per product definition); Side Panel does not exist in 3.0 (see defect register B-04); popup cannot be driven headlessly beyond its rendered DOM (toolbar popup automation limits, as in 2.7.x).
