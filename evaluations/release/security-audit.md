# BMD Phase 23 — Security Audit

Date: 2026-12-12 · Scope: shipped extension, helper, native host, installer, RC artifacts.
Method: code inspection of shipped paths + secret-pattern sweep + extension static gate.
No penetration testing against live services was performed.

## Findings

### No release-blocking issues found.

Positive evidence:

- **Extension permissions (minimal):** `storage, contextMenus, notifications, alarms,
  nativeMessaging`; host permissions limited to YouTube domains. No `tabs`, no
  `<all_urls>`, no webRequest/debugger. Manifest V3, fixed `key` (stable ID
  `lliokngbogdlnnjffdfgdjabpmjpobab`, consistent across manifest/`extension_id.txt`/`Setup.ps1`).
- **No secrets in tree:** sweep for keys/tokens/passwords/private-key material in shipped
  sources found only identifiers and validation code — no credentials. `.gitleaks.toml`
  exists in-tree for CI-side scanning.
- **URL fetching (SSRF posture):**
  - `music_metadata.py` fetches only allowlisted hosts (`musicbrainz.org`,
    `coverartarchive.org`, `archive.org` subdomains), HTTPS-only redirects (http
    archive.org redirects are upgraded to https, never followed over plain http),
    port/credential checks, 10 s timeout, response-size cap.
  - `installer_core.check_url` requires HTTPS for every tool/checksum download; the
    single exception is literal loopback (`127.0.0.1`/`localhost`/`::1`) over HTTP,
    which exists for the local test servers. Production `tools.lock.json` URLs are all
    HTTPS and every download is SHA-256-pinned, so the carve-out cannot be reached by
    a lock-file attacker without also defeating the hash pins. *Recommendation
    (non-blocking):* narrow the carve-out to test mode at the next installer touch.
  - Extension/helper video-URL validation requires https, no port, no credentials,
    exact YouTube host allowlist.
- **Native messaging:** host manifest `allowed_origins` is pinned to the single
  extension ID (written by installer, verified on diagnose/repair); stdio framing in
  `native_host.py`; no localhost HTTP server, no shared token, no debug endpoints.
- **Installer boundaries:** per-user install (no admin), temp-dir staging with
  `safe_extract` (zip-slip resistant), hash-verified downloads before execution,
  uninstall keeps user music/settings/history by default and deletes only owned paths
  (ownership records; pre-2.3 layouts handled conservatively). Full lifecycle evidence
  in `installer-validation.md`.
- **Signature state (honest):** installers are **unsigned** (`signed: false` in
  `release.json`). Windows SmartScreen will warn. This matches every prior BMD release
  and is disclosed in README/release notes; it is not misrepresented anywhere.
- **Bundled binaries:** pinned SHA-256 (see `dependency-audit.md`); FFmpeg GPL text now
  ships (see `licensing-audit.md`).

### Observations (non-blocking)

1. Mimosa flagged the RC's own throwaway Brave-test script (`_brave_test.py`, not
   shipped) for path handling that uses `__file__`-derived roots and extracts only the
   self-built RC zip into a fresh temp dir — test scaffolding, deleted-equivalent
   (kept only as audit evidence under `evaluations/release/`), not a product finding.
2. `.mimosa/` and `.agents/` directories are present in the working tree but are not
   part of the payload (builder copies only declared `PAYLOAD` paths) and must simply
   stay out of any commit of shipped sources — they are untracked tooling residue.
3. Dev venv (`evaluations/release/rcvenv/`, ~hundreds of MB) is audit scaffolding;
   exclude from commit.

Verdict: **Pass** for RC purposes, with observation 2/3 as commit-hygiene reminders.
