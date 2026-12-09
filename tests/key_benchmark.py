"""Frozen-split key-detection benchmark harness (Stage 2 experiments).

Run (tuning partition, the only partition usable for parameter decisions)::

    python tests/key_benchmark.py --audio-zip <audio.zip> --partition tuning \
        --variants A,B,C,D,E --out <results.json>

The confirmation partition is the untouched holdout: it requires
--confirm-holdout, evaluates the frozen variant set exactly once (a marker file
in the output directory refuses reruns), and must never be used for tuning.
Ground truth (candidate keys, genre) comes from the committed Stage-8 artifact
evaluations/giantsteps_results600.json; ids come from the frozen split in
evaluations/giantsteps_split.json (seed 20261209, stratified alternating halves).
Nothing here modifies production code or benchmark artifacts.
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'tests'))

import audio_core  # noqa: E402
import key_experiment as kx  # noqa: E402

PITCH_PC = {'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'D#': 3, 'Eb': 3, 'E': 4, 'F': 5,
            'F#': 6, 'Gb': 6, 'G': 7, 'G#': 8, 'Ab': 8, 'A': 9, 'A#': 10, 'Bb': 10, 'B': 11}


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_split(root=ROOT):
    split = json.loads((root / 'evaluations' / 'giantsteps_split.json').read_text(encoding='utf-8'))
    results = json.loads((root / 'evaluations' / 'giantsteps_results600.json').read_text(encoding='utf-8'))
    by_id = {r['id']: r for r in results}
    tuning, confirmation = split['tuning_ids'], split['confirmation_ids']
    assert not set(tuning) & set(confirmation), 'partitions overlap'
    assert set(tuning) | set(confirmation) == set(by_id), 'split does not cover the 600 ids exactly'
    return split, by_id


def parse_gt(key):
    """'C minor' / 'F# maj' -> (pitch_class, 'major'|'minor'|'modal')."""
    text = str(key).strip()
    tonic = text.split()[0]
    if 'min' in text:
        mode = 'minor'
    elif 'maj' in text:
        mode = 'major'
    else:
        mode = 'modal'
    return PITCH_PC.get(tonic), mode


def parse_pred(name):
    if not name:
        return None
    mode = 'minor' if name.endswith('m') else 'major'
    tonic = name[:-1] if mode == 'minor' else name
    pc = PITCH_PC.get(tonic)
    return (pc, mode) if pc is not None else None


def evaluate_row(pred_name, scores, gt_keys):
    """Per-track outcome for one variant. scores: {key_name: fit} for top-k."""
    gts = [parse_gt(g) for g in gt_keys]
    first = gts[0] if gts else (None, 'modal')
    modal_gt = any(m == 'modal' for _, m in gts)
    row = {'pred': pred_name, 'exact_any': False, 'exact_first': False, 'top3': False, 'modal_gt': modal_gt}
    if not pred_name:
        row['category'] = 'refused'
        return row
    pred = parse_pred(pred_name)
    row['exact_any'] = pred in gts
    row['exact_first'] = pred == first
    if scores:
        ranked = sorted(scores, key=scores.get, reverse=True)[:3]
        row['top3'] = any(parse_pred(name) in gts for name in ranked)
    if row['exact_any']:
        row['category'] = 'exact_any'
    elif modal_gt:
        row['category'] = 'modal_gt'
    else:
        found = 'other'
        for gt_pc, gt_mode in gts:
            if gt_pc is None or pred is None or pred[0] is None:
                continue
            d = (pred[0] - gt_pc) % 12
            if d == 7 and pred[1] == gt_mode:
                found = 'fifth'
            elif d == 0 and pred[1] != gt_mode:
                found = 'parallel'
            elif {pred[1], gt_mode} == {'major', 'minor'} and d in (3, 9):
                found = 'relative'
            elif d in (1, 11):
                found = 'semitone'
            if found != 'other':
                break
        row['category'] = found
    return row


def summarize(rows):
    """rows: [{gt_keys, genre, outcome{...}, latency}] -> metric dict."""
    n = len(rows)
    answered = [r for r in rows if r['outcome']['pred']]
    exact = sum(1 for r in rows if r['outcome']['exact_any'])
    out = {
        'n': n,
        'exact_any': exact, 'exact_any_rate': round(exact / n, 4) if n else 0,
        'exact_first_rate': round(sum(1 for r in rows if r['outcome']['exact_first']) / n, 4) if n else 0,
        'top3_rate': round(sum(1 for r in rows if r['outcome'].get('top3')) / n, 4) if n else 0,
        'coverage': round(len(answered) / n, 4) if n else 0,
        'precision': round(exact / len(answered), 4) if answered else 0,
        'categories': dict(Counter(r['outcome']['category'] for r in rows)),
        'latency_mean_s': round(sum(r['latency'] for r in rows) / n, 3) if n else 0,
    }
    for label, subset in (('major', [r for r in rows if parse_gt(r['gt_keys'][0])[1] == 'major']),
                          ('minor', [r for r in rows if parse_gt(r['gt_keys'][0])[1] == 'minor']),
                          ('modal', [r for r in rows if parse_gt(r['gt_keys'][0])[1] == 'modal'])):
        if subset:
            a = [r for r in subset if r['outcome']['pred']]
            out[f'{label}_n'] = len(subset)
            out[f'{label}_exact_rate'] = round(sum(1 for r in subset if r['outcome']['exact_any']) / len(subset), 4)
            out[f'{label}_precision'] = round(sum(1 for r in subset if r['outcome']['exact_any']) / max(1, len(a)), 4)
    genres = defaultdict(list)
    for r in rows:
        genres[r['genre'] or '(none)'].append(r)
    out['genres'] = {
        g: {'n': len(rs), 'exact_rate': round(sum(1 for r in rs if r['outcome']['exact_any']) / len(rs), 4),
            'precision': round(sum(1 for r in rs if r['outcome']['exact_any']) /
                               max(1, sum(1 for r in rs if r['outcome']['pred'])), 4)}
        for g, rs in sorted(genres.items()) if len(rs) >= 15}
    return out


def ffmpeg_command_factory(ffmpeg):
    def job_command(job_id, args, timeout=180, binary=False):
        argv = [ffmpeg if a == 'ffmpeg' else a for a in args]
        r = subprocess.run(argv, capture_output=True, timeout=timeout)
        return r.returncode, (r.stdout if binary else r.stdout.decode('utf-8', 'replace'))
    return job_command


VARIANTS = {
    'A': ('baseline production (KK, pooled)', lambda seg: _baseline(seg)),
    'B': ('temperley profiles', lambda seg: kx.classify_pooled(seg, 'temperley')),
    'B05': ('temperley2005 profiles', lambda seg: kx.classify_pooled(seg, 'temperley2005')),
    'B09': ('edma profiles', lambda seg: kx.classify_pooled(seg, 'edma')),
    'C': ('segment agreement rescue', lambda seg: kx.classify_segment_agreement(seg)),
    'D': ('tuning-aware (KK)', lambda seg: kx.classify_tuned(seg)),
    'E': ('peak HPCP (KK)', lambda seg: kx.classify_hpcp(seg)),
    'F': ('tuning + HPCP temperley', lambda seg: kx.classify_hpcp(seg, 'temperley')),
    'G': ('peak HPCP (edma)', lambda seg: kx.classify_hpcp(seg, 'edma')),
    'G0': ('peak HPCP (edma), no tuning', lambda seg: kx.classify_hpcp(seg, 'edma', use_tuning=False)),
}


def _baseline(segments):
    key = audio_core.detect_key_segments(segments)
    pooled = kx.classify_pooled(segments, 'kk')
    pooled['key'] = key
    return pooled


def audio_index(zf):
    """track id -> archive entry. Entries look like 'audio/<id> <Title>.mp3'."""
    import re
    index = {}
    for name in zf.namelist():
        match = re.match(r'(?:.*/)?(\d+)[ ].*\.mp3$', name, re.IGNORECASE)
        if match and match.group(1) not in index:
            index[match.group(1)] = name
    return index


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audio-zip', required=True)
    ap.add_argument('--partition', choices=('tuning', 'confirmation'), required=True)
    ap.add_argument('--variants', default='A,B,C,D,E')
    ap.add_argument('--limit', type=int, default=0, help='first N ids of the partition (deterministic subsample)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--confirm-holdout', action='store_true',
                    help='required for the confirmation partition; evaluates frozen variants once')
    args = ap.parse_args(argv)

    split, by_id = load_split()
    out_path = Path(args.out)
    ids = split['tuning_ids'] if args.partition == 'tuning' else split['confirmation_ids']
    if args.partition == 'confirmation':
        if not args.confirm_holdout:
            ap.error('the confirmation partition is the untouched holdout: pass --confirm-holdout '
                     'only with frozen variants, once')
        marker = out_path.parent / 'holdout-evaluated.marker'
        if marker.exists():
            ap.error(f'holdout already evaluated ({marker}); refusing a second pass')
        marker.write_text(json.dumps({'run': str(out_path), 'variants': args.variants}), encoding='utf-8')
    if args.limit:
        ids = ids[:args.limit]
    variant_names = [v.strip() for v in args.variants.split(',') if v.strip()]
    unknown = [v for v in variant_names if v not in VARIANTS]
    if unknown:
        ap.error(f'unknown variants: {unknown} (have {sorted(VARIANTS)})')

    job_command = ffmpeg_command_factory(args.ffmpeg)
    results = {'partition': args.partition, 'limit': args.limit or None, 'n_tracks': len(ids),
               'split_sha256': sha256(ROOT / 'evaluations' / 'giantsteps_split.json'),
               'audio_zip_sha256': sha256(Path(args.audio_zip)), 'variants': {}}
    with zipfile.ZipFile(args.audio_zip) as zf:
        index = audio_index(zf)
        results['audio_entries_indexed'] = len(index)
        # Tracks outer, variants inner: decode each track once, score every variant on the
        # same segments (identical inputs), discard the segments before the next track.
        per_variant = {v: [] for v in variant_names}
        started = time.time()
        for tid in ids:
            entry = index.get(str(tid))
            if entry is None:
                continue
            track_path = Path(args.out).parent / f'{tid}.mp3'
            if not track_path.exists():
                track_path.write_bytes(zf.read(entry))
            segments = audio_core.decode_segments(job_command, 'bench', track_path,
                                                  ffmpeg=args.ffmpeg, ffprobe=args.ffmpeg.replace('ffmpeg', 'ffprobe'))
            gt = by_id[tid]
            for vname in variant_names:
                fn = VARIANTS[vname][1]
                t0 = time.time()
                try:
                    detail = fn(segments)
                except RuntimeError as exc:      # e.g. numpy missing for D/E
                    detail = {'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0,
                              'winner_fit': 0.0, 'unavailable': str(exc)}
                outcome = evaluate_row(detail.get('key'), detail.get('scores'), gt['gt_keys'])
                per_variant[vname].append(
                    {'id': tid, 'genre': gt.get('genre'), 'gt_keys': gt['gt_keys'],
                     'outcome': outcome, 'latency': round(time.time() - t0, 3),
                     'tonic_margin': detail.get('tonic_margin'),
                     'mode_gap': detail.get('mode_gap'),
                     'winner_fit': detail.get('winner_fit'),
                     'tuning_cents': detail.get('tuning_cents'),
                     'hpcp_entropy': detail.get('hpcp_entropy'),
                     'rescued_by_agreement': detail.get('rescued_by_agreement', False)})
        wall = round(time.time() - started, 1)
        for vname in variant_names:
            label = VARIANTS[vname][0]
            summary = summarize(per_variant[vname])
            summary['label'] = label
            summary['wall_s'] = wall
            results['variants'][vname] = {'summary': summary, 'rows': per_variant[vname]}
            print(f"{vname} {label}: exact={summary['exact_any_rate']:.1%} "
                  f"top1={summary['exact_first_rate']:.1%} top3={summary['top3_rate']:.1%} "
                  f"prec={summary['precision']:.1%} cov={summary['coverage']:.1%} n={summary['n']}")
    out_path.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding='utf-8')
    print('wrote', out_path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
