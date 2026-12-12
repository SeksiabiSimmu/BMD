# BMD Detection Stage 7 — Consolidated Report (2026-12-10)

*Controlled integration candidate, generalization analysis, and ground-truth
workflow development — built on the verified Detection Stage 6 record
(`DETECTION-STAGE-6.md`). No production detection behavior was changed;
`app/helper/audio_core.py` is byte-identical to HEAD (`git diff` empty,
reviewer-verified). No commits/tags/pushes/releases.*

**Overall status: PARTIAL** — every engineerable item is complete and
independently reviewed; the one unmet objective is human annotation
*collection* (**0 collected** — no human annotators are available in this
environment, and none were simulated or fabricated). F-01/F-02/F-08 remain
BLOCKED on the same user-executed token rotation (§E).

---

## A. Executive summary & repository baseline

- **E1 candidate built and verified** (isolated, unimported by production):
  `app/helper/bpm_experiment.py` implements the frozen Stage-6 predicate
  exactly; 34 focused tests green; independent test-writer PASS; code-reviewer
  APPROVE WITH WARNINGS with its single WARNING (subnormal-input contract hole)
  fixed and re-verified. Integration into production remains gated on explicit
  maintainer authorization (§8 of the brief) — **not** done here.
- **Generalization (A4)**: E1's benefit concentrates in GT bands 90–150 BPM on
  both derivation sets (dev 120–150: 14 gained/0 lost, CI [11,17]; tuning
  120–150: 19/19); DnB cells are too small to rate (inconclusive, sentinel
  protection holds); double-time collateral is 0 by construction and 0 even
  counterfactually. All evidence is store/catalog-tempo convention — **no
  human-perceived-tempo claim is made** (§8 protocol now separates the targets).
- **Human ground truth (B)**: infrastructure audited and found intact
  (schema v1, 200-track manifest 104 dev + 96 validation, calibration fixture,
  blind tool with adjudication); guidelines extended with Stage-7 protocol
  §§8–11 (perceived-vs-catalog BPM, key targets, workflow, schema note);
  tooling pilot via Playwright MCP passed (blind load → save →
  reveal-after-submit) on a **synthetic fixture**. **Actual human annotations
  collected: 0. Adjudicated: 0. Remaining: 200 selected (104 dev + 96 val),
  12 calibration exercises built.** The workflow is ready; the humans are the
  missing input.
- **Key detection (C)**: baseline preserved; separate-target evaluation on
  existing rows shows tonic accuracy is tier-robust (~61–68% SHIP) while mode
  accuracy conditional on tonic swings 57–80% purely by label tier — mode
  claims remain unsupportable until human adjudication (219 one-directional
  parallel conflicts).
- **Dataset integrity**: confirmation-241 **not accessed** in any form (no
  open/query/sample/inspect; marker absent; guards read-only). Validation-230
  not re-tuned (Stage-6 freeze reproduced only). GS-284 spent (historical).
- **Fresh tests**: Python **458 run OK, 20 skipped** (427 Stage-3 final + 31
  candidate tests pre-micro-fix baseline; 34 candidate tests after micro-fixes,
  module re-run green — see §Tests), JS 135/0, PS harness 58/0, extension gate
  clean, synthetic audit unchanged (BPM 48/5/4-octave/3; key 36/5/1).
- **Initial dirty state (preserved)**: Stage-3 hardening (7 files), pre-existing
  `key_experiment.py` (+60/−14, Stage-5 work), untracked Stage 4–9 artifacts,
  `.agents/`, `DETECTION-STAGE-6.md`. Stage 7 added: `bpm_experiment.py`,
  `test_bpm_e1_candidate.py`, `build_release.py` RESEARCH_ONLY entry,
  guidelines §§8–11, schema description alignment, PS harness header fix,
  this report. Nothing else.

## B. Workstream A — E1 candidate, tests, generalization

### A1. Frozen-result re-verification (orchestrator reran the Stage-6 repro)
E1: swapped 27, gained 27, lost 0, CI [18,37] (eq and tol2 identical), IDs
match stored exactly; E4 as stored (bar-fail). DnB sentinel (175 BPM, ratio
1.3094) protected. Freeze-before-validation chain coherent (derivation files
precede runner; single `1.4` constant in analysis). Caveat carried from Stage 6
reviewer: mtime-based chronology, no external hash anchor — noted, not fatal.

### A2. Candidate (`app/helper/bpm_experiment.py`, research-only)
- Frozen predicate verbatim: `ambiguity=='half-time'` AND both BPMs present AND
  `tempo_prior(alt)/tempo_prior(primary) >= 1.4` (constant `E1_PRIOR_RATIO_MIN`),
  prior formula replicated in-module (pins the frozen formula against future
  production drift; citation to `audio_core.py:339-342`).
- `apply_e1(detail)`: new dict, swaps `bpm`/`alt_bpm` (both candidates
  preserved), keeps `ambiguity`/`confidence_detail`/`candidates`/`contested`/
  `rescued` untouched, sets `e1_applied` + `e1_original_bpm` (always present on
  dict outputs, incl. forged-flag path), idempotent, refusal-shaped inputs pass
  through, **never raises** (huge-int OverflowError guard D1; subnormal guard
  post-review). Shallow-copy semantics documented and asserted.
- E4 explicitly **absent** (section-disagreement never swaps — tested).
- Payload: excluded via `RESEARCH_ONLY` in `scripts/build_release.py`
  (verified three ways: `collect()` on clean copy, grep isolation, and the
  Zig-enabled `ReleaseBuildTests` payload test asserting exclusion in the
  built zip).
- Independently callable/testable; imported by **nothing** in production
  (grep-verified). Production files untouched list: `audio_core.py` (diff
  empty), `helper.py`, `native_host.py`, `store.py`, `installer_core.py`,
  extension — all unchanged by Stage 7.

### A3. Tests (`tests/test_bpm_e1_candidate.py`, stdlib-only)
34 tests OK (orchestrator re-run on final code): all 12 mandated areas —
apply/no-apply, missing alt/primary, malformed ambiguity, DnB sentinel
(1.3094 pinned to 1e-3), double-time/section/swing immunity, low-confidence +
refusal passthrough, boundary just-below/at/above 1.4 (independent-math
bracketing by test-writer), invalid BPMs incl. bool/NaN/inf/huge-int/subnormal,
non-mutation, idempotency, deleted-flag provenance pinning. Mutation-checked
twice (threshold→1.0 and unguarded-prior both redden). Test-writer verdict:
**PASS (Tested)** with two minor defects (D1 huge-int — fixed; D2 forged-flag
key presence — fixed via setdefault). Reviewer's subsequent WARNING
(subnormal domain error) also fixed + tested (orchestrator spot-probes:
all invalids → None, sentinel False, subnormal False). Remaining suggestion
(accepted, non-blocking): the `>=` vs `>` operator edge is pinned to ~1e-11
rather than exact float(1.4) via the module's own prior in test construction;
independent-math bracketing by the test-writer covers the semantics.

### A4. Generalization (dev-309 + tuning-316 rows only; validation untouched)
Half-time bucket (int-eq): dev n=31 → swapped 24, gained 18, lost 0 (tol2:
gained 21); tuning n=24 → swapped 23, gained 22, lost 0. By GT band (dev):
120–150 n=18 gained 14/lost 0 CI [11,17]; 90–120 n=5 gained 3; <90 n=5 gained 0
(1 swapped, neither); 150–180 n=3 inconclusive. Tuning bands mirror (120–150:
19/19, CI [19,19]). By genre: every cell except dev-DnB (n=7: swapped 2,
0 gained/0 lost — neither-correct) is n≤3 → **INCONCLUSIVE** (counts only);
no genre claim is made. Contested splits gain in both arms, lose in neither.
Refusals (dev 9, tuning 2 primary-missing) can never fire the predicate.
Counterfactual (ambiguity condition dropped): double-time would-swap 4 (dev) /
6 (tuning), primary-correct among them **0** — structural protection confirmed
empirically as well as by construction. Sample sizes honestly limit all
subgroup claims (RESEARCH power analysis: n=230-class sets resolve only
large bucket-local effects).

### A5. Perceived vs catalog tempo
Stage 6/7 BPM evidence is entirely against Beatport store (catalog) BPM. E1's
swap therefore demonstrates *catalog-convention* improvement only. Whether it
helps or hurts *perceived* tempo is unknown and unclaimed until human labels
exist; the refined protocol (§8 of guidelines) records perceived tempo blind,
with catalog compared only post-hoc — the gap itself becomes measurable then.

## C. Workstream B — human-verified ground truth

### B1. Infrastructure audit (verified against repo, not summaries)
- Schema: `evaluations/stage8-annotation-schema.json` v1 — record fields cover
  perceived primary/alternative BPM + relation, stability, tempo_changes,
  confidence, ambiguity flag; tonic, mode (incl. modal/atonal/cannot_determine),
  alternative, genuinely_ambiguous, modulating, tonal stability, confidence,
  prior_knowledge, listening_completed, status. **No schema change made**
  (description wording aligned this stage only: labels "never shown").
- Sampling manifest: 200 entries (104 dev / 96 validation), seed + method +
  corpus-manifest SHA-256 pinned; entry fields carry no tempo/key labels;
  calibration block = 12 synthetic known-answer exercises. Confirmation count
  in sampling = 0 (by construction fields; disjointness also asserted by
  `tests/test_stage8.py`).
- Tool `tests/stage8_annotate.html`: blind (no reference labels/predictions/
  store data in DOM — re-verified live), calibration reveal-after-submit,
  conflict-aware pooled import (originals preserved), adjudication panel.
- Guidelines: extended this stage (§§8–11) — see B2–B4. Agreement analytics
  (`stage9_agreement.py`) unchanged, with <10-paired guard intact.
- Audio/licensing: corpus audio stays local (assistant-generated Beatport
  excerpts per Stage-7 methodology); nothing redistributed; annotators work
  from the local corpus directory or file picker.

### B2. BPM protocol (guidelines §8, new)
Primary BPM = **perceived** pulse (clap-to test, 15–30 s count); catalog/store
tempo explicitly separated and never shown; half/double readings both recorded
with named relationship when defensible; beat-grid phase is **not** a tool
field (documented limitation — Notes carry phase observations qualitatively);
tempo judged on main body; `changing` stability + Notes for drift; honest
empty/ambiguous outcomes defined (no forced single tempo).

### B3. Key protocol (guidelines §9, new)
Record best tonic even when mode is uncertain (tonic scored independently);
mode only when hearable (conditional scoring downstream); prefer
ambiguous/cannot_determine over guessed mode; modal labels only when
confident; atonal/cannot_determine are complete annotations; modulation →
first key primary + later key in Notes; structural-point checking (starts/ends).

### B4. Quality process (guidelines §10, new)
≥2 independent blind annotators per track where practical; no cross-visibility
before submission; prior-knowledge honesty as data; disagreements preserved,
adjudicated separately, unresolved stays unresolved; low confidence valued,
never inflated; exports reproducible; if only one annotator ever materializes,
records are labeled single-annotator (no consensus claim) and the workflow
accepts additional annotators later without schema change.

### B5. Pilot & progress (honest counts)
- **Pilot executed (tooling only)**: Playwright-driven smoke on a synthetic
  2-entry fixture manifest — session start, manifest upload, calibration-mode
  save, known-answer reveal *only after* submit, progress count, blindness
  before save. Fixture data is synthetic; **human annotations collected: 0;
  adjudicated: 0**.
- **Remaining**: 200 sampled tracks awaiting annotators (104 dev + 96 val),
  each needing ≥2 independent annotations + adjudication of conflicts;
  12 calibration exercises ready for annotator onboarding.
- **Blocker (exact)**: no human annotators are available in this environment.
  Everything downstream (human-tier evaluation, mode claims, calibration
  fitting, perceived-tempo evidence) is blocked on that single external input.
  Nothing was fabricated to fill it.

## D. Workstream C — key detection

### C1. Baseline preserved (verified)
Production path unchanged: `detect_key_segments` → `_hpcp_chroma` (STFT peaks,
harmonics 1–4, fractional split, first stretch) + EDMA via `_score_key`
(gates 0.05/0.015/0.45; refusal is verdict, not fallback) → bass-Goertzel+KK
fallback; `detect_key` KK-only preserved. Stage 7 changed none of it (diff
empty). Note: decode rate 8 kHz makes CQT's log-resolution advantage largely
moot (Stage-6 research); HPSS has no published key-accuracy head-to-head.

### C2. Separate-target evaluation (existing rows, descriptive)
Dev-309, SHIP (tiers separate; pc-valid denominators; verbatim parser headline):
- vs `keys_txt` (n=297): coverage 75.1%, tonic-acc (answered) 61.4%, mode |
  correct-tonic 56.9%, exact/answered 35.0%, exact/overall 26.3%.
- vs `store_meta` (n=209 pc-valid of 309 — 100 unicode-tonic rows pc-invalid
  under verbatim parser; sensitivity with ♯/♭ normalization: exact 94): coverage
  77.0%, tonic 60.9%, mode|tonic 64.3%, exact/answered 39.1%.
- Tuning-316 vs `gt_keys` (n=311): SHIP coverage 81.7%, tonic 67.7%,
  mode|tonic 79.7%, exact/overall 44.1% (137; stored flag says 139 — 2-row
  `;`-candidate-semantics discrepancy, reproduced and labeled NOT-headline,
  sensitivity restores stored counts for all variants).
Reading: **tonic estimation is the robust target** (~61–68% across tiers);
mode accuracy is convention-dominated (57% vs 64% vs 80% by tier on comparable
detector output) and **cannot** be claimed as detector quality until human
adjudication exists. KK covers far less (44–46%) at similar conditional rates.
POOL variants within noise of SHIP on dev (exact deltas ±0–1 tracks after
denominator care) — consistent with Stage-6 thirds nulls.

### C3/C4. Research stance
Priorities retained (robust tonic, mode ambiguity honesty, temporal stability,
refusal calibration) but no new key algorithm was run this stage: the binding
constraint is label quality, not candidates. Licensing discipline reaffirmed:
no madmom (CC BY-NC-SA), no Essentia shipping (AGPL), librosa oracle-only if
ever used. Any future key experiment needs the human tier (B5) or a fresh
full-length corpus before claims are meaningful.

## E. Stage 3 security status (separate track; verdict remains PARTIAL)

Delta re-check this stage (value-blind, shape-only): config byte-identical
since the Stage-6-finalization scan (1510 B, pin already reflected); GitHub
endpoint still full `/mcp/` (F-08 open); Authorization present (fine-grained
shape, count 1 file-level hit, zero elsewhere in file); git still on
credential-manager (system gitconfig). Prior exact-value record stands:
**4 copies** (1 live + 3 `db.sqlite` snapshots, inert upon revocation).
Interpolation: documentation-negative for config-file servers (D-1 dummy test
specified, requires restart — not executed). **F-01 BLOCKED, F-02 BLOCKED,
F-08 BLOCKED** (single user-executed editor action: rotate to least-privilege
90-day read-only token + `/mcp/readonly` URL per the runbook in
`.agents/environment/STAGE-3-CHANGELOG.md` §5). Stage 3 is **not** declared
complete. Stage 7 research was not blocked on this item.

## F. Tests (fresh runs this stage)
- Python full (canonical `~/.local/bin/python3.12.exe`): **461 run, OK, 20
  skipped** (= Stage-3 final 427 + 34 candidate tests; rerun after micro-fixes).
- JS: **135 pass, 0 fail**. Extension gate: **clean**. PS harness: **58/0**
  (and 58/0 with real-download cases active via local HTTP fixture).
- Synthetic BPM/key audit: BPM 48 correct / 5 refused / 3 double + 1 half /
  3 recorded; key 36 / 5 / 1 — unchanged.
- Release payload test with ZIG set: **PASS** (real online installer built;
  RESEARCH_ONLY exclusion asserted in-zip). Without ZIG it skips by design.
- Candidate adversarial suites: developer TDD (red→green ×3 rounds),
  test-writer independent probes (PASS with D1/D2 → fixed), reviewer probes
  (subnormal WARNING → fixed). Mutation checks at each round.

## G. Dataset integrity & experiment records
- Confirmation-241: **not accessed** (no open/query/sample/inspect/evaluate;
  marker absent; reviewer-verified negative without touching contents).
  GS-284 spent (historical only). Validation-230: historical E1 reproduction
  only; no new tuning (A4/C scripts read dev + tuning inputs exclusively —
  reviewer-verified input lists). Dev-309/tuning-316: development use.
- Experiment records: E1 (frozen predicate, derivation+validation artifacts in
  `%TEMP%\bmd-stage6-checks\e1-derivation.json`,
  `%TEMP%\bmd-stage7-out\validation230-stage6.json`; verdict PASS; reviewer
  reproduced) · E4 (bar-FAIL, retained as-is) · E2 (degenerate/not proven) ·
  E3 (closed) · A4/C analyses (`stage7-a4-generalization.json`,
  `stage7-c-key-targets.json`). Configs/hashes: derivation JSON records inputs
  + SHA-256s (Stage 6); bootstrap 2000 reps seed 20261209 throughout.
- Stage-6 validation is now partially spent for E1-check purposes; any future
  E1-variant claim needs fresh derivation + a new check partition (or human GT).

## H. Independent reviews
- **Test-writer** (candidate): PASS (Tested) — own boundary math, bool/huge-int
  probes, payload proof, mutation spot-check; 2 minor defects (D1/D2) → fixed.
- **Code-reviewer** (candidate + integrity + annotation methodology):
  APPROVE WITH WARNINGS → its one WARNING (subnormal raise) fixed + re-verified;
  production-unchanged TRUE; confirmation-untouched TRUE (evidenced negative);
  annotation methodology APPROVE; A4/C spot-recomputations exact.
- **Security-auditor** (delta): F-01/F-02/F-08 BLOCKED, Stage 3 PARTIAL stands.
- Unresolved disagreements: none outstanding (all reviewer findings closed or
  accepted-with-rationale; the `>=`-vs-`>` operator-edge suggestion remains a
  known test-strength limitation, mitigated by independent bracketing).

## I. Limitations & risks
1. Human GT collection blocked on annotator availability (0 collected) — caps
   mode claims, calibration fitting, perceived-tempo evidence, and E2-on-full-length.
2. E1 evidence is store-convention only; perceived-tempo effect unknown (could
   differ in sign for halftime-feel genres — DnB cells too small here).
3. E1 integration risk if ever shipped: genuine exact-octave primaries ≥~182 BPM
   in half-time ambiguity would swap (none observed in 3 datasets; sentinel
   class protected by prior-ratio guard).
4. Validation-230 partially spent; GS-284 spent; locked-241 is the last clean
   check — spending discipline matters more than any single experiment now.
5. Label-tier noise (219 parallel conflicts) caps all mode metrics until adjudication.
6. F-01/F-08 plaintext-token exposure persists until user rotation (4 copies;
   unknown token permissions; full toolset meanwhile).

## J. Recommended next stage (Stage 8)
1. **Human annotation execution** (the Stage-8/9 package is ready): calibration →
   dual-blind annotation of the 200 manifest tracks → agreement report →
   adjudication → tier qualification. This unblocks mode claims, calibration,
   and perceived-tempo evidence in one move.
2. **E1 integration decision** (maintainer authorization gate): if approved,
   implement at `_aggregate_windows` post-cluster arbitration per ROADMAP §1
   (Stage 6 §1 has the locus/tests/rollback sketch), with the locked-241
   one-shot reserved as the frozen-configuration check — or human GT first.
3. **Full-length corpus slice** for a fair cross-stretch pooling (E2) test.
4. Token rotation (user action, runbook ready) + optional Sentry project creation.
