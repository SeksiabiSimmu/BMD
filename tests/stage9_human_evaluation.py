"""Stage 9 detector-vs-human evaluation (perceived tempo and store BPM kept separate).

Joins precomputed detector rows (stage7_benchmark-style artifacts: rows with
'track_id', 'bpm' detail dict, and a key field such as 'key_SHIP') against
human ground truth resolved from completed blind annotations
(stage8_annotation_quality records) plus optional adjudications
(stage9_adjudication records). No audio is decoded here and no detector is
re-run: this stage only scores existing detector output against human labels,
so store-BPM numbers from earlier stages are never silently re-based.

Ground-truth resolution (documented, deterministic):
- Adjudicated (valid, resolved) final_bpm wins for the *perceived* target.
- Otherwise a single annotator's primary_bpm, or the mean of annotators whose
  primaries agree within 2% (max/min <= 1.02). Half/double splits are NOT
  folded together: they stay 'ambiguous-split' and are excluded from the
  perceived exact-rate denominator (counted separately).
- The *store-convention* target uses bpm.store_convention_bpm only, with the
  same single/agree-within-2% rule; it is never derived from primary_bpm.
- Key GT requires a determinate (tonic, mode) agreed by all annotators (or a
  parseable adjudicated final_key); disagreements yield no key GT.

With zero resolved GT the report is an explicit pending status with no
metrics, mirroring the Stage 8 insufficient-data guard.
"""
import argparse
import json
import pathlib
import random
import re
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import stage8_annotation_quality as q  # noqa: E402
import stage9_adjudication as adjmod  # noqa: E402

SEED = 20261210
DETERMINATE_MODES = ('major', 'minor', 'dorian', 'phrygian', 'lydian', 'mixolydian', 'aeolian', 'locrian')
_KEY_TEXT = re.compile(r'^\s*([A-G](?:#|b)?)\s*(major|minor|dorian|phrygian|lydian|mixolydian|aeolian|locrian)?\s*$', re.I)
_KEY_SHORT = re.compile(r'^\s*([A-G](?:#|b)?)\s*(m|min|maj)?\s*$', re.I)
_CANON = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']


def _canon_tonic(name):
    if name is None:
        return None
    pc = q.PC.get(str(name).strip())
    return _CANON[pc] if pc is not None else None


def parse_key(value):
    """Detector/human key in any shipped shape -> (canonical_tonic, mode) or None."""
    if value is None:
        return None
    if isinstance(value, dict):
        if value.get('tonic') and value.get('mode'):
            tonic = _canon_tonic(value['tonic'])
            return (tonic, str(value['mode']).lower()) if tonic else None
        return parse_key(value.get('key'))
    text = str(value).strip()
    if not text or text.lower() in ('none', 'cannot-determine', 'cannot_determine', 'unknown'):
        return None
    m = _KEY_TEXT.match(text)
    if m:
        tonic = _canon_tonic(m.group(1))
        mode = (m.group(2) or 'major').lower()
        return (tonic, mode) if tonic else None
    m = _KEY_SHORT.match(text)
    if m:
        tonic = _canon_tonic(m.group(1))
        mode = 'minor' if (m.group(2) or '').lower() in ('m', 'min') else 'major'
        return (tonic, mode) if tonic else None
    return None


def _dedup_completed(records):
    by_track = defaultdict(list)
    seen = set()
    for rec in records:
        if rec.get('status') != 'completed':
            continue
        key = (rec.get('track_id'), rec.get('annotator_id'))
        if key in seen:
            continue
        seen.add(key)
        by_track[rec.get('track_id')].append(rec)
    return dict(by_track)


def _agreeing(values):
    """Mean if all present values agree within 2%, else None."""
    vals = [float(v) for v in values if v is not None]
    if not vals:
        return None
    if max(vals) / min(vals) <= 1.02:
        return sum(vals) / len(vals)
    return None


def resolve_gt(records, adjudications=()):
    """Returns ({track_id: gt}, stats). Original records are never mutated."""
    by_track = _dedup_completed(records)
    originals = adjmod.originals_by_track(records)
    adj_by_track = {}
    invalid_adj = 0
    for adj in adjudications:
        if adjmod.validate_adjudication(adj, originals):
            invalid_adj += 1
            continue
        adj_by_track[adj['track_id']] = adj  # last valid adjudication wins
    gt, stats = {}, {'tracks_with_records': len(by_track), 'adjudicated': 0, 'single': 0,
                     'unanimous': 0, 'ambiguous_split_bpm': 0, 'invalid_adjudications_ignored': invalid_adj}
    for tid, recs in sorted(by_track.items()):
        entry = {'track_id': tid, 'perceived_bpm': None, 'store_bpm': None, 'key': None,
                 'source': None, 'n_annotators': len(recs)}
        adj = adj_by_track.get(tid)
        if adj is not None and not adj.get('unresolved') and adj.get('final_bpm') is not None:
            entry['perceived_bpm'] = float(adj['final_bpm'])
            entry['source'] = 'adjudicated'
            stats['adjudicated'] += 1
            parsed = parse_key(adj.get('final_key'))
            if parsed and parsed[1] in DETERMINATE_MODES:
                entry['key'] = parsed
        else:
            prim = _agreeing([r.get('bpm', {}).get('primary_bpm') for r in recs])
            if prim is not None:
                entry['perceived_bpm'] = prim
                entry['source'] = 'single' if len(recs) == 1 else 'unanimous'
                stats[entry['source']] += 1
            else:
                stats['ambiguous_split_bpm'] += 1
            keys = {(r.get('key', {}).get('tonic'), r.get('key', {}).get('mode')) for r in recs}
            if len(keys) == 1:
                (tonic, mode), = keys
                ct = _canon_tonic(tonic) if tonic else None
                if ct and mode in DETERMINATE_MODES:
                    entry['key'] = (ct, mode)
            if entry['source'] is None and entry['key'] is not None:
                entry['source'] = 'key_only'
        store_vals = [r.get('bpm', {}).get('store_convention_bpm') for r in recs]
        if all(v is not None for v in store_vals):
            entry['store_bpm'] = _agreeing(store_vals)
        elif len(recs) == 1 and store_vals and store_vals[0] is not None:
            entry['store_bpm'] = float(store_vals[0])
        gt[tid] = entry
    return gt, stats


def _bootstrap_ci(flags, reps=1000):
    if not flags:
        return [None, None]
    rng = random.Random(SEED)  # seeded for reproducibility; bootstrap sampling, not cryptography
    n = len(flags)
    means = sorted(sum(flags[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return [round(means[int(0.025 * reps)], 4), round(means[int(0.975 * reps)] - 1e-12, 4)]


def _bpm_metrics(pairs):
    """pairs: [(gt, pred_or_None), ...]"""
    answered = [(g, p) for g, p in pairs if p is not None]
    flags = []
    errs, half_e, double_e, w2, w5 = [], 0, 0, 0, 0
    for g, p in answered:
        exact = int(round(float(p))) == int(round(float(g)))
        flags.append(1.0 if exact else 0.0)
        errs.append(abs(float(p) - float(g)))
        ratio = float(p) / float(g)
        w2 += exact or abs(ratio - 1.0) <= 0.02
        w5 += exact or abs(ratio - 1.0) <= 0.05
        half_e += abs(ratio - 0.5) <= 0.01
        double_e += abs(ratio - 2.0) <= 0.04
    return {
        'n_gt': len(pairs), 'n_answered': len(answered),
        'coverage': round(len(answered) / len(pairs), 4) if pairs else None,
        'exact_rate': round(sum(flags) / len(flags), 4) if flags else None,
        'exact_rate_ci95': _bootstrap_ci(flags),
        'within_2pct_rate': round(w2 / len(flags), 4) if flags else None,
        'within_5pct_rate': round(w5 / len(flags), 4) if flags else None,
        'half_time_error_rate': round(half_e / len(flags), 4) if flags else None,
        'double_time_error_rate': round(double_e / len(flags), 4) if flags else None,
        'mae': round(sum(errs) / len(errs), 3) if errs else None,
        'median_abs_error': round(statistics.median(errs), 3) if errs else None,
    }


def _key_metrics(pairs):
    """pairs: [(gt_(tonic,mode), pred_or_None), ...]"""
    answered = [(g, p) for g, p in pairs if p is not None]
    exact = sum(1 for g, p in answered if g == p)
    pc = sum(1 for g, p in answered if g[0] == p[0])
    mode = sum(1 for g, p in answered if g[1] == p[1])
    return {
        'n_gt': len(pairs), 'n_answered': len(answered),
        'coverage': round(len(answered) / len(pairs), 4) if pairs else None,
        'exact_rate_of_gt': round(exact / len(pairs), 4) if pairs else None,
        'precision_of_answered': round(exact / len(answered), 4) if answered else None,
        'pitch_class_rate_of_answered': round(pc / len(answered), 4) if answered else None,
        'mode_rate_of_answered': round(mode / len(answered), 4) if answered else None,
    }


def evaluate(detector_rows, records, adjudications=(), sampling_by_id=None, key_field='key_SHIP'):
    gt, resolve_stats = resolve_gt(records, adjudications)
    det = {r['track_id']: r for r in detector_rows if r.get('track_id')}
    have_perceived = [t for t, g in gt.items() if g['perceived_bpm'] is not None]
    have_store = [t for t, g in gt.items() if g['store_bpm'] is not None]
    have_key = [t for t, g in gt.items() if g['key'] is not None]
    if not (have_perceived or have_store or have_key):
        return {'status': 'pending_human_annotations', 'human_labelled_tracks': 0,
                'resolve': resolve_stats,
                'note': 'No detector was evaluated against human labels because none are resolved. '
                        'Store-BPM and perceived-tempo targets are reported separately once labels exist.'}
    def pred_bpm(tid):
        detail = (det.get(tid) or {}).get('bpm') or {}
        v = detail.get('bpm') if isinstance(detail, dict) else None
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    def genre_of(tid):
        if sampling_by_id and tid in sampling_by_id:
            return sampling_by_id[tid].get('genre')
        return (det.get(tid) or {}).get('genre')
    report = {
        'status': 'evaluated', 'human_labelled_tracks': len(gt), 'resolve': resolve_stats,
        'key_field': key_field,
        'bpm_perceived': _bpm_metrics([(gt[t]['perceived_bpm'], pred_bpm(t)) for t in have_perceived]),
        'bpm_store_convention': _bpm_metrics([(gt[t]['store_bpm'], pred_bpm(t)) for t in have_store]),
        'key': _key_metrics([(gt[t]['key'], parse_key((det.get(t) or {}).get(key_field)))
                              for t in have_key]),
        'bpm_perceived_by_genre': {},
    }
    by_genre = defaultdict(list)
    for t in have_perceived:
        by_genre[genre_of(t) or 'unknown'].append((gt[t]['perceived_bpm'], pred_bpm(t)))
    report['bpm_perceived_by_genre'] = {g: _bpm_metrics(p) for g, p in sorted(by_genre.items())}
    return report


def _load_records(paths, adjudication=False):
    out = []
    for path in paths:
        doc = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        if adjudication:
            out.extend(doc if isinstance(doc, list) else doc.get('adjudications', []))
        else:
            out.extend(doc if isinstance(doc, list) else doc.get('annotations', []))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--detector-rows', default=None, help='stage7-style artifact JSON with rows[]')
    ap.add_argument('--annotations', nargs='*', default=[])
    ap.add_argument('--adjudications', nargs='*', default=[])
    ap.add_argument('--sampling', default='evaluations/stage8-sampling-manifest.json')
    ap.add_argument('--key-field', default='key_SHIP')
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    rows = []
    if args.detector_rows:
        doc = json.loads(pathlib.Path(args.detector_rows).read_text(encoding='utf-8'))
        rows = doc['rows'] if isinstance(doc, dict) else doc
    sampling_by_id = None
    if args.sampling and pathlib.Path(args.sampling).exists():
        doc = json.loads(pathlib.Path(args.sampling).read_text(encoding='utf-8'))
        sampling_by_id = {e['track_id']: e for e in doc['entries']}
        allowed = set(sampling_by_id)
        rows = [r for r in rows if r.get('track_id') in allowed]
    records = _load_records(args.annotations)
    if sampling_by_id is not None:  # confirmation/unknown tracks can never enter GT
        records = [r for r in records if r.get('track_id') in sampling_by_id]
    report = evaluate(rows, records, _load_records(args.adjudications, adjudication=True),
                      sampling_by_id=sampling_by_id, key_field=args.key_field)
    pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"status={report['status']} human_labelled_tracks={report['human_labelled_tracks']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
