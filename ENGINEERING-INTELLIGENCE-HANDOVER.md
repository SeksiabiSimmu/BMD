# BMD Engineering Intelligence — Handover

*Companion to `ENGINEERING-INTELLIGENCE-FINAL-REPORT.md` (status evidence).
This file is the operating handover: what exists, how to use it, and how to
resume normal BMD development without redoing completed work. **Freeze
recommendation: keep this infrastructure as-is unless a concrete
development requirement justifies a change.** No new agents/skills/MCPs
without that justification. Default model unchanged:
`openrouter/meta/muse-ember-1.1:free`.*

## 1. What is available and ready to use

- **9 specialist agents** (`~/.zcode/agents/`): architect, researcher,
  developer, test-writer, security-auditor, code-reviewer,
  performance-engineer, release-engineer, debugger (+ main-session
  orchestration; no orchestrator agent by design).
- **14 skills**: 8 global (`~/.agents/skills/`: debugging-root-cause,
  python-engineering, reliability-performance-engineering,
  security-engineering, software-architecture, testing-quality-assurance,
  typescript-browser-engineering, windows-native-engineering) + 6 repo-local
  BMD skills (`.agents/skills/bmd-*`, incl. `bmd-engineering-workflow`).
- **MCPs** (config `~/.zcode/cli/config.json`, value-blind inventory):
  Serena (5 LS, project `BMD-main-final` in `.serena/project.yml`),
  Context7 `@4.9.8`, Playwright MCP `@0.0.86 --browser=chromium`,
  Sequential Thinking `@2.2.1`, Sentry (authenticated, no BMD project),
  GitHub (operational-but-BLOCKED-token until rotation — §4).
- **Quality gates** pinned in `.agents/environment/dev-tools.lock.json`
  (Ruff 0.17.6, coverage 7.18.0, Gitleaks 8.30.1, PSScriptAnalyzer 1.25.0),
  baselines only; reports in `%TEMP%\bmd-devtools\reports\`.
- **Generators**: `gen_inventory.py` (architecture + dependency graph),
  `gen_dashboard.py` (dashboard v1), `validate_skills.py` (14/14 PASS) —
  all stdlib-only, deterministic.
- **Benchmarks**: legacy `bench_agents.py` (T1–T4, baseline 4/4) and
  `bench_s41.py` (A2/C1/D2/F1/G1, schema v2, selftest 34/34) with immutable
  run artifacts `bench41-run1|2|3/`.

## 2. How to invoke the established workflow

Load the repo skill **`bmd-engineering-workflow`**
(`.agents/skills/bmd-engineering-workflow/SKILL.md`) for any substantial
task; it encodes the full protocol. In short:

1. **Investigation** — architect + researcher (parallel if independent):
   Serena-first navigation (`find_symbol`, referencing symbols, overviews),
   Context7 for version-pinned facts, repo docs. Never `Read` whole code
   files for discovery when Serena suffices.
2. **Planning** — architect: impact, contracts, acceptance criteria.
3. **Implementation** — developer only (single writer per file set), TDD.
4. **Independent testing** — test-writer (not the implementer).
5. **Security review** — security-auditor (mandatory on trust boundaries).
6. **Code review** — code-reviewer (read-only verdict; nobody approves own work).
7. **Performance / release** — performance-engineer (measured only),
   release-engineer (reproducibility, honest signing state).
   **Debugger** joins at any failure: reproduce → root cause → minimal fix
   proposal → developer implements → test-writer proves.

Rules that cost real incidents to learn (in the skill, keep them):
copy agent IDs verbatim from launch results; dependency-aware order
(derive → freeze → check → review); parallel only when write surfaces are
disjoint; status words exact (Implemented/Tested/Partially verified/
Not verified/Blocked); evidence (exact commands) before claims.

Canonical environment facts: interpreter `~/.local/bin/python3.12.exe`
(bare `python` is the MS Store stub; canonical python has **no numpy** —
embed python under `%TEMP%\bmd-realpython` for numpy work); always
`PYTHONDONTWRITEBYTECODE=1` for test runs (`__pycache__` under `app/`
breaks `build_release`); `MSYS_NO_PATHCONV=1` for Windows exes with
`/`-args; Node 24 + pwsh 7.7.1 via `~/bin` shims; `gh` CLI absent
(GitHub via MCP only). Canonical suites:
`python -m unittest discover -s tests -t tests` (479 run, 20 skipped),
`node --test tests/js/*.test.js` (135 pass),
`pwsh -File tests/ps/Test-Setup.ps1` (58 cases, 0 fail),
`python scripts/check_extension.py app/extension` (clean).

## 3. Where everything lives

| Artifact | Location |
|---|---|
| Final status report | `ENGINEERING-INTELLIGENCE-FINAL-REPORT.md` (repo root) |
| This handover | `ENGINEERING-INTELLIGENCE-HANDOVER.md` (repo root) |
| Stage 3–4 consolidated record | `.agents/environment/ENGINEERING-INTELLIGENCE.md` |
| Stage 3 changelog + security runbook (F-01/02/08) | `.agents/environment/STAGE-3-CHANGELOG.md` (§2 findings, §5 rotation) |
| Stage 2 validation results | `.agents/environment/VALIDATION-RESULTS.md` |
| Stage 4.1 audit + gap analysis | `.agents/environment/STAGE-4.1-AUDIT.md` |
| Phase 2.1 repeatability/checker/F1-stress report | `.agents/environment/PHASE-2.1-REPORT.md` |
| Architecture inventory (generated — do not hand-edit) | `.agents/environment/ARCHITECTURE-INVENTORY.md` via `gen_inventory.py` |
| Dependency/test map | same file (23 edges, DAG, test-reference table) |
| Knowledge base | `.agents/environment/KNOWLEDGE.md` (ADRs, failure patterns, strategies) |
| Dashboard v1 (generated) | `.agents/environment/DASHBOARD.md` via `gen_dashboard.py` |
| Agent matrix / MCP matrix | `.agents/environment/AGENT-MATRIX.md`, `MCP-INTEGRATION-MATRIX.md` |
| Skill validator | `.agents/environment/validate_skills.py` (expect 14/14 PASS) |
| Legacy benchmark + baseline | `.agents/environment/bench_agents.py`, `bench-results-baseline.json` |
| Stage 4.1 benchmark harness | `.agents/environment/bench_s41.py` (`--list/--prep/--check/--score/--selftest`) |
| Benchmark run evidence (immutable) | `.agents/environment/bench41-run1|2|3/` (submissions + hashes + `results.json`) |
| Dev-tools lockfile | `.agents/environment/dev-tools.lock.json` |
| Repo skills | `.agents/skills/bmd-*/SKILL.md` (+ `.agents/MANIFEST.md`) |
| Agents (user-level) | `~/.zcode/agents/*.md` |
| Serena memories | `.serena/memories/` |
| Sandbox fixtures (regenerable, `%TEMP%`) | `bmd-bench-sandbox\` (legacy), `bmd-bench41\`, `bmd-bench41-run2\`, `bmd-bench41-run3\` (+ `_checker\` subtrees — never agent-visible) |

## 4. Limitations that remain (do not rediscover these the hard way)

- **Stage 3 is not formally accepted** — F-01/F-02/F-08 blocked on user
  credential rotation (below). Everything else in Stage 3 passed.
- Benchmarks are five small synthetic tasks, n=3 runs: fixture reliability,
  not general capability. G1 checker is lexical+citation (weakest link);
  F1 checker assumes a cooperative agent (deliberate obfuscation can evade
  syntactic checks; orchestrator eyeball required). Legacy T1–T4 harness
  has a documented shared-fixture sequencing flaw (`--prep` between T2/T4).
- Quality gates are **local-only** (not in CI); Ruff baseline 43 findings
  unfixed by design; CI Playwright/FFmpeg/Node unpinned (§6 of final report).
- Playwright-in-Brave E2E only partially verified; clean-VM installer cycle
  blocked (no VM); `music_metadata.py` network paths untested by design;
  `css_audit.py` orphan; Sentry has no BMD project; dashboard test
  baselines are labelled last-run constants (generator does not run suites).
- `gh` absent, bare `python` is a stub, canonical python lacks numpy —
  see §2. Worktree parallelism is unsafe while the tree is uncommitted.

## 5. Security actions still requiring the user

1. **Rotate the GitHub credential (F-01/F-02/F-08)** — replace-first:
   mint a least-privilege read-only fine-grained token, swap it into the
   GitHub MCP config, switch endpoint to `/mcp/readonly`, then revoke the
   old token (revocation inertizes all recorded copies). Full runbook:
   `.agents/environment/STAGE-3-CHANGELOG.md` §5. Until then: GitHub MCP
   authenticates but remains BLOCKED-token; treat write tools as exposed.
   Agents must never request, print, or rotate credentials.
2. **Detection Stage 8 human annotations (0/200)** — human track; resume
   from `evaluations/stage8-*` artifacts and guidelines when scheduled.
   Nothing in this cycle touched that work.

Everything else outstanding (CI gate/pin integration, legacy-harness
fixture isolation, Stage 4.1 Phases 3–10) is optional future engineering,
listed in the final report §6 — frozen unless a concrete requirement
justifies it.

## 6. Resuming normal BMD development (without restarting completed work)

1. Read this file + `ENGINEERING-INTELLIGENCE-FINAL-REPORT.md` §2/§6.
2. Check working-tree state first (`git status`): HEAD `9416491`, branch
   `main`, 10 tracked-modified + untracked EI/Detection artifacts — all
   pre-existing user work; preserve it, commit only on explicit instruction.
3. Load `bmd-engineering-workflow` and follow §2 above; regenerate (never
   hand-edit) `ARCHITECTURE-INVENTORY.md` / `DASHBOARD.md` after structural
   changes and confirm hashes move only as expected.
4. Run `validate_skills.py` after any skill/agent edit; keep changes
   backed-up and diff-documented (the Stage 3 `code-reviewer.md` precedent).
5. For benchmarks: reuse `bench_s41.py` (isolated fixtures, checker-side
   oracles); never overwrite `bench41-run*` evidence — new runs get new
   run dirs/sandbox roots. `--check` exits 0 always: parse the JSON `pass`.
6. Before any production-touching change: security review mandatory;
   BPM/key algorithm changes need their own evidence track (Detection
   stages), not EI benchmarks.
7. If you complete the credential rotation, record F-01/F-02/F-08 closure
   (with independent verification) in `STAGE-3-CHANGELOG.md` and only then
   may Stage 3 be called accepted.

**Freeze:** the EI infrastructure (9 agents, 14 skills, 6 MCPs, gates,
generators, harnesses) is complete for its stated scope. Do not expand it
without a concrete, evidenced development requirement.
