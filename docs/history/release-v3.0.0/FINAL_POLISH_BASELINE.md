# BMD 3.0.0 — Final Polish Baseline (Prompt 14, before changes)

Recorded before any polish edits. No commits will be made in this stage (per §16 boundaries); all changes stay in the working tree for owner review.

## Repository state

- Branch `release/3.0.0`, HEAD `64e0ca6` (docs: final audit) over code commit `3768d92`, base `2dbf1f0` (v2.7.2).
- Working tree **clean** at baseline. No v3 tag anywhere (local or GitHub); GitHub latest release remains v2.7.2; `release/3.0.0` not pushed.
- RC artifacts (built Prompt 12, reverified Prompt 13): Setup.exe `7fae38cf…`, extension zip `5e6086aa…` in temp build dirs (not in tree); in-tree `dist/` still holds stale 2.7.1 artifacts (known, gitignored).

## Tooling actually available (probed, not assumed)

| Capability | State |
|---|---|
| GitHub MCP | ✅ connected (Prompt 13: branches/tags/releases verified) |
| Sentry MCP | ✅ authenticated, but BMD ships no Sentry DSN/instrumentation (local-only product) — nothing to query; not a gap |
| Serena MCP | ❌ server failed to connect at session start (`ERA_NEGOTIATION_FAILED`, also noted Prompt 1) — fallback: direct reads/greps + `.serena` cache; stated wherever used |
| Context7 | ✅ used (MV3/native-messaging, Ollama shapes) |
| Playwright (Python, ephemeral via uv) | ✅ Chromium 1259 cache + **actual Brave binary** (`BMD_TEST_CHROMIUM`) |
| Python | uv CPython 3.12.16 (repo pins 3.12.10 in CI); ffmpeg via installed-app tools dir for tests |
| Zig | 0.14.1 in temp (hash-verified, Prompt 12) |
| Skills loaded | `security-engineering`, `typescript-browser-engineering`, `python-engineering` (Prompt 4); repo skill `bmd-engineering-workflow` read directly (not in Skill registry) |
| Agents | Explore/code-reviewer/security-auditor/release-engineer used in Prompts 1–13; fresh A–D reviewers planned this stage |

## Product map vs specification (honest status)

- **Complete & tested:** downloads/queue/recovery, library (search/playlists/duplicates/consistency), player (contract-level), intelligence (versioned reports), metadata/audio studios (real-ffmpeg round-trips), analytics, installer engine, protocol v2.
- **Partially verified:** real Brave audible playback + live 3.0-host happy path (needs installing 3.0 on the profile — declined without approval); clean-VM Windows install (no VM/Sandbox on this host); pinned-CI confirmation of one golden test.
- **Absent by documented scope:** Side Panel (no code at all — accepted risk R-5 in the final audit).
- **Known defects entering polish:** Prompt 13 register (F-01…F-08) — no blockers/criticals; LOW leftovers: DNS-rebinding TOCTOU residual, `_run_capture` output caps (fixed in Prompt 13? no — capped via capture limits added Prompt 13 for AI; intelligence `_run_capture` text/binary now reviewed below), capture-seam duplication, fingerprint heuristic limits.
- **Docs drift found at baseline:** root README release-page label (fixed Prompt 13 lineage), SECURITY.md server claims (fixed Prompt 12).

## Polish scope freeze

Fix P0/P1 confirmed by probes; P2 where safe; P3 cosmetic only where clearly improving. No new features, no new dependencies, no protocol/schema changes, no version changes (stays 3.0.0, uncommitted), no detector changes.
