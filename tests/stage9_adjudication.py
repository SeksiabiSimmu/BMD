"""Stage 9 adjudication ingestion: validation + summary over preserved originals.

Adjudication records are the dicts exported by tests/stage8_annotate.html
("Export adjudications JSON"): {track_id, adjudicator_id, adjudicated_at,
original_annotation_ids, final_bpm, final_key, consensus, unresolved,
confidence, reasoning}. This module never mutates or replaces the original
independent annotations; it only checks that an adjudication refers to
originals that actually exist, carries a reason, and keeps the
consensus/unresolved semantics consistent. Legacy exports without
'unresolved'/'confidence' validate as unresolved=False, confidence=None.
CLI mirrors stage9_agreement.py.
"""
import argparse
import json
import pathlib
from collections import defaultdict


def originals_by_track(records):
    """{track_id: [annotator_id, ...]} from completed annotation records."""
    by_track = defaultdict(list)
    seen = set()
    for rec in records:
        if rec.get('status') != 'completed':
            continue
        key = (rec.get('track_id'), rec.get('annotator_id'))
        if key in seen:
            continue
        seen.add(key)
        by_track[rec.get('track_id')].append(rec.get('annotator_id'))
    return dict(by_track)


def validate_adjudication(adj, originals):
    """originals: {track_id: [annotator_id]}. Returns list of problems ([] = valid)."""
    problems = []
    tid = adj.get('track_id')
    if tid not in originals:
        problems.append(f'adjudication for unknown/unannotated track {tid!r}')
        return problems
    if not adj.get('adjudicator_id'):
        problems.append('adjudicator_id is required')
    if not adj.get('adjudicated_at'):
        problems.append('adjudicated_at is required')
    if not (adj.get('reasoning') or '').strip():
        problems.append('reasoning is required (adjudication must state why)')
    refs = adj.get('original_annotation_ids') or []
    if not refs:
        problems.append('original_annotation_ids must reference the preserved originals')
    for ref in refs:
        if ref not in originals[tid]:
            problems.append(f'original_annotation_ids entry {ref!r} is not an annotator of {tid}')
    if len(set(refs)) != len(refs):
        problems.append('original_annotation_ids contains duplicates')
    fb = adj.get('final_bpm')
    if fb is not None and (isinstance(fb, bool) or not isinstance(fb, (int, float))
                           or not 30 <= float(fb) <= 400):
        problems.append('final_bpm must be a number in [30, 400] or null')
    conf = adj.get('confidence')
    if conf is not None and (isinstance(conf, bool) or not isinstance(conf, int) or not 1 <= conf <= 5):
        problems.append('confidence must be an integer in [1, 5]')
    unresolved = bool(adj.get('unresolved'))
    if unresolved and adj.get('consensus'):
        problems.append('unresolved adjudications cannot claim consensus')
    if unresolved and fb is not None:
        problems.append('unresolved adjudication must not assert a final_bpm')
    return problems


def summarize(adjudications, records):
    """Summary dict compatible with evaluations/stage9-adjudication-summary.json."""
    originals = originals_by_track(records)
    valid, invalid = [], []
    for adj in adjudications:
        problems = validate_adjudication(adj, originals)
        (invalid if problems else valid).append((adj, problems) if problems else adj)
    resolved = [a for a in valid if not a.get('unresolved')]
    unresolved = [a for a in valid if a.get('unresolved')]
    seen_tracks = {a['track_id'] for a in valid}
    summary = {
        'adjudicated_tracks': len(seen_tracks),
        'resolved_tracks': len({a['track_id'] for a in resolved}),
        'unresolved_tracks': len({a['track_id'] for a in unresolved}),
        'consensus_reached': sum(1 for a in valid if a.get('consensus')),
        'valid_adjudications': len(valid),
        'invalid_adjudications': len(invalid),
        'invalid_problems_sample': [p for _, probs in invalid[:5] for p in probs],
        'originals_preserved_tracks': len(originals),
        'status': 'pending_human_annotations' if not adjudications else 'ok',
        'note': ('Original independent annotations are preserved unchanged; adjudications '
                 'only add a final label + reasoning on top.'),
    }
    return summary


def _load(paths):
    out = []
    for path in paths:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        out.extend(doc if isinstance(doc, list) else doc.get('adjudications', doc.get('annotations', [])))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--annotations', nargs='*', default=[])
    ap.add_argument('--adjudications', nargs='*', default=[])
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    summary = summarize(_load(args.adjudications), _load(args.annotations))
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"valid={summary['valid_adjudications']} invalid={summary['invalid_adjudications']} "
          f"tracks={summary['adjudicated_tracks']} status={summary['status']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
