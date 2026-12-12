"""Phase 16 WP5: evidence investigations on existing real-audio parity data.

No detector behaviour is changed and no thresholds are fitted. Inputs:
evaluations/real-audio-parity-report.json (30 persistent tracks, Python vs JS)
and, when present, the exported first-segment PCM in %TEMP%/bmd-phase15-parity/raw
for an E1 recount on first segments. Output:
evaluations/phase16-investigations.json.

Findings are descriptive statistics over verifier-free data (runtime agreement),
labelled as such — they are NOT accuracy vs human ground truth (0 labels exist).
"""
import argparse
import json
import pathlib
import struct
import sys
import tempfile
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
RAW_DIR = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase15-parity' / 'raw'


def summarize_key(rows):
    both_none = prod_only = fb_only = both_answer = both_agree = 0
    for r in rows:
        prod, fb = r.get('python_production_key'), r.get('python_fallback_key')
        if prod is None and fb is None:
            both_none += 1
        elif prod is not None and fb is None:
            prod_only += 1
        elif prod is None and fb is not None:
            fb_only += 1
        else:
            both_answer += 1
            both_agree += prod == fb
    return {
        'n': len(rows), 'both_refuse': both_none,
        'production_only_answers': prod_only, 'fallback_only_answers': fb_only,
        'both_answer': both_answer, 'both_answer_agree': both_agree,
        'note': 'Production is HPCP+EDMA (refusal is final); fallback is Goertzel+KK (the JS port target). '
                'Refusal divergence is algorithm policy, not port error.',
    }


def summarize_bpm(rows):
    cats = Counter()
    for r in rows:
        prod, win = r.get('python_production_bpm'), r.get('python_window_bpm')
        if prod is None and win is None:
            cats['both_refuse'] += 1
        elif prod is None or win is None:
            cats['one_refuses'] += 1
        elif prod == win:
            cats['production_eq_window'] += 1
        elif prod == 2 * win or win == 2 * prod:
            cats['octave_between_window_and_production'] += 1
        else:
            cats['other'] += 1
    return {'n': len(rows), 'categories': dict(cats),
            'note': 'Window = detect_bpm(first segment, multi-window aggregate); production adds E1. '
                    'Octave gaps here trace to aggregation/E1 stages, investigated in Phase 15.'}


def recount_e1(track_ids):
    """Re-run production detail on exported first segments; count E1 swaps. {} if raws absent."""
    if not RAW_DIR.exists():
        return {}
    import audio_core as ac
    swapped = []
    for tid in track_ids:
        path = RAW_DIR / f'{tid}.f32'
        if not path.exists():
            continue
        data = path.read_bytes()
        samples = list(struct.unpack(f'<{len(data) // 4}f', data))
        detail = ac.detect_bpm_detailed(samples)
        if detail.get('e1_applied'):
            swapped.append({'track_id': tid, 'window_aggregate_bpm': detail['bpm'],
                            'e1_original_bpm': detail.get('e1_original_bpm')})
    return {'n_first_segments': len(track_ids), 'e1_swaps_on_first_segments': swapped,
            'note': 'First-segment recount only (not full multi-segment production detail).'}


def build(parity_rows):
    return {
        'generated_by': 'scripts/phase16_investigations.py',
        'labels_status': 'no human labels exist (0/200); all figures are runtime/detector agreement, not accuracy',
        'key_hpcp_vs_goertzel': summarize_key(parity_rows),
        'bpm_window_vs_production': summarize_bpm(parity_rows),
        'e1_recount': recount_e1([r['track_id'] for r in parity_rows]),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--parity', default=str(ROOT / 'evaluations/real-audio-parity-report.json'))
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase16-investigations.json'))
    args = ap.parse_args(argv)
    parity = json.loads(pathlib.Path(args.parity).read_text(encoding='utf-8'))
    rows = [r for r in parity['rows'] if 'error' not in r]
    doc = build(rows)
    out = pathlib.Path(args.out)
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"key: {doc['key_hpcp_vs_goertzel']}")
    print(f"bpm: {doc['bpm_window_vs_production']}")
    print(f"e1 swaps (first segments): {doc['e1_recount'].get('e1_swaps_on_first_segments')}")
    print(f"-> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
