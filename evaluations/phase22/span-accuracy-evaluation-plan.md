# Span Accuracy Evaluation Plan (Phase 22 WP4)

*Prepared methodology. No accuracy numbers exist until human labels do.
Paired dataset: `span-paired-results.json` (historical vs corrected span,
audio hashes, human fields null-pending). Historical results are preserved
in `../phase21/decode-span-migration.json` and never overwritten.*

## Evaluation arms (same 200 tracks, frozen detectors)

1. **Historical tail-span** (pre-fix production behaviour, simulated exactly).
2. **Corrected opening-span** (current production).
3. **Browser preview** (swr-matched JS path, Phase 20 bench outputs).

## Scoring rules (pre-registered)

- BPM scored independently for **perceived** and **store-convention** human
  targets; never merged, never derived from each other or from metadata.
- Per arm: exact (±0.5 rounding), ±2%, ±5%, half/double error classes,
  MAE/median AE, refusal coverage, bootstrap CI (seeded); ambiguous-split
  human tracks excluded from denominators and counted separately.
- Key scored independently: exact, pitch-class, mode accuracy; refusals
  reported as coverage, not errors; modal/ambiguous human labels reported
  as their own stratum (detector speaks major/minor or refuses).
- Confidence calibration: reliability by confidence band vs correctness,
  per target — only with adjudicated labels.
- Genre breakdowns only where denominators support them (cells 6–17:
  report counts, no generalisation claims).
- Paired span comparison (1 vs 2): McNemar-style discordant-pair counts on
  human-scored correctness — the headline span question is *which span is
  more accurate*, answered per target, not by agreement between spans.

## What would change decisions

- If corrected span ≥ historical span on adjudicated accuracy per target:
  keep fix (expected; it restores documented design).
- If historical span wins on perceived tempo specifically: escalate as a
  detector-design question (span/windowing), never silently revert.
- Browser preview scored identically; authority discussion only after
  human-labelled parity *and* accuracy on both runtimes.

## Reproduction

```
python scripts/phase22_span_paired.py          # refresh paired skeleton (ids/hashes)
python scripts/phase21_span_audit.py           # regenerate span comparison inputs
python tests/stage9_human_evaluation.py --detector-rows <artifact> \
  --annotations <inbox...> --adjudications <adj...> --out <report>
```

Status today: arms 1–2 populated (detector outputs), arm 3 populated
(Phase 20 bench), human columns null — **evaluation pending_human_annotations**.
