"""Stage 10 calibration gate: score annotator calibration records vs Tier-S answers.

Calibration entries live in evaluations/stage8-sampling-manifest.json
('calibration': 12 entries {track_id s6-XXXX, file, known_answers {gt_keys, bpm}}).
Annotators complete them in the blind UI's calibration mode, then export JSON.
This scorer is the Phase 2 gate: an annotator proceeds to the main batch only
with a PASS here (criteria below). It reads only the annotator's own calibration
export and the manifest's known answers; it is run by the coordinator AFTER
submission, never inside the annotating session.

Known-answer limits (honest): Tier-S answers carry perceived BPM and key only —
no store-convention BPM and no modal keys (all 12 are major/minor). Store-BPM
judgement therefore cannot be gated by calibration; it is assessed in the main
batch via inter-annotator agreement on store_convention_bpm.

PASS criteria (all required, per attempt):
  - >= 11 of 12 calibration tracks completed (1 may be unusable_audio)
  - perceived BPM within 2% of known BPM on >= 10 of completed
  - tonic pitch-class correct on >= 10 of completed with a determinate tonic
  - mode correct on >= 9 of completed with a determinate tonic+mode answer

Phase 16 WP2 qualification: an annotator must achieve TWO successful passes
(two separate submission files scored independently; see score_attempts).
One PASS alone does not qualify. Retest policy (Stage 11) still applies to
FAIL attempts: one retest after guideline re-read, all attempts preserved.
CLI: python tests/stage10_calibration.py --annotations attempt1.json [attempt2.json ...] \
    --require-passes 2 --out report.json
"""
import argparse
import json
import pathlib
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stage9_human_evaluation as hev  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIN_COMPLETED = 11
MIN_BPM_WITHIN_2PCT = 10
MIN_TONIC = 10
MIN_MODE = 9


def score_records(records, calibration_entries):
    """Returns {annotator_id: gate_report}. Pure; records may include main-batch rows (ignored)."""
    known = {c['track_id']: c['known_answers'] for c in calibration_entries}
    by_annotator = defaultdict(list)
    for rec in records:
        if rec.get('track_id') in known:
            by_annotator[rec.get('annotator_id')].append(rec)
    report = {}
    for annotator, recs in sorted(by_annotator.items(), key=lambda kv: str(kv[0])):
        completed = [r for r in recs if r.get('status') == 'completed']
        bpm_ok = tonic_ok = mode_ok = tonic_n = mode_n = 0
        details = []
        for rec in sorted(completed, key=lambda r: r['track_id']):
            ans = known[rec['track_id']]
            got_bpm = (rec.get('bpm') or {}).get('primary_bpm')
            bpm_hit = got_bpm is not None and ans.get('bpm') and abs(float(got_bpm) / float(ans['bpm']) - 1.0) <= 0.02
            bpm_ok += bool(bpm_hit)
            gt_key = hev.parse_key((ans.get('gt_keys') or [None])[0])
            got_key_raw = rec.get('key') or {}
            got_tonic = hev._canon_tonic(got_key_raw.get('tonic')) if got_key_raw.get('tonic') else None
            got_mode = str(got_key_raw.get('mode') or '').lower()
            tonic_hit = bool(gt_key and got_tonic and gt_key[0] == got_tonic)
            mode_hit = bool(gt_key and tonic_hit and got_mode == gt_key[1])
            if gt_key and got_tonic:
                tonic_n += 1
                tonic_ok += bool(tonic_hit)
            if gt_key and got_tonic and got_mode in hev.DETERMINATE_MODES:
                mode_n += 1
                mode_ok += bool(mode_hit)
            details.append({'track_id': rec['track_id'], 'bpm_known': ans.get('bpm'),
                            'bpm_got': got_bpm, 'bpm_within_2pct': bool(bpm_hit),
                            'key_known': (ans.get('gt_keys') or [None])[0],
                            'tonic_got': got_tonic, 'mode_got': got_mode,
                            'tonic_correct': tonic_hit, 'mode_correct': mode_hit})
        passed = (len(completed) >= MIN_COMPLETED and bpm_ok >= MIN_BPM_WITHIN_2PCT
                  and tonic_ok >= MIN_TONIC and mode_ok >= MIN_MODE)
        report[annotator] = {
            'annotator_id': annotator, 'completed': len(completed),
            'bpm_within_2pct': bpm_ok, 'tonic_correct': tonic_ok, 'tonic_answered': tonic_n,
            'mode_correct': mode_ok, 'mode_answered': mode_n,
            'status': 'PASS' if passed else 'FAIL',
            'criteria': {'min_completed': MIN_COMPLETED, 'min_bpm_within_2pct': MIN_BPM_WITHIN_2PCT,
                         'min_tonic_correct': MIN_TONIC, 'min_mode_correct': MIN_MODE},
            'details': details,
        }
    return report


def score_attempts(attempt_record_lists, calibration_entries, require_passes=2):
    """Score each submission file as a separate attempt (Phase 16 WP2).

    attempt_record_lists: one record-list per submitted export file. Returns
    {annotator_id: {attempts: [...], passes, required_passes, qualified}}.
    Attempts are never merged: merging would let two half-done submissions
    masquerade as one pass (UI stores are keyed by track, so a retest must
    arrive as its own exported file to count).
    """
    by_annotator = defaultdict(list)
    for attempt_no, records in enumerate(attempt_record_lists, 1):
        for annotator, gate in score_records(records, calibration_entries).items():
            by_annotator[annotator].append({
                'attempt': attempt_no, 'status': gate['status'],
                'completed': gate['completed'], 'bpm_within_2pct': gate['bpm_within_2pct'],
                'tonic_correct': gate['tonic_correct'], 'mode_correct': gate['mode_correct'],
                'details': gate['details'],
            })
    return {
        annotator: {
            'annotator_id': annotator, 'attempts': attempts,
            'passes': sum(1 for a in attempts if a['status'] == 'PASS'),
            'required_passes': require_passes,
            'qualified': sum(1 for a in attempts if a['status'] == 'PASS') >= require_passes,
        }
        for annotator, attempts in sorted(by_annotator.items(), key=lambda kv: str(kv[0]))
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='+', required=True,
                    help='one file per calibration attempt (two PASS files required by default)')
    ap.add_argument('--require-passes', type=int, default=2)
    ap.add_argument('--sampling', default=str(ROOT / 'evaluations/stage8-sampling-manifest.json'))
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    sampling = json.loads(pathlib.Path(args.sampling).read_text(encoding='utf-8'))
    attempts = []
    for path in args.annotations:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        attempts.append(doc if isinstance(doc, list) else doc.get('annotations', []))
    report = score_attempts(attempts, sampling.get('calibration', []),
                            require_passes=args.require_passes)
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    for annotator, r in report.items():
        print(f"{annotator}: qualified={r['qualified']} passes={r['passes']}/{r['required_passes']} "
              f"attempts={[a['status'] for a in r['attempts']]}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
