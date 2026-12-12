# Development history — consolidated record

Consolidated 2026-12-12 from the 24 historical root reports listed in the
evidence map below (working tree at `e9f4580`, "release: BMD 2.7.1").
Those originals were removed in the same documentation cleanup that
created this file; they remain recoverable from git (`HEAD e9f4580` and
earlier). This file preserves their decisions, findings, test results,
and limitations in summary form — it does not improve any past result.
Where a number mattered, it is quoted as recorded; where a report
recorded a result as pending or blocked, this file says so.

Retained evidence still lives in place next to the code that produced
it: `evaluations/` (JSON/CSV artifacts, phase folders, release audits),
`tests/` (per-phase suites and harnesses), and
[`BPM_KEY_AUDIT.md`](../../BPM_KEY_AUDIT.md) at the root, which remains
the authoritative BPM/key detection audit and is still cited from code
comments. Per-phase test suites (`tests/test_phase12.py` …
`test_phase22.py`, `test_stage8/9/10/11.py`) remain the executable
record and were not part of this consolidation.

## Standing facts across every report below

- **Human-validated accuracy was never obtained.** Every stage from
  Stage 8 to Phase 22, and the 2.7.0/2.7.1 release notes, record
  **0 human annotations collected (0/200)**. Annotation tooling,
  sampling, calibration gates, adjudication, and dry runs were built
  and verified; no annotators were available in the working
  environment and none were simulated. Synthetic/golden parity was
  repeatedly and explicitly distinguished from real-world accuracy.
- **Parity ≠ accuracy.** Python↔JS decision parity (Phases 14–21) proves
  the two implementations agree; it says nothing about agreement with
  human perception on real audio.
- **Python production detection stayed authoritative** throughout the
  browser-preview work; the browser preview shipped opt-in and off by
  default, never writes tags, and never replaced helper results.
- **E1 half-time swap timeline:** found and passed on an untouched
  validation partition in Detection Stage 6 (research only, not
  integrated) → research-only candidate with tests in Detection
  Stage 7 → present in production as `_apply_e1_swap` by Stage 11 /
  Phase 12, with the frozen confirmation recompute recorded as
  **129 → 153, 24/0, CI [15, 33]**.
- Confidence values throughout are scores, not calibrated
  probabilities; key detection refuses ambiguous/modal harmony rather
  than guessing (see `BPM_KEY_AUDIT.md` and `RELEASE_NOTES.md`).

---

## 1. Detection error analysis and Stages 5–11

### Stage 4 — `BMD_DETECTION_ERROR_ANALYSIS.md` (investigative, no production change)

- Supporting data retained in `evaluations/`: `bmd-detection-failures.csv`
  (**166 classified failures**: 162 key failures from the frozen holdout
  plus 4 synthetic BPM failures) and `bmd-detection-benchmark-summary.json`
  (metrics + bootstrap CIs). Findings in the original were labelled
  VERIFIED / LIKELY / UNCONFIRMED.
- Synthetic baseline reproduced: **BPM 48/52** (3 double-time, 1
  half-time), key failures concentrated in profile/chroma ambiguities —
  **parallel+fifth = 44 answered errors (VERIFIED)**, the largest
  answered error class.
- Experimental findings were isolated to tuning partitions and
  adoption was rejected where recorded (e.g. EDMA-on-Goertzel ≈ baseline
  (+2), rejected as designed). Failures degrade to "no tag", never to a
  failed download — a property the shipped code retains.
- Output was a ranked root-cause assessment, a prioritised roadmap,
  and the Stage 5 plan below.

### Stage 5 — `BMD_STAGE5_REPORT.md` (experimentation; no production change integrated)

- Method: one production decode per track over the **316-track tuning
  partition** (`tests/stage5_benchmark.py`); adoption bar pre-registered
  as paired-bootstrap CI on exact accuracy excluding 0 **and** no
  precision regression beyond noise, on tuning data only (2000 reps,
  seed 20261209). Raw rows were kept outside the repo; summaries are in
  `evaluations/stage5-*.{csv,json}`.
- Tuning baseline: primary exact **69.9%**, primary-or-alternative
  **87.1%** — a 17.2-pt gap that motivated, but did not justify, ranking
  changes.
- Verdicts: **R1 BPM alternative-ranking rules REJECTED** (all rules;
  e.g. contested-only swaps degraded primary exact to 14.7%);
  **R2 HPCP temporal pooling DEFERRED** (point-positive, CI includes 0 —
  POOL_MEAN−SHIP tuning **[−0.6, +7.3] pts**, POOL_MED and POOL_NOSUB
  also not adopted); **R3 confidence/gate recalibration NO CHANGE** (no
  dominant point); **R4 modal handling DEFERRED** (no validated
  discriminator); **R5 DnB chroma hardening REJECTED**.
- A single frozen holdout pass was made with the shipped detector as
  the candidate; the report disclosed that this partition was spent
  (previously used to select variant G) and must not be treated as
  untouched confirmation.
- Net production impact: zero. This "reject on evidence" pattern is the
  template later phases reused.

### Stage 6 (two documents — do not conflate)

**`BMD_STAGE6_REPORT.md` — Independent Validation & Next-Generation
Detection Research (no production change).** Independent confirmation
attempts on fresh/tiered corpora: **POOL_MEAN thirds pooling NOT
ADOPTED** (Tier-S exact null; tuning CI includes 0), POOL_MED rejected
(null on both partitions), BPM grid/kick/stability rerank rules
rejected (all harmful/null; kick anti-correlates), modal gap-refusal
and entropy-gate rules rejected (separate synthetic material only;
fail on real tuning audio), Temperley profiles rejected (−11 net on
tuning). A fresh Tier-R real corpus was **not obtained** — recorded as
a limitation; GTZAN limitations are discussed in the original.
Artifacts: `evaluations/stage6-*.{csv,json}`,
`evaluations/STAGE6_DATASET_METHODOLOGY.md` (retained in place).

**`DETECTION-STAGE-6.md` — Consolidated Results (2026-12-10)**
(RESEARCH / BENCHMARK / EXPERIMENTS / RESULTS / ROADMAP in one file).
The methodological post-mortem: earlier experiments mostly failed on
method — effects tested on the wrong corpus tier, rules pooled across
asymmetric buckets (asymmetry dilution: the pooled double+half swap
hit 112 tracks → 52.3%, CI [−24.4, −10.8]), and samples/labels too
small or noisy. **E1 (asymmetric BPM half-time swap) PASS** on the
untouched validation partition: **27 gained / 0 lost, CI [18, 37],
BPM exact 61.7% → 73.5%**, independently reproduced (reviewer APPROVE,
including CI endpoints and swapped-ID set). E4 (section-disagreement)
**FAIL** against its strict zero-loss conjunct (1 primary-only loss;
net +12, CI [5, 20] — the honest bar-fail was kept). E2 (cross-stretch
HPCP pooling) **not proven** (two distinct nulls, degenerate on excerpt
corpora). E3 (bass-root tonic rescue) **closed** (AUC 0.644 keys_txt /
0.521 store). Calibration skim was descriptive only, nothing fitted.
No production change; integration was explicitly awaiting maintainer
authorisation at that point.

### Stage 7 (two documents)

**`BMD_STAGE7_REPORT.md` — Real-World Corpus & Annotation
Infrastructure (no production change).** Built the real-world corpus
(**780 files kept outside Git**, SHA-256 manifest in the repo),
verified independence/non-overlap (`stage7-overlap-audit.json`), froze
partitions (dev 309 / tuning 316 / confirmation 241), reproduced the
baseline on the dev partition, and shipped the annotation tooling for
a human pass that had not yet happened. Artifacts retained:
`stage7-corpus-manifest.json`, `stage7-partition-manifest.json`,
`STAGE7_DATASET_METHODOLOGY.md` (in place).

**`DETECTION-STAGE-7.md` — Consolidated Report (2026-12-10).**
**Overall status PARTIAL**: every engineerable item complete; the one
unmet objective remained human annotation **collection (0)**.
Workstream A froze and re-verified the Stage 6 E1 result exactly and
built the research-only candidate `app/helper/bpm_experiment.py` with
**34 tests green** (12 mandated areas; independent boundary math at
the 1.4 threshold; forged-flag and huge-int defects D1/D2 found by the
test-writer and fixed). Generalisation was measured on dev-309 +
tuning-316 rows only; the validation partition stayed untouched.
Perceived-vs-catalogue tempo was recorded as unknown until human
labels exist. Workstream B added the annotation protocols (BPM §8,
key §9, quality §10 — retained in
`evaluations/STAGE8_ANNOTATION_GUIDELINES.md`) and a Playwright tooling
pilot. Workstream C preserved the key baseline (gates 0.05/0.015/0.45;
refusal is the verdict, not a fallback trigger). §E carried a separate
security track whose verdict **remained PARTIAL**: F-01/F-02/F-08
blocked on a user-executed credential rotation (see §3 below). Fresh
runs recorded: JS 135 pass / 0 fail, extension gate clean, PS harness
58/0, release-payload build with ZIG set PASS. No production detection
behaviour changed (`audio_core.py` byte-identical to HEAD at that
point).

### Stage 8 — `BMD_STAGE8_REPORT.md` (infrastructure complete; zero human annotations)

- Annotation system verified end-to-end (blind tool, calibration mode,
  adjudication, conflict-aware import, validated schema, insufficient-
  data guards, partition-locked benchmark) with **0 human annotations
  existing**; empirical agreement correctly reported as *pending*.
- Reference-tier comparison over 780 tracks (`keys_txt` analyst labels
  vs Beatport store metadata) characterised the systematic convention
  difference (analyst minor vs store major); which convention matches
  listening evidence was left explicitly to the pending human pass.
  Detector evaluation artifact records `pending_human_annotations`
  with 0 labelled tracks. Confirmation-partition protection and
  production integrity were verified; no production code changed.

### Stage 9 — `BMD_STAGE9_REPORT.md` (execution attempt; zero collected)

- Everything completable without humans was completed and verified;
  all human-dependent results stayed pending (**0/200**, 200 selected,
  none annotated; no annotators simulated).
- The **219 parallel conflicts** were characterised further: all 219
  parallel disagreements run the same direction (analyst = minor vs
  store = major, same tonic) — a systematic convention difference,
  recorded in `evaluations/stage9-reference-tier-comparison.json`.
  Both tiers were preserved unmerged with the human tier pending.
- A 2026-12-10 verification addendum re-ran Stage 9 honestly (including
  disclosure that checkpoint-state diffs vs HEAD `9416491` predated the
  stage, not caused by it).

### Stage 10 — `BMD_STAGE10_REPORT.md` (programme fully prepared; zero collected)

- "Software completed ≠ human work completed" is the headline.
  Added the calibration gate `tests/stage10_calibration.py`: PASS
  requires **≥11/12** completed (fixtures: perfect PASS, wrong-tempo
  FAIL, main-batch rows ignored). Agreement still refuses below 10
  paired tracks; evaluation stayed `pending_human_annotations`.
- Recorded at this stage: JS suite **135/135 pass**, Playwright UI
  smoke pass.

### Stage 11 — `BMD_STAGE11_REPORT.md` (persistent workspace built; BLOCKED on human availability)

- Persistent annotation workspace built and hash-verified: 200 main
  batch MP3s staged from the 780-file corpus into a sibling folder
  **outside Git (278 MB, not committed)**, 200/200 hash-equal to the
  manifest, calibration 12/12 "verified", manifests 3/3.
- Roles/onboarding documented but **not staffed**; pilot/main batch
  defined, not started; agreement/adjudication/detector-vs-human
  correctly gated pending. E1 confirmed intact in production
  (`_apply_e1_swap`, frozen recompute unchanged).
- Fresh runs recorded: full Python **515 OK (15 skipped)** — explicitly
  superseding an earlier "509 passed" baseline — JS **135/135 pass**,
  Playwright persistent-dir UI load pass. Human progress unchanged:
  **0/200**.

### Stage 9+10 combined — `BMD_STAGE9-10_COMBINED_REPORT.md` (pure duplicate)

Verbatim concatenation of the Stage 9 report (with addendum) and the
Stage 10 report under dividers; its own header states both sources are
preserved unchanged alongside it. Verified byte-for-byte as a
concatenation during the 2026-12-12 cleanup and **deleted as a pure
duplicate**; both constituent reports are summarised above.

---

## 2. Phases 12–22

### Phase 12 — `BMD_PHASE12_REPORT.md` (two small production fixes; thresholds rejected)

Production changes were confined to `app/helper/audio_core.py`:

1. **Non-finite audio robustness (bug fix).** Probe evidence: one `Inf`
   sample crashed BPM with `ZeroDivisionError` in `_aggregate_windows`
   (cluster weight 0), which in production would have silently dropped
   *both* tempo and key tags via the blanket `except`; NumPy-array
   input crashed `detect_bpm_detailed` on truth-value ambiguity; key
   fallback scored overflowed/NaN blocks into arbitrary keys instead
   of refusing. Fixes add `_all_finite()` refusal-preserving guards
   (non-finite windows behave like silence), drop non-finite segments
   in `detect_key_segments`, and make length guards array-safe —
   pinned by `tests/test_phase12.py` (7 tests).
2. **Camelot wheel metadata (additive).** New `camelot_key()` emits the
   canonical wheel code as an **additional** `camelot` field alongside
   unchanged `TKEY`/`INITIALKEY` values.

Baseline (synthetic audit, deterministic generator as truth):
**BPM 48/52, KEY 36/36**; frozen E1 recompute **129 → 153, 24/0,
CI [15, 33]**. Threshold/genre tuning, confidence recalibration, and
joint BPM+key fusion were investigated and rejected/deferred
explicitly for lack of human labels (still 0/200) — tuning on synthetic
labels would have been evidence-free. JS suite recorded 135/135 pass.

### Phase 13 — `BMD_PHASE13_REPORT.md` (cleanup; no behaviour change)

Two measured optimisations (compact decode storage; faster finite
scan) plus one dead import removed; synthetic audit case-for-case
identical before/after. Investigated-but-deliberately-unchanged
findings and prioritised remaining debt are in the original (recoverable
from git). Recorded runs: full Python **534 OK (15 skipped)**, JS
**135/135 pass**. The Phase 14 shared-audio-core proposal was written
here and later implemented as Phase 14 (see `ARCHITECTURE.md`).

### Phase 14 — `BMD_PHASE14_REPORT.md` (shared audio core foundation)

Foundation, not a detector rewrite: deterministic **golden fixtures**
(64 cases; 16-bit PCM mono WAV @ 8000 Hz + `golden.json` — the fixtures
and their `tests/fixtures/golden/README.md` were **retained in place**,
regeneration pinned byte-for-byte by `tests/test_phase14.py`), a typed
Python facade, and an isolated JS prototype with parity measured.
Native host stayed authoritative; no runtime switching; no detector
behaviour change. Recorded: JS **141/141 pass** (135 + 6). Parity
proven only on synthetic golden material (0 human labels).

### Phase 15 — `BMD_PHASE15_REPORT.md` (validation-first; still 0/200)

Persistent corpus re-verified (200/200 MP3s), annotation/adjudication
readiness confirmed, evaluation correctly `pending_human_annotations`,
and **real-audio cross-runtime parity measured** on the ffmpeg path
with **0 decode failures** (labels not required for parity). No
detector code or thresholds changed. Recorded: JS **141/141 pass**.
Exact remaining human work was listed (calibration PASS ×2 → 10-track
paired pilot → agreement review) and remains the standing requirement.

### Phase 16 — `BMD_PHASE16_REPORT.md` (campaign activation attempted; BLOCKED at 0/200)

- Recruitment/onboarding materials delivered (retained in
  `evaluations/annotation_campaign/`); pilot/main campaign blocked on
  annotator availability.
- **Calibration rule change (WP2):** qualification became **two
  successful passes** (`qualified` iff ≥2 PASS attempts;
  `--require-passes 2` default in `tests/stage10_calibration.py`,
  `--require-passes 1` reproduces the old single-pass behaviour;
  attempts never merge). A discrepancy with Stage 11's one-PASS-plus-
  retest policy was handled openly in the report.
- WP5 investigations ran on existing real-audio data with **no tuning
  implemented**; ranked candidates were gated out (none implemented).
  `tests/test_phase16.py` 7 OK recorded; JS 141/141 unchanged.

### Phase 17 — `BMD_PHASE17_REPORT.md` (HPCP refusal experiment; campaign still BLOCKED)

Campaign activation and the HPCP-refusal recovery experiment were
completed as experiments; human campaign counters verified exactly 0
(annotators 0, passes 0, pilot 0/10, records 0/400, adjudications 0).
The reproducible 200-track experiment recorded, among its variants,
**B — unconditional Goertzel fallback: 170/200 (85.0%)** in its
coverage table; **no production policy changed** and no accuracy claim
was made without human labels (denominators zero throughout). E1
behaviour was analysed descriptively only. Recorded runs: Python
**554 OK (15 skipped)**, JS **141/141 pass**.

### Phase 18 — `BMD_PHASE18_REPORT.md` (full-pipeline parity; Python authoritative)

The JS prototype completed the full production BPM pipeline
(slicing → aggregation → E1) and HPCP Policy A key detection, verified
**decision-identical to Python on the 52-case golden set and on all
200 real persistent tracks**: BPM agreement **200/200** (including
refusals), key agreement **200/200** (including 57 refusals
reproduced), 200/200 scored, 0 decode failures, window sections
200/200 identical. Classification vocabulary (9 mismatch classes) and
the three contract/architecture docs are pinned by
`tests/test_phase18.py` and were **retained in place** under
`evaluations/phase18/`. Policy B/C remained experimental and
unpromoted. Recorded: JS **145/145 pass** (141 + 4).

### Phase 19 — `BMD_PHASE19_REPORT.md` (first browser execution path; decode ≠ decision-equivalent)

Worker pipeline proven end-to-end in Chromium, but at Phase 19
measurement **browser decoding was not decision-equivalent to ffmpeg
decoding** (downstream window-BPM agreement **11/30** on identical
files) — hence browser analysis stayed preview-only behind an
off-by-default flag. *Superseded explanation:* Phase 20 showed most
of that gap was a span mismatch (browser first-30 s vs Python's
truncated last-50 s windows), not the decoder — see Phase 20 below;
the 11/30 figure must not be quoted without that correction.
Preprocessing/worker contracts and extended-golden report are retained
under `evaluations/phase19/` (the preprocessing contract is cited from
`app/extension/audio/audio_preprocess.js`). Recorded runs: Python
**561 OK (15 skipped)**, JS **151/151 pass**, corpus integrity 212/212,
progress still 0/200.

### Phase 20 — `BMD_PHASE20_REPORT.md` (decode equivalence; production truncation bug found and fixed)

- **Divergence isolation (Experiments A/B/C):** A — decoder ≈ innocent
  (identical sample counts 60/60, RMS ratio median 0.9999; PCM bytes
  never identical, float rounding only). B — downmix choice is not the
  driver (level-normalising detectors). C — resampler response is the
  remaining flip driver (Offline 24/30, linear 24/30, windowed-sinc
  28/30 vs the then-current Python window).
- **Production bug (the one production-code change):**
  `helper.command` capped binary stdout at 1,600,000 bytes (~50 s)
  while `decode_mono` requests up to 120 s (3,840,000 bytes), so
  analysis silently received the **last** 50 s instead of the
  documented opening stretch (all 200 Phase 18 reference segments were
  exactly 400,000 samples — the truncated tail). The cap is now derived
  from the decode constants (`DECODE_SECONDS*DECODE_RATE*4`). This is
  the "binary-cap correction" carried into the 2.7.1 release notes:
  on re-downloads, **BPM changed on 49/200, key on 93/200, E1 flips
  on 19** (quantified fully in Phase 21); no thresholds changed.
- With a matched deterministic (windowed-sinc) JS preprocessing path,
  measured agreement through *different* decoders reached **198/200
  BPM + 200/200 key** decisions; the flag-gated extension preview was
  integrated on that evidence. WASM FFmpeg was evaluated and not
  adopted; WebCodecs was blocked (no browser MP3 decode path recorded).
  Recorded: JS **159/159 pass** (one mid-phase CRLF-vs-LF kernel-file
  failure was found and fixed during the phase).

### Phase 21 — `BMD_PHASE21_REPORT.md` (cross-browser + span-migration audit)

- Cross-browser decode on the 30-track harness path: Chromium and
  Firefox measured (downstream agreement Chromium **24/30**, Firefox
  **28/30** — pinned in `tests/test_phase21.py`); Playwright WebKit has
  no `OfflineAudioContext`, so WebKit is **unavailable, not a Safari
  claim**.
- **Decode-span migration audit (200 tracks):** span-affected
  **200/200**; the Phase 20 fix changed **BPM 49, key 93, E1 flips 19**,
  refusal losses 0 — span only, detectors identical. Release
  documentation was updated to disclose this; human campaign made
  executable-by-handoff. Recorded: JS **159/159 pass**, extension gate
  clean. Human labels remained 0/200; accuracy remained unvalidated.

### Phase 22 — `BMD_PHASE22_REPORT.md` (activation package + dry run; recruitment externally blocked)

- Coordinator handoff and recruitment materials completed
  (`evaluations/phase22/`, retained in place); **no messages sent,
  none claimed**.
- Annotation workflow **dry-run on synthetic data in isolation**:
  calibration A PASS×2 → qualified; B FAIL→PASS→PASS → qualified
  (retest preserved, attempts never merged); adjudication handled
  1 resolved + 1 unresolved with originals preserved; contamination
  guard proved real campaign progress byte-identical and no repo inbox
  created (`tests/test_phase22.py` pins `unique_tracks_annotated == 0`).
- Browser availability re-verified (Chromium/Firefox harness 28/30;
  WebKit blocked at API level — no Safari claim). Five separate
  release-gate verdicts recorded in `evaluations/phase22/release-gate.md`
  (human evaluation ❌ blocked; broader-distribution readiness ❌ not
  ready without human-labelled accuracy). Recorded: JS **159/159
  pass**. Phase 22 explicitly did not claim scientific validation.

---

## 3. Engineering Intelligence track (Stages 1–4.1; agent/tooling infrastructure)

Consolidated from `ENGINEERING-INTELLIGENCE-FINAL-REPORT.md` and
`ENGINEERING-INTELLIGENCE-HANDOVER.md`. This was a separate
development-infrastructure cycle (agents, skills, MCP servers,
benchmarks of the agent workflow itself), not detector work.
Status vocabulary used there: *Verified complete / Complete with
limitations / Blocked by user action / Not implemented / Not
independently verified.*

- **Delivered:** expanded agent set (incl. test-writer, security-
  auditor, code-reviewer, performance-engineer roles), global + BMD
  skills, skill validator (**14/14 PASS** at close-out), MCP
  integration verification, knowledge base, dashboard tooling,
  regression-pattern register, and agent-workflow benchmark harnesses
  (Phases 2/2.1 and Stage 4.1: n=1 then n=3 runs over synthetic
  fixtures; 15/15 task-runs checker-pass first-pass cumulatively in
  Phase 2.1, reported per task with no aggregate score, and with
  disclosed checker-hardening corrections after review).
- **Security findings carried as blocked on user action** (Stage 3
  §S3-08, runbook in the Stage 3 changelog at that time):
  **F-01 (P1)** plaintext fine-grained GitHub PAT in local config;
  **F-02 (P1)** credential-manager bypass route; **F-08 (P2)** GitHub
  MCP operational-but-BLOCKED-token. F-03/F-04/F-05/F-07 were recorded
  CLOSED by prior auditor verdicts. These items require a **user-
  executed rotation to least-privilege credentials**; nothing in this
  repository records that rotation as executed, and the later release
  work (Phases 27/35 security reviews: no new high findings; Phase 27
  SSRF allowlist hardening in `scripts/sigstore_verify.py` retained
  with regression test) did not close them. Treat F-01/F-02/F-08 as the
  standing open security actions until the owner confirms rotation.
- **Handover/freeze guidance:** keep the agent/skill/MCP infrastructure
  as-is unless a concrete requirement justifies change; nobody
  approves their own work (security review mandatory on trust
  boundaries); debugger workflow is reproduce → root cause → minimal
  fix; report only test results actually run; a skip is never a pass.
  Stage 3 was never formally accepted because of F-01/F-02/F-08.
- Limitations recorded then and still relevant: worktrees unsafe
  without a commit baseline (single-writer rule used instead), clean-
  VM installer cycle blocked (no VM — see Phase 35/36 below),
  `music_metadata.py` network paths untested by design, no Sentry
  project for BMD, human annotations 0/200 (detection track).
- Close-out counts recorded in the FINAL-REPORT (Py 479/20 skipped,
  JS 135/0, PS 58/0) are **superseded** by the later phase counts
  quoted above and in Phase 35 (Py 590 OK, JS 159/159).

Agent-configuration files under `.agents/` are local tooling state,
were out of scope for the 2026-12-12 documentation cleanup, and are
not summarised here.

---

## 4. Release track (Phases 23–36) — where the record now lives

Release-v2.7 track documents were **not** consolidated into this file
(except the archive locations below); they remain in
`evaluations/release/` alongside `artifact-manifest.json`, `dist-rc/`
artifacts (whose bytes/hashes this cleanup did not touch), and the
Phase 35/36 evidence directories. Verbatim archive copies of the
superseded 2.7.0-RC user documents and of the untracked Phase 26–36
reports now live under `docs/history/` — see
[`docs/history/README.md`](README.md) for the map.

- **Phase 23 (retained in place):** `initial-audit.md`,
  `RC-READINESS-REPORT.md` (verdict in that report: NOT READY at
  2.7.0 because 2.7.0 was already published — the version blocker),
  `dependency-audit.md`, `licensing-audit.md`, `security-audit.md`,
  `installer-validation.md`, `brave-integration-report.md`. Tests
  recorded there: Python 589 OK (14 skipped), JS full pass, extension
  gate clean, isolated-Brave extension load pass, golden regeneration
  64 cases / 0 differing.
- **Phase 24 (retained in place):** `PHASE-24-REPORT.md` — 2.7.1
  preparation; FFmpeg GPL LICENSE/README began installing with the
  tools (`tools/licenses/`); reproducible byte-identical rebuild
  verified; artifacts hashed in `artifact-manifest.json`.
- **Phase 25 (retained in place):** `PHASE-25-REPORT.md` — independent
  final audit at 2.7.1: suites pass in the pinned environment,
  artifacts hash-match the manifest and rebuild byte-identically,
  working tree secret-clean; exact proposed commit boundary recorded
  (historical at this point — see Phase 34).
- **Phases 26–34 — Mimosa git-gate saga (archived verbatim to
  `docs/history/release/`, with `MIMOSA-VENDOR-ISSUE.md`):** the
  reviewed release commit was repeatedly force-blocked by the Mimosa
  ZCode plugin's git gate on findings independently triaged in code as
  false positives (incl. list-form `subprocess.run` argv in
  `scripts/sigstore_verify.py`, which received one genuine SSRF
  hardening in Phase 27 while the gate still blocked). Sequence of
  verdicts: 26 COMMIT BLOCKED (technical) → 27 investigation, no retry
  → 28 BLOCKED — owner configuration unsupported (no repo-scoped
  baseline mechanism reaches the gate) → 29 WAITING FOR OWNER
  COMMIT-EXCEPTION APPROVAL (vendor escalation drafted, not sent) →
  30 one authorised attempt FAILED (9 high / 3 medium / 24 low,
  force-blocked; staged set preserved) → 31 vendor/ZCode-settings
  analysis, exact owner decision requested → 32 warn-mode attempt
  FAILED identically (gate does not honour warn/ask downgrade in this
  host) → 33 **MIMOSA REMOVED** (owner-authorised complete uninstall;
  intentionally preserved items recorded in the report) → 34
  post-removal verification **READY AND COMMITTED LOCALLY** (the local
  commit lineage that leads to current HEAD `e9f4580`, BMD 2.7.1; no
  `--no-verify` or bypass was used at any point).
- **Phase 35 (archived verbatim to `docs/history/release/`; evidence
  in `evaluations/release/phase35-evidence/`):** **Verdict D. BLOCKED**
  — infrastructure, not defects. Executed and passing: Python
  **590 tests OK**, JS **159/159**, both installers `//SELFTEST` PASS,
  isolated-profile real-Brave extension load PASS (preview unchecked
  by default), security review PASS (no new findings), DB safety
  PASS. Blocked for lack of a disposable Windows environment: clean
  real-binary online/offline install, real upgrade, matching-ID
  native-host E2E, real uninstall. Artifact SHA-256s matched
  `artifact-manifest.json` exactly (table in the report).
- **Phase 36 (archived verbatim to `docs/history/release/`; evidence
  in `evaluations/release/phase36-evidence/`):** **Verdict D. BLOCKED —
  environment or authorisation required.** This machine *can* run
  Windows Sandbox (Windows 11 Pro, firmware VT-x on, SLAT present,
  disk ample) but the Sandbox/Hyper-V features are not enabled;
  enabling needs elevated PowerShell + reboot, both explicit owner-
  approval stops. A ready-to-run `.wsb` + in-sandbox driver was
  prepared and all artifact hashes verified pre-transfer; **no system
  changes were made**. Standing unblock path: owner enables Windows
  Sandbox (+ reboot), then run the prepared workflow before any
  tag/push/release.
- **Superseded 2.7.0-RC user docs (archived verbatim to
  `docs/history/release-2.7.0-rc/`):** `INSTALLATION.md`,
  `RELEASE_NOTES.md` (2.7.0-RC candidate), `KNOWN_ISSUES.md`. Current
  user-facing equivalents are [`app/README.md`](../../app/README.md)
  (installed with the app; canonical install/options/troubleshooting),
  root [`RELEASE_NOTES.md`](../../RELEASE_NOTES.md) (2.7.1), and
  `CHANGELOG.md`. Status of the archived KNOWN_ISSUES items: #1
  (2.7.0-already-published version blocker) resolved by shipping the
  candidate as tree-version 2.7.1; #7 (CI observations) resolved —
  `.github/workflows/ci.yml` now pins Playwright 1.66.0 and globs
  `tests/js/*.test.js`; #2/#3/#4/#6/#10 remain the standing disclosed
  limitations carried in `RELEASE_NOTES.md`/`README.md` (unsigned
  installer, BPM/key not human-validated with the 49/200 + 93/200
  binary-cap delta, experimental Chromium-evidence-only preview,
  clean-VM not re-run, Win7/32-bit refused); #5 (no global Brave+
  re-test that phase) superseded by later isolated-Brave tests but
  the matching-ID native-host E2E remains blocked per Phase 35; #8
  (loopback-HTTP test carve-out in `check_url`) still present by
  design (production lock is HTTPS + hash-pinned) and recorded again
  in Phase 35's security table; #9 (permissive-tool license texts not
  bundled; only FFmpeg GPL text is) was addressed in Phase 2: setup now
  ships `THIRD-PARTY-NOTICES.txt` and `FFmpeg-SOURCE-OFFER.txt` under
  `tools/licenses/` — see `SECURITY.md` and
  `docs/release/PHASE_2_REMEDIATION_REPORT.md` (FFmpeg conveyance/source
  sufficiency remains flagged there for maintainer/legal confirmation).

### Current release documentation (verified 2026-12-12)

- Tree version is **2.7.2** (`VERSION`, builder version gate in
  `scripts/build_release.py` — see `DEVELOPMENT.md`).
- **2.7.1 was published on 2026-12-12** (tag `v2.7.1` → `0ed142c`; it does not
  contain the shadow-host button fix committed later that day). 2.7.2 was
  prepared afterwards (Phase 2 remediation) and is not published yet; the
  root `README.md` download links pin the 2.7.2 candidate.
- `evaluations/release/artifact-manifest.json` and
  `evaluations/release/dist-rc/SHA256SUMS.txt` agree with each other
  and with the dist-rc files for the 2.7.1 candidate (online/offline
  Setup, extension zip, `Application.zip`, `Setup.ps1`), **unsigned**.
  This cleanup changed no shipped file, so those hashes were not
  invalidated; `app/README.md` bytes in particular are unchanged.
- Release instructions live in one place only: `DEVELOPMENT.md`
  (build) + root `README.md` §Releasing. Do not publish/tag/upload
  without explicit maintainer authorisation.

---

## 5. Evidence map (former file → retained evidence)

| Former root file | Summarised in | Retained evidence (unchanged locations) |
| --- | --- | --- |
| `BMD_DETECTION_ERROR_ANALYSIS.md` | §1 Stage 4 | `evaluations/bmd-detection-failures.csv`, `bmd-detection-benchmark-summary.json`, `giantsteps_results600.*` |
| `BMD_STAGE5_REPORT.md` | §1 Stage 5 | `evaluations/stage5-*`, `tests/stage5_benchmark.py` |
| `BMD_STAGE6_REPORT.md` | §1 Stage 6 | `evaluations/stage6-*`, `STAGE6_DATASET_METHODOLOGY.md`, `tests/stage6_*` |
| `DETECTION-STAGE-6.md` | §1 Stage 6 | frozen artifacts under `evaluations/stage7-*`/`stage8-*`, `tests/audit_bpm_key.py` |
| `BMD_STAGE7_REPORT.md` | §1 Stage 7 | `evaluations/stage7-*`, `STAGE7_DATASET_METHODOLOGY.md`, `tests/stage7_*`, `stage7_annotate.html` |
| `DETECTION-STAGE-7.md` | §1 Stage 7 | `app/helper/bpm_experiment.py` (research-only), `tests/test_bpm_e1_candidate.py` |
| `BMD_STAGE8_REPORT.md` | §1 Stage 8 | `evaluations/stage8-*`, `STAGE8_ANNOTATION_GUIDELINES.md` (in place), `tests/stage8_*`, `stage8_annotate.html` |
| `BMD_STAGE9_REPORT.md` | §1 Stage 9 | `evaluations/stage9-*`, `tests/stage9_*` |
| `BMD_STAGE10_REPORT.md` | §1 Stage 10 | `evaluations/STAGE10_ANNOTATION_PLAN.md` (in place), `tests/stage10_*` |
| `BMD_STAGE11_REPORT.md` | §1 Stage 11 | `evaluations/annotation_campaign/` (in place), `tests/stage11_workspace.py` |
| `BMD_STAGE9-10_COMBINED_REPORT.md` | §1 (pure duplicate, deleted) | — (constituent reports above) |
| `BMD_PHASE12_REPORT.md` | §2 Phase 12 | `tests/test_phase12.py` |
| `BMD_PHASE13_REPORT.md` | §2 Phase 13 | `tests/` suites as recorded (534 OK) |
| `BMD_PHASE14_REPORT.md` | §2 Phase 14 | `tests/fixtures/golden/` (+ README, in place), `tests/test_phase14.py` |
| `BMD_PHASE15_REPORT.md` | §2 Phase 15 | `evaluations/real-audio-parity-report.json`, `tests/test_phase15.py` |
| `BMD_PHASE16_REPORT.md` | §2 Phase 16 | `evaluations/phase16-investigations.json`, `tests/test_phase16.py` |
| `BMD_PHASE17_REPORT.md` | §2 Phase 17 | `evaluations/phase17-hpcp-experiment.json`, `tests/test_phase17.py` |
| `BMD_PHASE18_REPORT.md` | §2 Phase 18 | `evaluations/phase18/` (in place; pinned by `test_phase18.py`), `tests/test_phase18.py` |
| `BMD_PHASE19_REPORT.md` | §2 Phase 19 | `evaluations/phase19/` (in place), `tests/test_phase19.py` |
| `BMD_PHASE20_REPORT.md` | §2 Phase 20 | `evaluations/phase20/`, `evaluations/phase19/worker-contract.md`, `tests/test_phase20.py` |
| `BMD_PHASE21_REPORT.md` | §2 Phase 21 | `evaluations/phase21/` (in place), `tests/test_phase21.py` |
| `BMD_PHASE22_REPORT.md` | §2 Phase 22 | `evaluations/phase22/` (in place), `tests/test_phase22.py` |
| `ENGINEERING-INTELLIGENCE-FINAL-REPORT.md` | §3 | agent/skill records in git history; `.agents/` is local untracked tooling state (out of scope) |
| `ENGINEERING-INTELLIGENCE-HANDOVER.md` | §3 | as above |

Citations to a former filename anywhere in retained documents (notably
`BPM_KEY_AUDIT.md`, which cites `BMD_PHASE12…22_REPORT.md`,
`BMD_STAGE7/9/10/11_REPORT.md`, and `DETECTION-STAGE-6.md`) resolve
through this map to the section above. `CHANGELOG.md` entries for old
versions that mention long-gone paths (e.g. `docs/INSTALLATION.md`,
`BUILDING.md` in the 2.x entries) are historical text and were left
unchanged.
