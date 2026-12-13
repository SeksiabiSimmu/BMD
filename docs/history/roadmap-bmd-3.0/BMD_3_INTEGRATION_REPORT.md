# BMD 3.0 — Integration Test Report (Prompt 10)

Method: independent integration-audit agent (programmatic METHOD↔whitelist↔UI cross-reference, HTML-id↔JS diff) + full local suite runs. Tree: Prompts 4–9 uncommitted on v2.7.2 HEAD, version-bumped to 3.0.0 during this milestone.

## Subsystem verification matrix

| Subsystem | Status | Evidence |
|---|---|---|
| Popup | ✅ integrated | enqueue flow, queue cards (kind labels now show), mini-player mirror, host gate (protocol ≥2) — popup suite green |
| **Side Panel** | ❌ **absent — accepted gap** | No `sidePanel` permission/code/manifest key anywhere. Dashboard is the primary surface; playback persistence depends on an open dashboard tab. Recorded as accepted non-critical risk for beta (Prompt 2 P0 item deferred, not silently dropped). SW sender gate would need the panel path added explicitly if built later. |
| Dashboard | ✅ integrated | 8 pages (overview/downloads/library/analytics/assistant/import/settings/diagnostics) all nav-wired; id↔JS diff clean; 47 tests |
| Background SW | ✅ | sole NM client, negotiation, request_id stability, error-code passthrough, stale-owner handling in player |
| Native Messaging | ✅ exact | 49 methods host≡SW whitelists (parity test + import assert); every UI `rpc()` literal whitelisted; params shapes match at all sampled seams |
| Downloads | ✅ | existing pipeline untouched; side jobs share queue/cancel/retry correctly |
| Library | ✅ (after W3 fix) | tracks index + retained dedup table; remove no longer resurrects (library-row marker honored by reconcile) |
| Player | ✅ with documented limits | owner/mirror model; stale-owner normalization + volume-as-action fixes applied; simultaneous-play race remains theoretically possible (single user, accepted) |
| Audio intelligence | ✅ (after C1-class fixes in Prompt 7 review) | versioned reports, mirrors clear-on-failure per section |
| Metadata Studio | ✅ (after restore fix) | retag/batch/undo verified with real ffmpeg round-trips |
| Audio Studio | ✅ (after restore fix) | normalize/limit/trim/convert/restore verified; backup semantics now toggle-correct |
| AI assistant | ✅ | chat/suggest/conversations wired incl. delete; history windowing fixed (no 20-message wedge) |
| Analytics | ✅ | computed from local tables; download stats now kind-filtered (side jobs excluded) |
| Database | ✅ | schema v5 additive migrations, verified backups, quarantine incl. `UnicodeDecodeError` classification |
| Installer | ✅ unchanged engine | 97 installer tests pass at 3.0.0; release gates pass; stale 2.7.1 `dist/` in tree remains a release-hygiene note (rebuild before shipping) |

## Consistency fixes landed this milestone

Dead surface removed (`library.list`, `playlists.set` — 51→49 methods, parity maintained); facets wired as the library artist filter; `assistant.suggest` and conversation deletion wired in UI; chat history windowed client+host; job cards label kind/op; stats download counters kind-filtered; convert rows no longer inherit stale intelligence mirrors; player stale-playing normalization + honest `play()` rejection + volume-as-action.

## Test evidence (this milestone)

- Python combined: `test_app + test_library_v2 + test_protocol_v2 + test_media_v2 + test_intelligence + test_studio_v2 + test_ai_v2 + test_hardening + test_quality_gates + test_paths_overrides` = **270 OK**; `test_installer` = **97 OK**.
- JS full suite: **203/203**.
- Release gate: `build_release --gate-only` passes at **3.0.0**; version literals unified (VERSION, manifest, helper, installer incl. numerics, Setup.ps1, uninstaller, READMEs, CHANGELOG top, UA).
- Not run locally: full CI standard/full tiers (Playwright browser E2E, Wine launcher lane) and clean-VM install (RC-01 still owed from 2.7.2); the one pre-existing local fast-tier golden failure (Prompt 1, environment-suspect) is unchanged in kind — 280-test fast run: 1 failure, same `key-ext-ambiguous-C-Am` assertion, unaffected by this milestone's changes.
