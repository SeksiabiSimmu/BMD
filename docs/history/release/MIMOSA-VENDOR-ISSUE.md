# Mimosa feature request / bug report — repository-scoped false-positive baseline for Git gates

**Product:** Mimosa (Code Security Protection) for ZCode, plugin `mimosa@zcode-plugins-official`
**Version:** 1.0.4 (installed; only version in local cache; marketplace offers no update)
**Severity:** Blocking adoption issue — a fully reviewed release commit cannot be made.
**Prepared:** 2026-12-12 · Reporter: BMD project (Brave Music Downloader), via audit phases 23–28
**Status:** Draft for maintainer submission — not yet sent externally.

## Summary

The L3 Git gate (`git commit`/`git push`) denies commits on any high-severity
finding. Nine independently reviewed false positives (below) therefore block an
otherwise verified, test-green release commit indefinitely. Mimosa 1.0.4 offers no
supported way for a repository owner to baseline *specific* findings:

- Inline `mimosa-ignore` comments are documented as not respected by the blocking
  gate (`--no-ignore-comments` semantics), and we confirmed empirically that a
  finding remains high with the comment present.
- The finding ledger tracks presentation state across sessions but, by design,
  never skips a deny decision; its records also cover PreToolUse/Stop findings,
  not L3 audit findings.
- `mimosa policy` is a threat-model/constraint schema (network, command, path
  rules), not a finding-baseline mechanism.
- Hook-state baselines are per-session harness internals; editing them would
  defeat the gate rather than configure it.

The only remaining paths (disable gate, `--fail-on none`, `mode=ask/warn`,
`--no-verify`) weaken the control globally or per-invocation without an auditable,
finding-scoped record. That is the wrong trade-off for mature codebases with a
small number of demonstrable false positives.

**Update (2026-12-12, empirical):** the documented one-shot alternative
`MIMOSA_GIT_GATE_MODE=ask` was tried exactly once for the blocked commit. The
audit ran and reported the same nine highs, but the gate still force-denied
instead of offering the documented confirm/allow path — in this host
environment `ask` behaves identically to `graded` for git commits. A supported
finding-scoped baseline (below) would remove the need for either mode.

## The nine findings (all independently triaged in code; locations at audit time)

1. `code-injection` ×4 — `vm.runInContext(SOURCE)` in Node **test** harnesses
   (`tests/js/{background,content,dashboard,popup}.test.js`): loads in-tree
   extension sources into a deliberately constructed sandbox; no external input.
2. `command-injection` — `subprocess.run(argv_list)` in a dev-only lock-refresh
   script (`scripts/sigstore_verify.py`): list-form argv, no shell, identities from
   a static table.
3. `path-traversal` — installer payload copy (`app/installer/payload_container.py`):
   destination built from installer-internal layout paths; bytes SHA-256-verified
   before atomic rename; container entry names never become destination paths.
4. `sql-injection` — `PRAGMA user_version=<int constant>` (SQLite PRAGMAs cannot
   take bound parameters; value is a module constant).
5. `command-injection` — C# native-messaging launcher `Process.Start` with
   `UseShellExecute=false` and argv from an installer-written config file inside
   the per-user install root; browser input is piped to stdin only.
6. `path-traversal` — test helper `open()` confined to test-created temp dirs.

(One further SSRF finding in the same dev script was a true positive and has been
fixed in code — the scanner correctly cleared it after hardening.)

## Desired capability

A **repository-scoped, reviewable baseline** for L3 Git gates:

- Entries keyed by exact rule/class + project-relative file + line or code
  fingerprint (evidence hash), so moved/changed code is re-reported.
- Each entry carries: justification, reviewer/owner approval reference, creation
  date, and expiry/review date.
- The gate reports baselined findings **visibly but non-blockingly** (e.g. a
  “baselined” count with reasons), while every non-matching finding — including
  new findings in the same files — remains blocking at full severity.
- Baseline file lives in the repo (e.g. `.mimosa/baseline.json`), versioned in Git,
  validated by `mimosa policy check`-style tooling; no global threshold changes.
- Honored consistently by pre-commit and pre-push gates; ideally also surfaced in
  `mimosa status`.

## Acceptance criteria

1. With a baseline entry for one finding above, `git commit` proceeds while the
   finding is still listed as baselined (not hidden).
2. Editing the flagged line (changing its fingerprint) makes the finding blocking
   again.
3. Adding a new high finding anywhere else still blocks.
4. Removing/expiring an entry restores blocking behavior.
5. No change to default severities, rule packs, or gate modes.

## Workaround used meanwhile

None — the gate stays fully enforced and the release commit waits. No hooks were
disabled, no thresholds lowered, no signed payloads modified.
