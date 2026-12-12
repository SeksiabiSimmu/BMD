"""Phase 20 WP4 analysis: browser-200 benchmark vs corrected Python reference.

Reads the Playwright bench200 output + the post-fix Phase 18 python_results
(%TEMP%/bmd-phase18-parity/) and writes evaluations/phase20/decode-parity.json
+ mismatch-catalog.json. Classifications follow the Phase 18 vocabulary.
Agreement = runtime parity on identical files through different decoders —
not accuracy vs humans (0 labels).
"""
import argparse
import json
import pathlib
import statistics

ROOT = pathlib.Path(__file__).resolve().parents[1]


def classify_bpm(js_bpm, py_bpm):
    if js_bpm == py_bpm:
        return None
    if js_bpm is None or py_bpm is None:
        return 'Refusal-semantics mismatch'
    ratio = js_bpm / py_bpm
    if abs(ratio - 2) <= 0.04 or abs(ratio - 0.5) <= 0.01:
        return 'Arbitration mismatch'
    return 'Algorithm implementation mismatch'


def classify_key(js_key, py_key):
    if js_key == py_key:
        return None
    if js_key is None or py_key is None:
        return 'Refusal-semantics mismatch'
    tonic = lambda k: k[:-1] if k.endswith('m') else k
    mode = lambda k: 'm' if k.endswith('m') else ''
    if tonic(js_key) == tonic(py_key) and mode(js_key) != mode(py_key):
        return 'Arbitration mismatch'
    return 'Algorithm implementation mismatch'


def build(bench_rows, py_rows):
    py_by_id = {r['track_id']: r for r in py_rows if 'error' not in r}
    rows = []
    catalog = []
    for b in bench_rows:
        tid = b.get('track_id')
        py = py_by_id.get(tid)
        if 'error' in b or py is None:
            rows.append({'track_id': tid, 'genre': b.get('genre'), 'error': b.get('error', 'no python reference')})
            catalog.append({'track_id': tid, 'kind': 'decode', 'classification': 'Input/decode mismatch',
                            'detail': b.get('error', 'no python reference')})
            continue
        bpm_class = classify_bpm(b.get('js_bpm'), py.get('python_bpm'))
        if bpm_class:
            catalog.append({'track_id': tid, 'genre': b.get('genre'), 'kind': 'bpm',
                            'classification': bpm_class, 'js_bpm': b.get('js_bpm'),
                            'python_bpm': py.get('python_bpm'), 'js_e1': b.get('js_e1_applied'),
                            'python_e1': py.get('python_e1_applied')})
        key_class = classify_key(b.get('js_key'), py.get('python_prod_key'))
        if key_class:
            catalog.append({'track_id': tid, 'genre': b.get('genre'), 'kind': 'key',
                            'classification': key_class, 'js_key': b.get('js_key'),
                            'python_key': py.get('python_prod_key'), 'python_reason': py.get('python_prod_reason')})
        rows.append({
            'track_id': tid, 'genre': b.get('genre'),
            'js_bpm': b.get('js_bpm'), 'python_bpm': py.get('python_bpm'),
            'bpm_agree': b.get('js_bpm') == py.get('python_bpm'),
            'js_key': b.get('js_key'), 'python_key': py.get('python_prod_key'),
            'key_agree': b.get('js_key') == py.get('python_prod_key'),
            'js_fetch_ms': b.get('fetch_ms'), 'js_decode_ms': b.get('decode_ms'),
            'js_preprocess_ms': b.get('preprocess_ms'), 'js_bpm_ms': b.get('bpm_ms'), 'js_key_ms': b.get('key_ms'),
            'python_decode_ms': py.get('python_decode_ms'), 'python_bpm_ms': py.get('python_bpm_ms'),
            'python_key_ms': py.get('python_key_ms'),
            'mono8_n': b.get('mono8_n'),
            'python_segment_samples': sum(s['samples'] for s in py.get('segments', [])),
        })
    ok = [r for r in rows if 'error' not in r]
    mean = lambda xs: round(statistics.mean(xs), 1) if xs else None
    by_class = {}
    for c in catalog:
        by_class[c['classification']] = by_class.get(c['classification'], 0) + 1
    from collections import Counter
    return {
        'generated_by': 'scripts/phase20_bench_analysis.py',
        'note': 'Browser decode (Chromium Web Audio) + deterministic JS preprocessing vs Python ffmpeg '
                'production, per-track decision agreement. NOT human accuracy (0 labels).',
        'n_tracks': len(rows),
        'n_scored': len(ok),
        'bpm_agree': sum(1 for r in ok if r['bpm_agree']),
        'key_agree': sum(1 for r in ok if r['key_agree']),
        'bpm_agree_by_genre': dict(Counter(r['genre'] for r in ok if r['bpm_agree'])),
        'key_agree_by_genre': dict(Counter(r['genre'] for r in ok if r['key_agree'])),
        'genre_totals': dict(Counter(r['genre'] for r in ok)),
        'mismatch_by_classification': by_class,
        'timing_means_ms': {
            'js_fetch': mean([r['js_fetch_ms'] for r in ok]),
            'js_decode': mean([r['js_decode_ms'] for r in ok]),
            'js_preprocess': mean([r['js_preprocess_ms'] for r in ok]),
            'js_bpm': mean([r['js_bpm_ms'] for r in ok]),
            'js_key': mean([r['js_key_ms'] for r in ok]),
            'python_decode': mean([r['python_decode_ms'] for r in ok]),
            'python_bpm': mean([r['python_bpm_ms'] for r in ok]),
            'python_key': mean([r['python_key_ms'] for r in ok]),
        },
        'rows': rows,
    }, catalog


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--bench', default=str(ROOT.parent / 'bench200-results-raw.json'))
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase20/decode-parity.json'))
    args = ap.parse_args(argv)
    import tempfile
    py_path = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase18-parity' / 'python_results.json'
    bench = json.loads(pathlib.Path(args.bench).read_text(encoding='utf-8'))
    if isinstance(bench, str):
        bench = json.loads(bench)
    py = json.loads(py_path.read_text(encoding='utf-8'))
    doc, catalog = build(bench, py['rows'])
    out = pathlib.Path(args.out)
    doc['mismatch_catalog'] = catalog
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    cat_path = out.parent / 'mismatch-catalog.json'
    cat_path.write_text(json.dumps({'generated_by': doc['generated_by'], 'mismatches': catalog,
                                    'by_classification': doc['mismatch_by_classification']}, indent=1), encoding='utf-8')
    print(f"bpm {doc['bpm_agree']}/{doc['n_scored']} key {doc['key_agree']}/{doc['n_scored']} "
          f"mismatches={doc['mismatch_by_classification']}")
    print(doc['timing_means_ms'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
