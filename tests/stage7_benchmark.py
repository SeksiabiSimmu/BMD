"""Stage 7 bench over the frozen real corpus (evaluations/stage7-corpus-manifest.json).

Partitions: dev (default, baseline reproduction), validation, confirmation
(locked: requires --confirm-holdout and runs once per output directory).
Variants: SHIP (production dispatch), KK (forced fallback), POOL_MEAN / POOL_MED
(within-stretch thirds aggregation, Stage-5 definitions). BPM from the production
structured result. Key truth is evaluated separately against keys_txt and
store_meta labels — never merged into one figure.
"""
import argparse
import json
import pathlib
import statistics
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'tests'))

import audio_core  # noqa: E402
import key_benchmark as bench  # noqa: E402
import key_experiment as kx  # noqa: E402


def thirds_chromas(segments):
    samples = next((s for _, s in segments if s), ())
    if not samples:
        return []
    np = kx._numpy()
    step = max(1, len(samples) // 3)
    out = []
    for part in (samples[:step], samples[step:2 * step], samples[2 * step:]):
        c = kx._hpcp_stretch_chroma(part, np, 0.0, 60, 4, 20.0)
        if c:
            out.append(c)
    return out


def aggregate(chromas, mode):
    if not chromas:
        return []
    if mode == 'median':
        pooled = [statistics.median(c[k] for c in chromas) for k in range(12)]
    else:
        pooled = [sum(c[k] for c in chromas) / len(chromas) for k in range(12)]
    total = sum(pooled) or 1.0
    return [[v / total for v in pooled]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--corpus', required=True, help='dir with extracted corpus mp3s (manifest file field names)')
    ap.add_argument('--partition', choices=('dev', 'validation', 'confirmation'), default='dev')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--out', required=True)
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--confirm-holdout', action='store_true')
    args = ap.parse_args(argv)

    manifest = json.loads((ROOT / 'evaluations/stage7-corpus-manifest.json').read_text(encoding='utf-8'))
    entries = [e for e in manifest['entries'] if e['partition'] == args.partition]
    if args.partition == 'confirmation':
        if not args.confirm_holdout:
            ap.error('confirmation partition is frozen: pass --confirm-holdout only for the single final evaluation')
        marker = pathlib.Path(args.out).parent / 'stage7-confirmation-evaluated.marker'
        if marker.exists():
            ap.error(f'confirmation already evaluated ({marker}); refusing a second pass')
        marker.write_text(json.dumps({'run': str(args.out)}), encoding='utf-8')
    if args.limit:
        entries = entries[:args.limit]

    corpus = pathlib.Path(args.corpus)
    job_command = bench.ffmpeg_command_factory(args.ffmpeg)
    ffprobe = args.ffmpeg.replace('ffmpeg', 'ffprobe')
    rows = []
    started = time.time()
    saved_numpy = audio_core._NUMPY
    for entry in entries:
        track = corpus / entry['file']
        if not track.exists():
            continue
        t0 = time.time()
        segments = audio_core.decode_segments(job_command, 'bench7', track,
                                              ffmpeg=args.ffmpeg, ffprobe=ffprobe)
        bpm_detail = audio_core.bpm_from_segments(segments) if segments else {}
        ship = audio_core.detect_key_segments(segments)
        audio_core._NUMPY = False
        try:
            kk = audio_core.detect_key_segments(segments)
        finally:
            audio_core._NUMPY = saved_numpy
        thirds = thirds_chromas(segments)
        pool_mean = kx.score_chromas(aggregate(thirds, 'mean'), 'edma') if thirds else {'key': None}
        pool_med = kx.score_chromas(aggregate(thirds, 'median'), 'edma') if thirds else {'key': None}
        rows.append({
            'track_id': entry['track_id'], 'genre': entry['genre'],
            'keys_txt': entry['key_labels']['keys_txt'], 'store_meta_key': entry['key_labels']['store_meta'],
            'gt_bpm_store': entry['bpm_labels']['store_meta'],
            'bpm': bpm_detail,
            'key_SHIP': ship, 'key_KK': kk,
            'key_POOL_MEAN': pool_mean.get('key'), 'key_POOL_MED': pool_med.get('key'),
            'latency_s': round(time.time() - t0, 3),
        })
    def rate(preds, gts):
        ex = sum(1 for p, g in zip(preds, gts) if bench.evaluate_row(p, {}, [g])['exact_any'])
        cov = sum(1 for p in preds if p)
        return {'exact_rate': round(ex / len(rows), 4) if rows else 0,
                'precision': round(ex / cov, 4) if cov else 0,
                'coverage': round(cov / len(rows), 4) if rows else 0, 'exact_n': ex}
    result = {
        'partition': args.partition, 'n': len(rows), 'wall_s': round(time.time() - started, 1),
        'manifest_sha256': bench.sha256(ROOT / 'evaluations/stage7-corpus-manifest.json'),
        'key_vs_keys_txt': {v: rate([r[f'key_{v}'] for r in rows], [r['keys_txt'] for r in rows])
                            for v in ('SHIP', 'KK', 'POOL_MEAN', 'POOL_MED')},
        'key_vs_store_meta': {v: rate([r[f'key_{v}'] for r in rows], [r['store_meta_key'] for r in rows])
                              for v in ('SHIP', 'KK', 'POOL_MEAN', 'POOL_MED')},
        'bpm_primary_exact_rate': round(sum(1 for r in rows
                                            if r['bpm'].get('bpm') is not None and r['gt_bpm_store'] is not None
                                            and int(round(r['bpm']['bpm'])) == int(round(r['gt_bpm_store']))) / max(1, len(rows)), 4),
        'bpm_primary_or_alt_rate': round(sum(1 for r in rows
                                             if r['gt_bpm_store'] is not None and any(
                                                 x is not None and int(round(x)) == int(round(r['gt_bpm_store']))
                                                 for x in (r['bpm'].get('bpm'), r['bpm'].get('alt_bpm')))) / max(1, len(rows)), 4),
        'rows': rows,
    }
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    print(f"wrote {out_path} rows={len(rows)} wall={result['wall_s']}s")
    for src in ('key_vs_keys_txt', 'key_vs_store_meta'):
        for v, m in result[src].items():
            print(f"{src} {v}: exact={m['exact_rate']:.1%} prec={m['precision']:.1%} cov={m['coverage']:.1%}")
    print(f"bpm primary={result['bpm_primary_exact_rate']:.1%} prim-or-alt={result['bpm_primary_or_alt_rate']:.1%}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
