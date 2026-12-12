"""Stage 9 closeout: regenerate the stage9-* evaluation artifacts from inputs.

Previously the stage9-*.json files were hand-written snapshots; this script
makes them reproducible outputs. With no annotation files it reproduces the
pending state exactly (0 records, agreement refused, evaluation pending).
Inputs are annotation/adjudication export JSONs from tests/stage8_annotate.html
or any directory of such files. The sampling manifest is the source of track
selection (200 dev+validation tracks, confirmation excluded by construction);
this script validates records against the Stage 7 corpus manifest and refuses
confirmation/unknown tracks.

Usage:
  python tests/stage9_closeout.py --annotations annA.json [annB.json ...] \
      [--adjudications adj.json ...] [--detector-rows artifact.json] \
      [--out-dir evaluations]
"""
import argparse
import json
import pathlib
import sys
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
import stage8_benchmark as bench  # noqa: E402
import stage8_annotation_quality as q  # noqa: E402
import stage9_adjudication as adjmod  # noqa: E402
import stage9_agreement as agr2  # noqa: E402
import stage9_human_evaluation as hev  # noqa: E402


def _load(paths, adjudication=False):
    out = []
    for path in paths:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        if adjudication:
            out.extend(doc if isinstance(doc, list) else doc.get('adjudications', []))
        else:
            out.extend(doc if isinstance(doc, list) else doc.get('annotations', []))
    return out


def build_progress(sampling, records, adjudications, invalid_count=0):
    selected = {e['track_id'] for e in sampling['entries']}
    calib_ids = {c['track_id'] for c in sampling.get('calibration', [])}
    completed = [r for r in records if r.get('status') == 'completed' and r.get('track_id') in selected]
    by_track = defaultdict(set)
    for r in completed:
        by_track[r['track_id']].add(r.get('annotator_id'))
    adj_summary = adjmod.summarize(adjudications, records)
    originals = adjmod.originals_by_track(records)
    valid_adjs = [a for a in adjudications if not adjmod.validate_adjudication(a, originals)]
    valid_adj_tracks = {a['track_id'] for a in valid_adjs}
    resolved_adj_tracks = {a['track_id'] for a in valid_adjs if not a.get('unresolved')}
    # Tracks still needing adjudication: >=2 annotators, no valid adjudication, and a
    # real disagreement (perceived tempo split, or differing determinate keys).
    gt, _ = hev.resolve_gt(completed, adjudications)
    recs_by_track = defaultdict(list)
    for r in completed:
        recs_by_track[r['track_id']].append(r)
    requiring = 0
    for tid, recs in recs_by_track.items():
        if len({r.get('annotator_id') for r in recs}) < 2 or tid in valid_adj_tracks:
            continue
        det_keys = {(r.get('key', {}).get('tonic'), r.get('key', {}).get('mode')) for r in recs
                    if r.get('key', {}).get('mode') in hev.DETERMINATE_MODES}
        if gt.get(tid, {}).get('perceived_bpm') is None or len(det_keys) > 1:
            requiring += 1
    return {
        'unique_tracks_selected': len(selected),
        'unique_tracks_annotated': len(by_track),
        'tracks_with_one_annotator': sum(1 for v in by_track.values() if len(v) == 1),
        'tracks_with_two_or_more_annotators': sum(1 for v in by_track.values() if len(v) >= 2),
        'total_annotation_records': len(records),
        'invalid_records': invalid_count,
        'calibration_completed': len({r['track_id'] for r in records
                                      if r.get('track_id') in calib_ids and r.get('status') == 'completed'}),
        'adjudications_completed': len(valid_adj_tracks),
        'tracks_requiring_adjudication': requiring,
        'tracks_fully_adjudicated': len(resolved_adj_tracks & selected),
        'unresolved': len(selected) - len(valid_adj_tracks),
        'unusable_audio': sum(1 for r in records if r.get('status') == 'unusable_audio'),
        'status': 'awaiting_human_annotators' if not completed else 'in_progress',
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='*', default=[])
    ap.add_argument('--adjudications', nargs='*', default=[])
    ap.add_argument('--detector-rows', default=None)
    ap.add_argument('--out-dir', default=str(ROOT / 'evaluations'))
    args = ap.parse_args(argv)
    out_dir = pathlib.Path(args.out_dir)
    _, by_id = bench.load_corpus_verified(ROOT)
    sampling = bench.load_sampling(ROOT)
    sampling_by_id = {e['track_id']: e for e in sampling['entries']}
    raw_records = _load(args.annotations)
    records, invalid = [], 0
    for rec in raw_records:
        calib = rec.get('track_id') in {c['track_id'] for c in sampling.get('calibration', [])}
        problems = [] if calib else q.validate_record(rec, by_id)
        if not calib and rec.get('track_id') not in sampling_by_id:
            problems.append('track not in the Stage 8 sampling manifest (confirmation locked)')
        if problems:
            invalid += 1
        else:
            records.append(rec)
    adjudications = _load(args.adjudications, adjudication=True)
    detector_rows = []
    if args.detector_rows:
        doc = json.loads(pathlib.Path(args.detector_rows).read_text(encoding='utf-8'))
        detector_rows = [r for r in (doc['rows'] if isinstance(doc, dict) else doc)
                         if r.get('track_id') in sampling_by_id]
    main_records = [r for r in records if r.get('track_id') in sampling_by_id]

    artifacts = {
        'stage9-annotation-progress.json': build_progress(sampling, records, adjudications, invalid),
        'stage9-agreement-report.json': agr2.agreement_report_v2(main_records, by_id),
        'stage9-adjudication-summary.json': adjmod.summarize(adjudications, main_records),
    }
    ev = hev.evaluate(detector_rows, main_records, adjudications, sampling_by_id=sampling_by_id)
    artifacts['stage9-detector-evaluation.json'] = {
        'status': ev['status'],
        'human_labelled_tracks': ev['human_labelled_tracks'],
        'detector_evaluation': ev if ev['status'] == 'evaluated' else 'not_run',
        'note': ev.get('note') or 'Detector evaluated against resolved human GT; '
                                  'perceived-tempo and store-convention BPM reported separately.',
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, doc in artifacts.items():
        (out_dir / name).write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"records={len(records)} invalid={invalid} "
          f"progress_status={artifacts['stage9-annotation-progress.json']['status']} "
          f"agreement_status={artifacts['stage9-agreement-report.json']['status']} "
          f"evaluation_status={ev['status']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
