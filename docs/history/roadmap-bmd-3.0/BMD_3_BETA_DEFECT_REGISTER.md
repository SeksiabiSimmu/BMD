# BMD 3.0 — Beta Defect Register (Prompt 11)

Classification: Blocker / Critical / High / Medium / Low. Prompt 10 defects (C-1 restore data-loss, H-1 version coupling, M1/M2, W/L items) are closed there and not re-listed except where beta execution touched them.

| ID | Sev | Defect | Status |
|---|---|---|---|
| B-01 | Medium (test) | `test_browser` diagnostics test timed out (60 s ERROR) instead of skipping when the registered host is incompatible-but-present: wait predicate lacked the new "Incompatible helper" state | **Fixed** (predicate incl. `Incompatible`); retested: clean skip in Chromium + Brave |
| B-02 | High (evidence) | No clean-VM / real-profile install, upgrade, or uninstall executed (no VM/Sandbox on the dev host; real-profile changes declined by policy). Engine-level temp-root evidence is strong but is not a substitute | **Open — carried RC-01.** Blocks *public release* claims, not beta. Close via `CLEAN-WINDOWS-EXECUTION-PACKAGE.md` on a disposable Windows |
| B-03 | Medium | Pre-existing fast-tier golden failure (`key-ext-ambiguous-C-Am`) reproduces locally under the non-pinned interpreter (identical signature since Prompt 1); unproven whether environment or real | **Open.** Must be resolved/confirmed in the pinned CI environment before release; untouched by 3.0 changes |
| B-04 | Medium (gap) | No Side Panel surface (Prompt 2 P0): player persistence depends on an open dashboard tab; popup mini-player dies with the popup | **Accepted for beta**, documented in browser report; schedule as its own milestone (sender-gate path must be added explicitly) |
| B-05 | Low | Player has no audible-device validation (headless environment): loopback streaming + state machine are contract/unit tested, actual Brave audio output unverified | **Open — manual beta item** (play a library track in Brave with the 3.0 host installed) |
| B-06 | Low | Mixed-version live check: 3.0 extension correctly reports the installed 2.7.2 host incompatible, but the full happy-path (3.0 extension ↔ 3.0 host) in a real Brave profile was not executed (would require installing 3.0 on this machine) | **Open — manual beta item**, paired with B-02's VM run |
| B-07 | Low | In-tree `dist/` still holds the stale 2.7.1 artifact set (2.7.2-era warning carries over) | **Open — release hygiene:** rebuild from clean tree at tag time (3.0.0 build verified meanwhile in temp out dir) |

**Blockers: none. Criticals: none open.** B-02/B-03 gate *public release* claims; neither blocks this beta.
