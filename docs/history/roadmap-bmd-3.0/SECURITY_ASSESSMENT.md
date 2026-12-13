# BMD 3.0 — Security Assessment

Scope: 2.7.2 tree as audited. Method: code-read of trust boundaries + `SECURITY.md` cross-check + CI/supply-chain review. No penetration test was performed; no live browser/host exploit attempts were made.

## Assets & trust boundaries

1. **Browser → SW:** `chrome.runtime.onMessage` (`BMD_RPC`, `BMD_ENQUEUE_CURRENT`). Boundary control: SW sender checks (own-page URL / YouTube tab + `sender.id`). Content scripts and web pages cannot call NM directly.
2. **SW → NM host:** `connectNative('com.bravemusic.downloader')`. Browser enforces `allowed_origins` = pinned extension ID only. Host cannot authenticate its caller over stdio (documented, `SECURITY.md`) — the browser's registration is the authenticator.
3. **Bridge → Python host:** raw byte forwarder, Job Object `KILL_ON_JOB_CLOSE`, env scrub. No parsing = no parser-differential risk on this hop.
4. **Host → subprocesses (yt-dlp/FFmpeg/Deno):** list-argv only, fail-closed pinned-path resolution, `PYTHON*` env scrub, `CREATE_NO_WINDOW`. Residual: yt-dlp itself fetches attacker-influenced YouTube content/metadata — treated as data, never eval'd; shell never involved.
5. **Host → filesystem:** all deletions via `bmdfs` (strict-within-boundary, links/junctions never followed, `commit_new_file` never overwrites, O_EXCL temp claims). JSON writes atomic (temp+fsync+replace).
6. **Installer → network:** HTTPS-only (loopback HTTP only behind explicit env), per-redirect re-check, hash-to-`.partial`-then-rename, 700 MB cap, `safe_extract` (no `..`/absolute/symlinks, entry/size caps). BMDPKG per-entry + index SHA-256 verified before execution; unsigned PE refused at build (sign-last).
7. **Registry:** HKCU only, per-user, no admin, no PATH/policy edits. Rollback journal values allowlisted + shape-validated (anti-tampered-journal).

## Strengths (verified)

- Minimal MV3 permissions, exact-set pinned by checker + release gate; no `tabs`, no all-sites.
- 1 MiB NM frame cap enforced from header alone; deeply-nested JSON (`RecursionError`) caught as recoverable `BadMessage`; oversized *replies* refused pre-write.
- Typed host params: method whitelist (parity-tested JS↔Python), 32-hex job IDs, bool-only option flags, format enum, item-count caps.
- Error hygiene: client sees generic internal-error text (tracebacks stay in log); all error/log strings pass `strip_url_queries` (signed-URL credential scrub).
- Supply chain: SHA-256 pins with publisher-evidence (Sigstore/Rekor for Python; publisher checksums otherwise), SHA-pinned GH Actions, inline Zig/Gitleaks binary hashes, blocking Gitleaks with full-history scan, `persist-credentials:false`.
- Privacy: no server/account/telemetry; MusicBrainz (title/artist egress) off by default; update check off by default. Documented in `SECURITY.md` and consistent with code.

## Findings

| ID | Sev | Finding |
|---|---|---|
| S-01 | **H (release)** | RC-05 FFmpeg GPLv3 legal confirmation outstanding — shipped under owner override. Not a code vuln; a licence-compliance exposure. Source-offer file present is not claimed as compliance. Track to closure before 3.0 release (Gap G-09). |
| S-02 | M | Installers unsigned (RC-06 Option B recorded). SmartScreen friction + `SHA256SUMS.txt`-only integrity anchor. Acceptable if re-decided explicitly for 3.0 (G-10); container is Authenticode-compatible. |
| S-03 | M | Dev-dependency transitives unhashed in CI (pip resolves latest-compatible at install); Playwright browser unhashed; pip-audit advisory-only. CI-only surface — shipped tools unaffected — but CI executes fetched code. Fix via hash-pinned lockfile (TD-13). |
| S-04 | M | Preview decode unbounded (whole file `arrayBuffer` + per-channel copies, popup IIFE) — local DoS/memory risk only (user's own file, own browser). Cap in G-04 work. |
| S-05 | L | `installer_busy` pid-reuse false-positive window (4 h) could refuse host start; fails closed (stderr+exit 3), user-recoverable. Add direct tests (TD-15). |
| S-06 | L | Job-Object assignment best-effort: if `AssignProcessToJobObject` fails, launcher continues without kill-on-close guarantee (logged). Child tree could outlive browser on that rare path. Consider fail-closed for 3.0 or document-only (TD-01 test will quantify). |
| S-07 | L | `status` dead NM method widens surface marginally (any own-page caller could poll single jobs — same trust level as `jobs`). Remove or wire (TD-03). |
| S-08 | Info | Extension `key` in manifest is public material pinned by checker allowlist for gitleaks FP — correctly scoped (`manifest.json` path only). |

## 3.0 security requirements (carry into Proposed)

- Preserve: sender gates, whitelist parity, bmdfs boundary, fail-closed tool resolution, header-first frame caps, URL scrubbing, HKCU-only registration.
- Add: Side Panel sender surface must reuse the same `BMD_RPC` gate (panel URL added to `isOwnPage` explicitly — never "any extension page").
- Add: hash-pinned CI deps; runtime Job-Object test; preview size caps.
- Decide explicitly: signing (S-02), FFmpeg posture (S-01). Neither may ship on an unrecorded override again.
