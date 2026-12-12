"""Phase 21 WP1 analysis: per-engine decode/preprocess/decision parity.

Inputs: per-engine harness outputs in %TEMP%/p21-crossbrowser/{chromium,firefox,webkit}.json
(Phase 19 decode harness) + corrected Python reference
(evaluations/phase19/browser_ref.json, regenerated post-cap-fix).
Outputs: cross-browser-matrix.json + browser-mismatch-catalog.json.
Input/decode, preprocessing (stats), and decision agreement are reported
separately — conflating them is exactly what Phase 19/20 disentangled.
"""
import argparse
import json
import pathlib
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
ENGINES = ('chromium', 'firefox', 'webkit')


def load_engine(name, base):
    path = pathlib.Path(base) / f'{name}.json'
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def build(engine_docs, ref_tracks):
    ref_by_id = {t['track_id']: t for t in ref_tracks}
    matrix = {}
    catalog = []
    for name, doc in engine_docs.items():
        if doc is None:
            matrix[name] = {'status': 'not_run'}
            continue
        if 'error' in doc or 'launch_error' in doc:
            matrix[name] = {'status': 'unavailable', 'detail': doc.get('error') or doc.get('launch_error')}
            continue
        rows = doc.get('rows') or []
        if not rows:
            matrix[name] = {'status': 'unavailable', 'detail': 'harness produced no rows (timeout/no OfflineAudioContext)'}
            continue
        decoded_ok = sum(1 for r in rows if 'error' not in r)
        agree30 = agreeprod = compared = 0
        for r in rows:
            if 'error' in r:
                catalog.append({'engine': name, 'track_id': r.get('track_id'),
                                'classification': 'Unsupported or malformed input', 'detail': r['error']})
                continue
            ref = ref_by_id.get(r['track_id'])
            if ref is None:
                continue
            compared += 1
            if r.get('js_window30_bpm') == ref.get('python_first30_window_bpm'):
                agree30 += 1
            if r.get('js_window30_bpm') == ref.get('python_production_bpm'):
                agreeprod += 1
            if r.get('js_window30_bpm') != ref.get('python_first30_window_bpm'):
                catalog.append({'engine': name, 'track_id': r['track_id'],
                                'classification': 'Refusal-semantics mismatch'
                                if r.get('js_window30_bpm') is None or ref.get('python_first30_window_bpm') is None
                                else 'Arbitration mismatch',
                                'js_window30_bpm': r.get('js_window30_bpm'),
                                'python_first30_window_bpm': ref.get('python_first30_window_bpm')})
        first = next((r for r in rows if 'error' not in r), {})
        matrix[name] = {
            'status': 'ok',
            'version': doc.get('version'),
            'rows': len(rows),
            'decode_success': decoded_ok,
            'sample_decoded': first.get('browser_decoded'),
            'downstream_bpm30_agree_python_window': agree30,
            'downstream_bpm_agree_production': agreeprod,
            'compared': compared,
            'mean_decode_ms': round(sum(r.get('decode_ms', 0) for r in rows if 'error' not in r) / max(1, decoded_ok), 1),
            'mean_render_ms': round(sum(r.get('render_ms', 0) for r in rows if 'error' not in r) / max(1, decoded_ok), 1),
        }
    return matrix, catalog


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--engine-dir', default=str(pathlib.Path(tempfile.gettempdir()) / 'p21-crossbrowser'))
    ap.add_argument('--ref', default=str(ROOT / 'evaluations/phase19/browser_ref.json'))
    ap.add_argument('--out-dir', default=str(ROOT / 'evaluations/phase21'))
    args = ap.parse_args(argv)
    docs = {name: load_engine(name, args.engine_dir) for name in ENGINES}
    ref = json.loads(pathlib.Path(args.ref).read_text(encoding='utf-8'))
    matrix, catalog = build(docs, ref['tracks'])
    out_dir = pathlib.Path(args.out_dir)
    (out_dir / 'cross-browser-matrix.json').write_text(
        json.dumps({'generated_by': 'scripts/phase21_crossbrowser.py', 'engines': matrix}, indent=1), encoding='utf-8')
    (out_dir / 'browser-mismatch-catalog.json').write_text(
        json.dumps({'generated_by': 'scripts/phase21_crossbrowser.py', 'mismatches': catalog}, indent=1), encoding='utf-8')
    for name, m in matrix.items():
        print(name, m.get('status'), m.get('downstream_bpm30_agree_python_window'), '/', m.get('compared'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
