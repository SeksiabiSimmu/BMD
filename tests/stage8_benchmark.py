"""Stage 8 benchmark: immutable Stage-7 corpus in, human annotations evaluated.

Validates Stage-7 manifest checksums, Stage-8 sampling integrity (dev/validation
only — confirmation tracks are rejected by construction), annotation records
(schema + provenance + duplicates), and evaluates detectors ONLY against
completed human annotations. With zero human annotations it emits an explicit
pending-status report and runs no detectors. Confirmation partition access is
impossible from this harness (no flag exists).
"""
import argparse
import hashlib
import json
import pathlib
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tests'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))

import stage8_annotation_quality as q  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_corpus_verified(root=ROOT):
    manifest_path = root / 'evaluations/stage7-corpus-manifest.json'
    partition_path = root / 'evaluations/stage7-partition-manifest.json'
    partition = json.loads(partition_path.read_text(encoding='utf-8'))
    digest = sha256(manifest_path)
    if digest != partition.get('manifest_sha256'):
        raise ValueError('stage7 corpus manifest checksum mismatch vs partition manifest — refusing to evaluate a drifted corpus')
    corpus = json.loads(manifest_path.read_text(encoding='utf-8'))
    by_id = {e['track_id']: e for e in corpus['entries']}
    parts = {k: set(v) for k, v in partition['partitions'].items()}
    if parts['dev'] & parts['validation'] or parts['dev'] & parts['confirmation'] \
            or parts['validation'] & parts['confirmation']:
        raise ValueError('stage7 partitions overlap')
    for part, ids in parts.items():
        for tid in ids:
            if by_id[tid]['partition'] != part:
                raise ValueError(f'partition mismatch for {tid}')
    return corpus, by_id


def load_sampling(root=ROOT):
    doc = json.loads((root / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    _, by_id = load_corpus_verified(root)
    for e in doc['entries']:
        if e['track_id'] not in by_id:
            raise ValueError(f"sampling manifest has unknown track {e['track_id']}")
        if by_id[e['track_id']]['partition'] == 'confirmation':
            raise ValueError(f"sampling manifest contains confirmation track {e['track_id']} — rejected")
        if e['audio_sha256'] != by_id[e['track_id']]['sha256']:
            raise ValueError(f"sampling checksum mismatch for {e['track_id']}")
    return doc


def evaluate_human(detector_rows):
    """detector_rows: [{'track_id', 'human':{key,bpm,...}, 'pred':{key,bpm}}] -> metrics or pending."""
    done = [r for r in detector_rows if r.get('human') and r['human'].get('status') == 'completed']
    if not done:
        return {'status': 'pending_human_annotations', 'human_labelled_tracks': 0}
    return {'status': 'evaluated', 'human_labelled_tracks': len(done), 'rows': done}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='*', default=[])
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)

    corpus, by_id = load_corpus_verified()
    sampling = load_sampling()
    allowed = {e['track_id'] for e in sampling['entries']}
    records, rejected = [], []
    for path in args.annotations:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        for rec in (doc if isinstance(doc, list) else doc.get('annotations', [])):
            problems = q.validate_record(rec, by_id)
            if rec.get('track_id') not in allowed:
                problems.append('track not in the Stage 8 sampling manifest')
            (rejected if problems else records).append((rec, problems) if problems else rec)
    agreement = q.agreement_report([r for r in records], by_id)
    completed = [r for r in records if r.get('status') == 'completed']
    result = {
        'corpus_tracks': corpus['n_tracks'],
        'corpus_manifest_sha256': sha256(ROOT / 'evaluations/stage7-corpus-manifest.json'),
        'sampling_tracks': len(sampling['entries']),
        'annotation_files': [str(p) for p in args.annotations],
        'valid_records': len(records), 'rejected_records': len(rejected),
        'rejected_samples': [{'track_id': r.get('track_id'), 'problems': p} for r, p in rejected[:10]],
        'human_completed_records': len(completed),
        'human_unique_tracks': len({r['track_id'] for r in completed}),
        'agreement': agreement,
        'detector_evaluation': evaluate_human([]) if not completed else
            {'status': 'human_labels_present', 'human_labelled_tracks': len({r['track_id'] for r in completed}),
             'note': 'Detector scoring against human labels requires an audio pass; run tests/stage7_benchmark.py '
                     'detector variants on the labelled subset and join on track_id. Not executed here to keep '
                     'this harness claim-free without labelled audio evaluation.'},
        'confirmation_partition': 'locked: not loaded, not evaluated, not tunable in Stage 8',
    }
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"valid={len(records)} rejected={len(rejected)} human_completed={len(completed)} "
          f"agreement_status={agreement['status']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
