# BMD 3.0 — Defect Register (Prompt 10 consolidated)

Severity: C=critical (data loss/security), H=high, W=warning, S=suggestion, L=low (security review). Status reflects this milestone. Sources: independent security-auditor + integration-audit agents, direct probes, test runs.

## Fixed this milestone

| ID | Sev | Defect | Fix | Test |
|---|---|---|---|---|
| C-1 | Critical | `audio.restore_backup` was a no-op that destroyed the one-slot backup it claimed to restore (data loss masquerading as restore; UI button existed, zero coverage) | True copy-based swap (current→backup slot, backup→current), crash-safe ordering documented | New toggle test: normalize → restore == original bytes → restore again == processed bytes; backup slot correct at each step |
| H-1 | High | All 3.0 code still versioned **2.7.2**: gate green-by-construction, schema-5 DB fatally breaks a real 2.7.2 host on downgrade, mixed installs indistinguishable (update check never fires) | Full bump to **3.0.0** across every `check_versions` literal + numerics + README URLs + CHANGELOG section; `hostAcceptable` now requires protocol ≥2 (2.7.x host = "incompatible, run setup") | `build_release --gate-only` passes at 3.0.0; JS host-gate tests (accepted 3.0.0 / rejected 2.7.2-protocol-1); installer suite at new version |
| M1 | Medium (sec) | AI provider response read unbounded → hostile gateway could OOM the helper | 1 MiB cap in `_post_json` → `AssistantError` | >1 MiB stub-server test |
| M2 | Medium (sec) | Artwork URL fetch allowed loopback/private https hosts | Reject IP-literal + DNS-resolved private/loopback/link-local/reserved/multicast before connect | 127.0.0.1/[::1]/192.168/10.x rejection tests |
| W-1 | Warning | 5 whitelisted methods had no UI caller; conversations undeletable | Removed dead `library.list`/`playlists.set`; wired `library.facets` (artist filter), `assistant.suggest` + `assistant.delete_conversation` buttons | Parity test (49 methods); JS tests |
| W-2 | Warning | Chat wedged forever after ~10 turns (client resends growing history vs host 20-msg cap) | Client sends last-10 window; host windows to last 20 | Chat tests green |
| W-3 | Warning | `library.remove` didn't stick: dedup row deleted, reconcile resurrected tag-stripped track | Dedup row retained on remove; reconcile skips library-known-but-trackless files (deliberate-removal marker); DB-loss rebuild unaffected (both tables empty then) | Library tests |
| W-4 | Warning | Converted tracks inherited stale intelligence mirrors (analysed_at/fingerprint of the source encoding) | Clear intelligence fields on converted rows (loudness only from post-measure) | Studio tests |
| W-5 | Warning | Player: no ownership claim, stale `playing:true` after owner death, non-owner volume writes regressing state, `play()` rejection claimed as playing | Owner id+heartbeat in persisted state, stale-owner normalization (30 s), volume as control action, rejection honoured | PlayerService unit tests |
| W-6 | Warning | Intelligence mirrors diverged from reports on section failure | Clear-on-failure for spectral/silence/fingerprint mirrors (BPM/key preserve download-time values on *error* only — documented asymmetry) | Intelligence tests |
| W-7 | Warning | Analytics/badge conflated side jobs with downloads; queue cards kind-blind | Stats download counters kind-filtered (`json_extract`); kind/op label in job cards + stamp | Stats accuracy test |
| W-8/L5/L6 | Warning/Low | Duplicated PCM/capture seams diverged: peaks iterator ignored ffmpeg rc; `_run_capture` uncapped | rc checks both iterators; capture outputs tail-capped (binary aligned tail, text 12k) matching `helper.command` semantics | Media/intelligence tests |
| L1 | Low (sec) | Media Range 5000-digit header raised in handler | Regex digit cap; malformed Range → 416 | Range-abuse test |
| L4 | Low (sec) | Predictable artwork temp followed pre-planted symlinks; unbounded cache read | Unique `mkstemp` temp; cache reads capped at 6 MB | Cache-hit test still green |
| L7/L8 | Low (sec) | Type-validation gaps (bpm filter float, unhashable sort, duplicate pattern tokens, unbounded filename/pattern); control chars in metadata | Explicit guards + length caps; C0 controls (except tab) rejected; worker re-validates persisted fields | Validation tests |
| L11 | Low (sec) | Media token could persist in `storage.local` fallback | Session storage only (in-memory fallback within the page) | Player tests |
| — | Bug | Bit-rotted DB could raise `UnicodeDecodeError` during pragmas, bypassing quarantine | Decode errors classified as corruption → quarantine path | Bitrot test green |
| — | Bug | WAV retag of s16 sources failed strict s24 validation; `year` field rejected by validator aliasing | Same-codec validation for retags; `year`→`date` alias | Studio tests |
| — | Bug | Release gate blocked on sanctioned `ThreadingHTTPServer`/`Bearer ` strings; stale-phrase list updated with justification | Gate passes at 3.0.0 | `--gate-only` |

## Accepted non-critical risks (documented, not fixed)

- **Side Panel absent** (feature gap vs Prompt 2 P0; dashboard is primary surface, player ownership depends on it) — schedule as its own milestone, sender-gate path must be added explicitly then.
- Player simultaneous-play race (two surfaces pressing play in the same instant can both start; single-user reality makes this benign; heartbeat claim covers the sequential cases).
- Fingerprint heuristic false positives (chord-loop tracks can score ≥0.95): report-only, never auto-merged/deleted; bucketing can miss matches with differing first blocks/intro lengths.
- Threaded-lane thread count unbounded (single trusted browser client; slow-loris needs a hostile local process already inside the trust boundary).
- DNS-rebinding TOCTOU residual on artwork URL resolution; AI key plaintext at rest in the user profile (OS keystore is future work); media/artwork symlink-swap TOCTOU under same-user writers.
- Pre-existing local fast-tier golden failure (`key-ext-ambiguous-C-Am`, environment-suspect, unchanged since Prompt 1) — must be resolved in the pinned CI environment before release; RC-01 clean-VM evidence and RC-05 FFmpeg particulars remain owed from 2.7.2 (owner-override history unchanged).

## Exit-criteria check

No unresolved critical/high defects remain open after the fixes above retest green (Python 270 + installer 97, JS 203 — see INTEGRATION_REPORT). Accepted risks are itemized here and in the security report.
