"""Stage 5 combined bench: production BPM structured result + key pooling variants.

One decode per track (production decode_segments), then:
  - BPM: audio_core.bpm_from_segments (full structured detail stored per track)
  - Key SHIP: audio_core.detect_key_segments (production dispatch, HPCP+EDMA)
  - Key POOL-MEAN / POOL-MED / POOL-NOSUB: key_experiment pooled HPCP variants

Partition discipline mirrors key_benchmark: tuning is the development partition;
confirmation requires --confirm-holdout and runs exactly once (marker file).
Ground truth: key candidates + genre + Beatport BPM from the committed Stage-8
artifact (evaluations/giantsteps_results600.json). Raw rows are written to the
--out JSON (keep outside the repo); summaries land in evaluations/ via analysis.
"""
import argparse
import json
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'tests'))

import audio_core  # noqa: E402
import key_benchmark as bench  # noqa: E402
import key_experiment as kx  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--audio-zip', required=True)
    ap.add_argument('--partition', choices=('tuning', 'confirmation'), required=True)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--out', required=True)
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--confirm-holdout', action='store_true')
    args = ap.parse_args(argv)

    split, by_id = bench.load_split()
    out_path = Path(args.out)
    ids = split['tuning_ids'] if args.partition == 'tuning' else split['confirmation_ids']
    if args.partition == 'confirmation':
        if not args.confirm_holdout:
            ap.error('the confirmation partition requires --confirm-holdout with frozen variants, once')
        marker = out_path.parent / 'stage5-holdout-evaluated.marker'
        if marker.exists():
            ap.error(f'confirmation already evaluated ({marker}); refusing a second pass')
        marker.write_text(json.dumps({'run': str(out_path)}), encoding='utf-8')
    if args.limit:
        ids = ids[:args.limit]

    job_command = bench.ffmpeg_command_factory(args.ffmpeg)
    ffprobe = args.ffmpeg.replace('ffmpeg', 'ffprobe')
    rows = []
    started = time.time()
    with zipfile.ZipFile(args.audio_zip) as zf:
        index = bench.audio_index(zf)
        for tid in ids:
            entry = index.get(str(tid))
            if entry is None:
                continue
            track_path = out_path.parent / f'{tid}.mp3'
            if not track_path.exists():
                track_path.write_bytes(zf.read(entry))
            t0 = time.time()
            segments = audio_core.decode_segments(job_command, 'bench5', track_path,
                                                  ffmpeg=args.ffmpeg, ffprobe=ffprobe)
            bpm_detail = audio_core.bpm_from_segments(segments) if segments else {}
            ship = audio_core.detect_key_segments(segments)
            # R2 pooling variants operate WITHIN the first stretch: 120 s GiantSteps
            # excerpts decode as one segment, so cross-stretch pooling would be a no-op.
            # Thirds of the stretch are chroma'd separately and aggregated (mean/median);
            # SHIP pools all frames directly (production)._verify via _hpcp_stretch_chroma.
            thirds_chromas = []
            first_samples = next((s for _, s in segments if s), ())
            if first_samples:
                import math as _math
                step = max(1, len(first_samples) // 3)
                for part in (first_samples[:step], first_samples[step:2 * step], first_samples[2 * step:]):
                    c = kx._hpcp_stretch_chroma(part, kx._numpy(), 0.0, 60, 4, 20.0)
                    if c:
                        thirds_chromas.append(c)
            def _aggregate(chromas, mode):
                if not chromas:
                    return []
                if mode == 'median':
                    import statistics
                    pooled = [statistics.median(c[k] for c in chromas) for k in range(12)]
                else:
                    pooled = [sum(c[k] for c in chromas) / len(chromas) for k in range(12)]
                total = sum(pooled) or 1.0
                return [[v / total for v in pooled]]
            def _scored(chromas):
                r = kx.score_chromas(chromas, 'edma') if chromas else {
                    'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0, 'winner_fit': 0.0}
                if chromas:
                    p = chromas[0]
                    r['hpcp_entropy'] = round(-sum(x * _math.log2(x) for x in p if x > 0), 4)
                return r
            variants = {
                'SHIP': {'key': ship},
                'POOL_MEAN': _scored(_aggregate(thirds_chromas, 'mean')),
                'POOL_MED': _scored(_aggregate(thirds_chromas, 'median')),
                'POOL_NOSUB': kx.classify_hpcp_pooled(segments, 'edma', 'mean', min_freq=60.0),
            }
            # SHIP detail via the pooled scorer on the same first-stretch HPCP chroma is
            # unnecessary: production key + KK/HPCP margins come from the pooled scorer
            # re-derivation below for calibration storage (winner pre-gate reconstruction).
            ship_detail = kx.classify_hpcp(segments, 'edma', use_tuning=False)
            ship_detail['key'] = ship
            variants['SHIP'] = ship_detail
            gt = by_id[tid]
            rows.append({
                'id': tid, 'genre': gt.get('genre'), 'gt_keys': gt['gt_keys'],
                'gt_bpm_beatport': gt.get('beatport_bpm'),
                'bpm': bpm_detail,
                'key_variants': variants,
                'latency_s': round(time.time() - t0, 3),
            })
    result = {'partition': args.partition, 'limit': args.limit or None, 'n': len(rows),
              'split_sha256': bench.sha256(ROOT / 'evaluations' / 'giantsteps_split.json'),
              'audio_zip_sha256': bench.sha256(Path(args.audio_zip)),
              'wall_s': round(time.time() - started, 1), 'rows': rows}
    out_path.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    print(f"wrote {out_path} rows={len(rows)} wall={result['wall_s']}s")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
