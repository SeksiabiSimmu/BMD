"""Phase 19 WP1 analysis: browser decode vs Python ffmpeg reference.

Reads the Playwright harness output (decode-results-raw.json in the workspace
root) + evaluations/phase19/browser_ref.json and writes
evaluations/phase19/decode-parity.json with per-track classification:
identical PCM | sample-precision | resampling | duration/boundary |
channel/downmix | codec-decoder | unsupported | unresolved, plus downstream
BPM-decision impact. Measurement only — no accuracy claim.
"""
import argparse
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[1]


def classify(browser, ref):
    if 'error' in browser:
        return 'Unsupported or malformed input', 'decode failed in browser'
    bf, pf = browser['browser_first_segment'], ref['python_first_segment']
    if bf.get('sha256_f32') and pf.get('sha256_f32') == bf['sha256_f32']:
        return 'identical PCM', 'sha256 equal'
    n_diff = abs(bf['n'] - pf['n'])
    rms_rel = abs(bf['rms'] - pf['rms']) / pf['rms'] if pf['rms'] else 0.0
    if n_diff > 8000:
        return 'Duration or boundary differences', f'first-segment sample count diff {n_diff}'
    if rms_rel > 0.02:
        return 'Channel/downmix differences', f'first-segment RMS relative diff {rms_rel:.4f}'
    if bf['n'] != pf['n']:
        return 'Duration or boundary differences', f'first-segment sample count diff {n_diff}'
    return 'Resampling differences', f'same length, RMS relative diff {rms_rel:.6f}, bytes differ'


def build(browser_rows, ref_tracks):
    ref_by_id = {t['track_id']: t for t in ref_tracks}
    rows = []
    for b in browser_rows:
        ref = ref_by_id.get(b.get('track_id'))
        if ref is None:
            rows.append({'track_id': b.get('track_id'), 'classification': 'Unresolved',
                         'detail': 'no python reference'})
            continue
        cls, detail = classify(b, ref)
        downstream = None
        if 'error' not in b:
            downstream = (b.get('js_window30_bpm') == ref.get('python_window_bpm'))
        rows.append({
            'track_id': b['track_id'], 'genre': b.get('genre'),
            'classification': cls, 'detail': detail,
            'browser_decoded': b.get('browser_decoded'),
            'browser_first_segment': b.get('browser_first_segment'),
            'python_first_segment': ref['python_first_segment'],
            'n_diff': (abs(b['browser_first_segment']['n'] - ref['python_first_segment']['n'])
                       if 'error' not in b else None),
            'rms_rel_diff': (round(abs(b['browser_first_segment']['rms'] - ref['python_first_segment']['rms'])
                                   / ref['python_first_segment']['rms'], 6)
                             if 'error' not in b and ref['python_first_segment']['rms'] else None),
            'js_window30_bpm': b.get('js_window30_bpm'),
            'python_window_bpm': ref.get('python_window_bpm'),
            'python_first30_window_bpm': ref.get('python_first30_window_bpm'),
            'python_production_bpm': ref.get('python_production_bpm'),
            'downstream_bpm_agree_window': (b.get('js_window30_bpm') == ref.get('python_first30_window_bpm')
                                            if 'error' not in b else None),
            'downstream_bpm_agree_production': (b.get('js_window30_bpm') == ref.get('python_production_bpm')
                                                 if 'error' not in b else None),
            'fetch_ms': b.get('fetch_ms'), 'decode_ms': b.get('decode_ms'), 'render_ms': b.get('render_ms'),
        })
    ok = [r for r in rows if 'error' not in str(r.get('classification')) and r['classification'] != 'Unsupported or malformed input']
    from collections import Counter
    return {
        'generated_by': 'scripts/phase19_decode_analysis.py',
        'note': 'Browser Web Audio decode (Chromium) vs production ffmpeg decode. '
                'PCM identity is not expected; downstream decision impact is recorded per track.',
        'n_tracks': len(rows),
        'classifications': dict(Counter(r['classification'] for r in rows)),
        'downstream_bpm_agree_window': sum(1 for r in rows if r.get('downstream_bpm_agree_window')),
        'downstream_bpm_compared': sum(1 for r in rows if r.get('downstream_bpm_agree_window') is not None),
        'downstream_bpm_agree_production': sum(1 for r in rows if r.get('downstream_bpm_agree_production')),
        'mean_decode_ms': round(statistics.mean([r['decode_ms'] for r in rows if r.get('decode_ms') is not None]), 1) if rows else None,
        'mean_render_ms': round(statistics.mean([r['render_ms'] for r in rows if r.get('render_ms') is not None]), 1) if rows else None,
        'rows': rows,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--browser-results', default=str(ROOT.parent / 'decode-results-raw.json'))
    ap.add_argument('--ref', default=str(ROOT / 'evaluations/phase19/browser_ref.json'))
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase19/decode-parity.json'))
    args = ap.parse_args(argv)
    raw = json.loads(pathlib.Path(args.browser_results).read_text(encoding='utf-8'))
    if isinstance(raw, str):
        raw = json.loads(raw)
    ref = json.loads(pathlib.Path(args.ref).read_text(encoding='utf-8'))
    doc = build(raw, ref['tracks'])
    out = pathlib.Path(args.out)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"tracks={doc['n_tracks']} classifications={doc['classifications']}")
    print(f"downstream agree={doc['downstream_bpm_agree_window']}/{doc['downstream_bpm_compared']} "
          f"decode_ms={doc['mean_decode_ms']} render_ms={doc['mean_render_ms']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
