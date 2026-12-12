"""Phase 20 WP1 analysis: isolate decoder / downmix / resampler divergence.

Inputs: browser harness output (exp-results-raw.json, Playwright-saved),
Python exports (%TEMP%/bmd-phase20-tmp/exports.json), Phase 19 browser_ref.json.
Outputs: evaluations/phase20/divergence-analysis.json +
experiment-configurations.json. Agreement is decision-level (exact int BPM);
PCM statistics are reported per stage so effects are attributed, not lumped.
"""
import argparse
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _agree(rows, get_js, get_py):
    pairs = [(get_js(r), get_py(r)) for r in rows if 'error' not in r]
    return sum(1 for a, b in pairs if a == b), len(pairs)


def build(browser_rows, exports, ref_tracks):
    exp_by_id = {t['track_id']: t for t in exports['tracks']}
    ref_by_id = {t['track_id']: t for t in ref_tracks}
    rows = []
    for b in browser_rows:
        if 'error' in b:
            rows.append({'track_id': b.get('track_id'), 'error': b['error']})
            continue
        tid = b['track_id']
        exp = exp_by_id.get(tid, {})
        ref = ref_by_id.get(tid, {})
        expA = []
        for ci, bch in enumerate(b['expA']['browser']):
            pch = (exp.get('ffmpeg_stereo48') or [None, None])[ci] if ci < 2 else None
            if pch:
                expA.append({
                    'channel': ci, 'n_browser': bch['n'], 'n_ffmpeg': pch['n'],
                    'sha_equal': bch.get('sha256_f32') == pch['sha256_f32'],
                    'rms_browser': bch['rms'], 'rms_ffmpeg': pch['rms'],
                    'rms_ratio': round(bch['rms'] / pch['rms'], 4) if pch['rms'] else None,
                    'peak_browser': bch['peak'], 'peak_ffmpeg': pch['peak'],
                })
        rows.append({
            'track_id': tid, 'genre': b.get('genre'),
            'expA_decoder': expA,
            'expB_downmix': b['variantsB'],
            'expC_resampler': b['variantsC'],
            'python_first30_window_bpm': ref.get('python_first30_window_bpm'),
            'python_production_bpm': ref.get('python_production_bpm'),
        })
    ok = [r for r in rows if 'error' not in r]
    def agree_b(get):
        return sum(1 for r in ok if get(r) == r['python_first30_window_bpm'])
    def agree_c(get):
        return sum(1 for r in ok if get(r) == r['python_first30_window_bpm'])
    doc = {
        'generated_by': 'scripts/phase20_decode_analysis.py',
        'note': 'Decision-level (exact int BPM) agreement on identical first-30s windows unless stated. '
                'PCM stats are full-length variant renders vs first-segment Python reference where noted.',
        'n_tracks': len(rows),
        'expA_decoder': {
            'channels_compared': sum(len(r['expA_decoder']) for r in ok),
            'sha_identical': sum(1 for r in ok for c in r['expA_decoder'] if c['sha_equal']),
            'n_mismatch': sum(1 for r in ok for c in r['expA_decoder'] if c['n_browser'] != c['n_ffmpeg']),
            'rms_ratio_median': round(statistics.median(
                [c['rms_ratio'] for r in ok for c in r['expA_decoder'] if c['rms_ratio']]), 4) if ok else None,
        },
        'expB_downmix_bpm30_agreement': {
            mode: {
                'offline': agree_b(lambda r, m=mode: r['expB_downmix'][m]['offline']['bpm30']),
                'sinc': agree_b(lambda r, m=mode: r['expB_downmix'][m]['sinc']['bpm30']),
            } for mode in ('mean', 'sum', 'left')
        },
        'expC_resampler_bpm30_agreement': {
            kind: agree_c(lambda r, k=kind: r['expC_resampler'][k]['bpm30'])
            for kind in ('offline', 'sinc', 'linear')
        },
        'n_compared': len(ok),
        'rows': rows,
    }
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--browser-results', default=str(ROOT.parent / 'exp-results-raw.json'))
    ap.add_argument('--exports', default=str(ROOT.parent / 'bmd-phase20-tmp' / 'exports.json'))
    ap.add_argument('--ref', default=str(ROOT / 'evaluations/phase19/browser_ref.json'))
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase20/divergence-analysis.json'))
    ap.add_argument('--config-out', default=str(ROOT / 'evaluations/phase20/experiment-configurations.json'))
    args = ap.parse_args(argv)
    raw = json.loads(pathlib.Path(args.browser_results).read_text(encoding='utf-8'))
    if isinstance(raw, str):
        raw = json.loads(raw)
    exports = json.loads(pathlib.Path(args.exports).read_text(encoding='utf-8'))
    ref = json.loads(pathlib.Path(args.ref).read_text(encoding='utf-8'))
    doc = build(raw, exports, ref['tracks'])
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    config = {
        'generated_by': 'scripts/phase20_decode_analysis.py',
        'ffmpeg_version': exports.get('ffmpeg_version'),
        'browser': 'Chromium via Playwright (decodeAudioData @48000 context; OfflineAudioContext renders)',
        'python_reference': 'ffmpeg -ac {1,2} -ar 48000 f32le (Exp A/C inputs); production -ac 1 -ar 8000 (Phase 18/19 refs)',
        'expA': 'Chromium decodeAudioData stereo@48000 vs ffmpeg stereo@48000, per-channel stats+sha256',
        'expB': 'downmix mean|sum|left from identical Chromium-decoded channels, then Offline render vs JS windowed-sinc',
        'expC': 'identical ffmpeg mono@48000 input into Offline render vs JS sinc vs JS linear',
        'downstream_metric': 'JS window BPM (first 30 s) vs Python first30 window BPM, exact int agreement',
        'tracks': 'first 30 sampling-manifest entries (same subset as Phase 19)',
    }
    pathlib.Path(args.config_out).write_text(json.dumps(config, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"expA: {doc['expA_decoder']}")
    print(f"expB: {doc['expB_downmix_bpm30_agreement']}")
    print(f"expC: {doc['expC_resampler_bpm30_agreement']} n={doc['n_compared']}")
    print(f"-> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
