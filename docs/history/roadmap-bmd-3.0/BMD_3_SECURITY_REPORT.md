# BMD 3.0 — Consolidated Security Report (Prompt 10)

Method: independent security-auditor agent over the full Prompt 4–9 delta + direct probes (shell/eval/SQL/XSS/CSP greps, manifest diff, release gate). **Verdict: no critical or high findings exploitable by a remote, web, or content attacker.** Two mediums found and fixed in this milestone; remainder low/defense-in-depth, mostly requiring same-user local access.

## Threat model

Assets: user's music files (OUTPUT), queue/library DBs, AI API key, the helper process. Boundaries: (1) web content/YouTube metadata (attacker-influenced titles/tags/media bytes), (2) any local process (NM pipe, loopback HTTP), (3) extension pages vs content scripts, (4) user-configured AI endpoint. The extension user is trusted; same-user processes are largely inside the boundary.

## Findings & fixes (verified)

| ID | Sev | Finding | Fix (this milestone) |
|---|---|---|---|
| M1 | Medium | AI provider response read unbounded (`ai_service._post_json`) — hostile/compromised gateway could OOM the helper | 1 MiB cap + `AssistantError`; regression test with a >1 MiB stub server |
| M2 | Medium | User-pasted artwork URL fetched any https host incl. loopback/private (social-engineering dependent) | IP-literal + DNS-resolved private/loopback/link-local/reserved/multicast rejection before connect (residual DNS-rebinding TOCTOU documented); tests for 127.0.0.1/[::1]/192.168/10.x |
| L1 | Low | Media `Range` with 5000-digit bounds raised in handler | Digit-length cap in regex; malformed Range now answers 416 (was silently 200); abuse test |
| L4 | Low | Predictable artwork temp (`…tmp.jpg` + `-y`) followed pre-planted symlinks; cache read unbounded | Unique `mkstemp` temp in cache dir; cache reads capped at 6 MB |
| L11 | Low | Media token fell back to `storage.local` persistence | Session storage only (in-memory otherwise); no local fallback |
| — | Info | `ThreadingHTTPServer`/`Bearer ` tripped the release stale-phrase gate | Gate list amended with justification (both are now sanctioned, tested uses); gate passes at 3.0.0 |

Remaining LOWs dispositioned in `BMD_3_DEFECT_REGISTER.md` (accepted/scheduled, none blocking beta).

## Verified safe (checked in code, not comments)

- **Injection:** zero `shell=True`/`eval`/`os.system` in new code; all subprocess argv lists with pinned-tool resolution; metadata values are single argv items. SQL: every new query parameterised; formatted SQL only in whitelisted constants (sort/filter columns, mirror-column whitelist, schema version int); FTS built from escaped `\w+` tokens bound as parameters, LIKE patterns escaped.
- **Path traversal:** `bmdfs.is_within` + link refusal on every new file path (studio, intelligence, media); template rendering sanitises every segment (depth ≤3); rename re-checks containment; `library.remove` deletes DB rows only.
- **Extension:** zero `innerHTML`/`eval`/inline handlers; MV3 default CSP; SW sender gates unchanged (own pages only); manifest **unchanged** — no permission creep, no loopback host permission needed.
- **NM protocol:** whitelist parity host↔SW (51→49 methods after dead-method removal), typed params, 1 MiB header-first cap, idempotency cache keyed+fingerprinted, structured error codes with scrubbed text.
- **Media server:** loopback-only bind (asserted), per-boot 256-bit token (constant-time compare, 404-oracle-free), pinned-origin CORS + foreign-origin 403, `nosniff` added, indexed-files-only serving.
- **AI:** HTTPS-or-loopback endpoints, no embedded URL credentials, key write-only (status exposes `key_set` only), context allow-list (no paths/bytes/keys), action allow-list with forced confirmation, system-role injection rejected, conversation validated *before* egress.
- **Installer/release:** `build_release --gate-only` passes at 3.0.0 (versions, identity, pinning, payload content); no dependency changes this milestone (`tools.lock.json` untouched); unsigned-installer posture unchanged (RC-06).

## Accepted risks (documented, non-critical)

Same-user local races (temp/output/output-tree writers) under the existing trusted-OUTPUT model; DNS-rebinding TOCTOU on artwork URL resolution; plaintext AI key at rest in the user-profile config (OS keystore is a future option); threaded-lane thread count unbounded (single trusted client); fingerprint false-positive possibility (report-only, never auto-merged); AI provider receives whatever context the user attaches (disclosed in UI).
