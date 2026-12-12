# Human Campaign Readiness (Phase 21 WP4)

*Status: BLOCKED on people only. Everything executable without annotators is
verified current below. No records exist; none were manufactured.*

## Verified current

- Corpus: 200 tracks + 12 calibration WAVs persistent and hash-verified
  (212/212, `integrity-report.json`); 0 tracks annotated, 0 calibration,
  0 adjudications (re-read from artifacts this phase; no inbox directory).
- Tooling: blind UI (flag-gated preview is separate), two-pass calibration
  scorer, ingest with SHA-256 append-only backups, closeout progress
  (0/1/2+ annotators, requiring/fully adjudicated), agreement guards,
  adjudication validation — all unit-tested (suites green, Phase 21 run).
- Documents: HANDBOOK / RECRUITMENT / HANDOFF / campaign README all current
  with the two-pass rule and exact commands. A coordinator with no repo
  knowledge can execute from HANDOFF.md alone.

## Minimum external resources to start

1. Human coordinator (sends briefs, runs ingest/closeout; never edits labels).
2. Annotator A and Annotator B — two different people, separate browsers.
3. Adjudicator — third person (never adjudicates own tracks).
4. One machine/browser per annotator + the persistent audio directory.

## First-session procedure (per annotator)

1. Read guidelines v2 (`STAGE8_ANNOTATION_GUIDELINES.md`).
2. Calibration attempt 1: 12 Tier-S tracks in calibration mode → export JSON →
   send to coordinator same day.
3. Coordinator ingests + gates; annotator repeats for attempt 2 (≥48 h later
   recommended). Qualified = 2 PASS attempts (scorer prints `qualified=`).
4. Pilot (10 tracks) only after both qualify; coordinator reviews agreement
   and explicitly approves before main work.

## Partial attempts & retests

Every export is backed up by ingest before scoring (attempts preserved even
on FAIL). UI storage is per-annotator and resumable; exports are the record.
Retest policy: one retest after ≥7 days + guideline re-read; second FAIL =
not qualified (recruit replacement, never lower the gate).

## Pilot gate

Both annotators label the same 10 pilot tracks independently; agreement
review (perceived/store BPM, half/double, key/mode, confidence, ambiguity)
must pass coordinator review. Pilot problems stop the line: document cause,
new guideline version if needed, explicit re-annotation decision, repeat.
