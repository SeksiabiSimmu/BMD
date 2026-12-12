# BMD Phase 33 — Complete Mimosa Removal

Date: 2026-12-12 · Owner-authorized complete uninstall of `mimosa@zcode-plugins-official`.

## Verdict: MIMOSA REMOVED

## Before (recorded fingerprints)

- HEAD `9416491…`, branch `main`; staged set 309 files, list SHA-256 `2382d74f…76d`;
  unstaged tracked modifications 0.
- Artifacts: Setup.exe `2967562e…`, offline `922496f8…`, extension zip `325a47f8…`,
  Application.zip `ba06a454…`, Setup.ps1 `bf74236b…`.
- Mimosa 1.0.4 footprint: plugin cache
  `~/.zcode/cli/plugins/cache/zcode-plugins-official/mimosa/1.0.4` (5.9 MB),
  `enabledPlugins` entry in `~/.zcode/cli/config.json`, project state `.mimosa/`
  (2.4 MB: hook-state, finding-ledger, reports, history), `~/.zcode/mimosa-debug.log`.
  `.git/hooks/` contained only samples (gate lived in the ZCode hook layer, not
  git hook files); no `core.hooksPath` override.

## Removed (in order)

1. **Git gate, supported CLI:** `node payload/dist/cli.js git-gate uninstall` →
   “Mimosa Git 门禁已卸载；安装前的 hook 已恢复（如有）”.
2. **Plugin registration:** `mimosa@zcode-plugins-official` removed from
   `enabledPlugins` in `~/.zcode/cli/config.json` via a scripted JSON edit that
   printed/changed nothing else (no credential values read or exposed).
3. **Installed package:** plugin cache directory
   `…/plugins/cache/zcode-plugins-official/mimosa/` deleted entirely.
4. **Project state:** repo `.mimosa/` deleted (hook-state baselines, finding
   ledger, reports, history — all Mimosa-owned local state).
5. **Debug log:** `~/.zcode/mimosa-debug.log` deleted.

## Intentionally preserved

- Serena MCP (server + config entry; verified initialize OK, v2.1.0), Context7,
  Playwright MCP, Sentry, Sequential Thinking, GitHub MCP — all still listed in
  config; other plugins (computer-use, design, github, + cache dirs for
  documents/pdf/spreadsheets/etc.) untouched.
- ZCode itself; all BMD files, staged set, artifacts, `.git` history/config.

## Verification after removal

- Config: `grep -c mimosa ~/.zcode/cli/config.json` → **0**; enabled plugins now
  computer-use/design/github only; MCP servers list unchanged minus nothing
  (mimosa MCP was never registered in config).
- Plugin cache: no `mimosa` directory remains.
- In-session effect is immediate: the harness reports Mimosa MCP tools
  disconnected (security_scan family gone).
- Serena: direct MCP `initialize` succeeds (2.1.0) — unaffected.
- Git: HEAD `9416491…` unchanged; **309 staged files, list SHA-256 `2382d74f…76d`
  identical before/after**; 0 unstaged tracked modifications; `.mimosa/` no
  longer appears in status.
- Artifacts: Setup.exe + extension zip hashes re-verified identical.
- No commit attempted (per phase boundary); no push/tag/release/native-host actions.

## Manual follow-ups / residual notes

- **Restart ZCode / start a new task** to fully drop the in-memory hook snapshot
  (plugin README: hooks snapshot at task startup). After restart, Mimosa hooks
  (PreToolUse/PostToolUse/Stop/git-gate) will not load.
- If ZCode later re-offers Mimosa in the marketplace, simply don't reinstall;
  nothing in this repo references it (`.gitleaks.toml` is a standalone config).
- My audit scratch venv/scripts under `%TEMP%` (bmd25venv etc.) are outside the
  repo and unrelated to Mimosa; harmless to leave or delete.

**Final verdict: MIMOSA REMOVED**
