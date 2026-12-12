# BMD Stage 11 Report — Human Validation Campaign & Ground-Truth Acquisition

*Operational outcome: **the persistent annotation workspace is built, all
campaign audio is staged and hash-verified, and onboarding/calibration/pilot
procedures are documented — with zero human annotations collected** (no
annotators are available in this environment, and none were simulated).
Software completed ≠ human work completed. No production detection code
changed; no commits/tags/pushes.*

## 1. Starting Git state

HEAD `9416491` on `main`; uncommitted Stage 6–10 tree preserved (incl.
`BMD_STAGE9-10_COMBINED_REPORT.md`). Stage 9/10 files verified present;
progress 0/200; E1 intact (3 `_apply_e1_swap` refs; recompute unchanged
129→153, 24/0, CI [15,33] from Stage 10 verification). Confirmation (241)
untouched.

MCP actual use: **Serena** over HTTP MCP (initialize → instructions → REPL
symbol lookup: `detect_key_segments` at `audio_core.py:1017`); in-app
connector unavailable; no restart. **Playwright** used for UI smoke.
Context7/Sentry/GitHub MCP not needed.

## 2. Persistent audio preparation & hash verification (Phase 1) — DONE

New tool `tests/stage11_workspace.py` stages audio into durable locations
and verifies SHA-256 at source, destination, and against the manifests.
Sources in `%TEMP%` were read/hashed only — never moved, renamed, or deleted.

| Set | Source (%TEMP%, preserved) | Destination | Result |
|---|---|---|---|
| Calibration WAVs ×12 | `bmd-stage6-corpus/` | `evaluations/annotation_campaign/calibration/` (in repo, ~8.5 MB) | 12/12 staged, then 12/12 verified on re-run |
| Main MP3s ×200 | `bmd-stage7-corpus/` (780 files) | `../annotation_campaign/audio/` (sibling of repo, **not in git**, 278 MB) | 200/200 staged (hash == manifest), then 200/200 verified |
| Manifests ×3 | `evaluations/` | `annotation_campaign/manifests/` | 3/3 staged + verified |

Per-file statuses/hashes: `evaluations/annotation_campaign/reports/integrity-report.json`.
Rules enforced in code: corrupt source (hash ≠ manifest) is not staged;
a differing pre-existing destination is a `conflict` and is never overwritten;
re-runs are idempotent (`verified`). Unit-tested (`test_stage11.py`, 6 units)
including tamper/conflict/missing cases.

## 3. Roles, onboarding, independence (Phase 2) — DOCUMENTED, NOT STAFFED

`evaluations/annotation_campaign/README.md` defines: coordinator (files/ingest,
never edits labels), Annotator A and B (different people, separate
browser profile/machine, pseudonymous IDs), independent adjudicator (never
adjudicates own tracks); explicit stop-rule if fewer than 3 distinct people
are available (no independence claims); launch steps for the persistent
workspace; blindness rules; data-handling rules.
**Actual staffing: none.** No annotator or adjudicator has been recruited or
onboarded in this environment.

## 4. Calibration (Phase 3) — PREPARED, NOT EXECUTED BY HUMANS

Gate (`stage10_calibration.py`, unchanged): ≥11/12 completed, ≥10 BPM
within 2%, ≥10 tonic, ≥9 mode, per annotator. Retest policy now documented
in the campaign README: one retest after ≥7 days + guideline re-read, both
attempts preserved in the inbox, retest flagged (same-track answers were
revealed in attempt 1, weakening retest evidence); second FAIL = not
qualified, recruit a replacement — gate is never lowered. Calibration
records are distinguishable by `s6-*` track IDs and scored only from the
annotator's own export. **Human calibration completions: 0. Gate results: none.**

## 5–6. Pilot & main batch (Phases 4–5) — DEFINED, NOT STARTED

Pilot = first 10 batch-1 tracks: `103857, 997069, 6235742, 4299047, 868240,
2047805, 3139360, 5622199, 4510650, 4805277`. Main target unchanged:
400 records (200 × 2). Ingest cadence (export per session → SHA-256 backup
→ validate → ingest → manifest check → progress snapshot) is implemented
and unit-tested (Stage 10). **Human records collected: 0.** No pilot
agreement exists to review; the stop/rollback procedure (halt, root-cause,
new guideline version, preserve submissions, documented re-annotation
decision, repeat pilot) is documented in the campaign README.

## 7. Ingest/backup integrity

Stage 10 ingest remains the path: SHA-256-named never-overwrite backups in
`evaluations/annotations-inbox/`, append-only manifest, invalid records
counted never edited. Campaign audio integrity: §2 above (212/212 files
verified on re-run). No annotation exports exist to ingest yet.

## 8–9. Agreement, adjudication, detector-vs-human (Phases 6–8) — PENDING, CORRECTLY GATED

Paired tracks 0 → agreement refuses (<10 guard); adjudicated 0; detector
evaluation `pending_human_annotations`, 0 labelled tracks. No human-vs-detector
number is claimed for perceived tempo, store BPM, or key. The adjudication
workflow (originals preserved, reasoning/confidence/unresolved required) is
ready for real disagreements (Stage 9/10 synthetic E2E).

## 10. Dataset limitations (unchanged, tracked)

219-track parallel-tier split unadjudicated; modal flavour 11 corpus-wide
(≥40 target) and only 2 in the selected 200; genre cells 6–17 (DnB 14);
store-BPM coverage partial by design. Extension batch path documented
(339 unselected dev+validation, confirmation excluded, original 200 intact).

## 11. Tests

- `test_stage11.py`: 6 new units OK (staging, verify, missing/corrupt/
  conflict handling, report counts).
- Full Python suite: **515 OK (15 skipped)** (Stage 10's 509 + 6).
- JS suite: **135/135 pass**.
- Playwright smoke: blind UI loads from local server, no new console errors
  (1 pre-existing favicon 404).

## 12. Outstanding human tasks (exact)

1. Recruit Coordinator + Annotator A + Annotator B + independent Adjudicator
   (≥3 distinct people for A/B/adjudicator roles).
2. Each annotator: calibration (12) → gate PASS (retest policy above).
3. Pilot: both annotators independently label the 10 pilot tracks →
   agreement review at the QC checkpoint.
4. Main campaign: 400 records with per-session export + ingest cadence.
5. Adjudication of all disagreements; then separated detector-vs-human
   evaluation (perceived / store / key).

## 13. Stage 12 recommendation

Staff humans; change no algorithms. First Stage 12 milestone remains
**10 paired pilot tracks with real submissions and a quality-reviewed
agreement report** — then, and only then, continue the 200-track campaign.

## Re-issue verification addendum (2026-12-10, second Stage 11 prompt)

This stage was re-issued with a restated roadmap (Stage 12 = human-evidence
algorithm work, Stage 13 = cleanup, Stage 14 = shared Audio Core, Stage 15 =
docs, Stage 16 = performance/hardening, Stage 17 = release). Verified against
the live repository rather than assumed:

- **Git:** HEAD `9416491`, Stage 6–10 tree intact; the restated prompt's
  "509 passed" baseline is superseded by this stage's own run (515, §11/§14).
- **Persistent audio re-verified:** `stage11_workspace.py` re-run →
  calibration 12/12 `verified`, main 200/200 `verified`, manifests 3/3
  `verified` (212/212). `%TEMP%` originals still untouched.
- **Workflow uses persistent copies (proven):** annotation UI copied into the
  sibling persistent audio dir and served from there — page HTTP 200, track
  MP3 served HTTP 200, Playwright load OK (only the pre-existing favicon 404).
  This is the launch shape documented in `annotation_campaign/README.md`.
- **Serena (semantic, this run):** symbol overview of
  `stage9_human_evaluation.py`; **references** for `bpm_from_segments`
  resolve to `helper.py:727` (production consumes the E1-swapped detail —
  impact chain intact); memories listed. No native connector; no restart.
- **Docs vs implementation:** guideline version `bmd-annotation-guidelines-v2`
  is identical in the UI constant and the guidelines header (test-pinned);
  ingest/calibration/agreement/evaluation/closeout CLIs verified by their
  unit suites. No discrepancies found beyond the superseded 509 count above.
- **Human progress: unchanged — 0/200, calibration 0, pilot not started**
  (Phase 6 of the re-issue requires both annotators PASS first; no annotators
  are available in this environment).

**Stage 11 completion status: BLOCKED on human availability** (criteria 2–8
of §14 all require real annotators/adjudicator). Criteria 1 (persistent audio
verified/traceable), 9 (limitations documented), and 10 (tests pass, §14) are
met. Nothing in Stages 12–17 was begun, per instructions.

## 14. Tests (re-issue run)

- Targeted: test_stage11 6 OK, test_stage10 11 OK, test_stage9 19 OK,
  test_stage8 15 OK.
- Full Python suite: **515 OK (15 skipped)** (re-run this pass, 175 s);
  JS suite: **135/135 pass**.
- Playwright: persistent-dir UI load pass (above).
