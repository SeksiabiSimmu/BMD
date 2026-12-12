"""Phase 21 WP2: quantify the decode-span migration (truncation fix) impact.

Old behaviour (pre-fix helper.command 1,600,000-byte tail cap): decode_mono's
120 s opening decode (960,000 f32 samples = 3,840,000 bytes) was truncated to
its last 400,000 samples — short-track analysis heard the file tail.
Corrected behaviour: the full opening segment reaches the detectors.

For every corpus track (all 120 s previews take the decode_mono path):
old = analyse_segments([(0.0, last400k of corrected segment)])
new = analyse_segments over the corrected segments (Phase 18 exports).
Differences are attributable to changed audio span only — detectors identical.
Output: evaluations/phase21/decode-span-migration.json
"""
import argparse
import json
import pathlib
import struct
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E986

EXPORT18 = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase18-parity'
TAIL_SAMPLES = 400000  # 1,600,000 bytes / 4


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase21/decode-span-migration.json'))
    args = ap.parse_args(argv)
    doc = json.loads((EXPORT18 / 'python_results.json').read_text(encoding='utf-8'))
    rows = []
    for r in doc['rows']:
        if 'error' in r:
            rows.append({'track_id': r['track_id'], 'error': 'decode_failed'})
            continue
        blob = (EXPORT18 / 'raw' / r['raw_file']).read_bytes()
        all_samples = struct.unpack(f'<{len(blob) // 4}f', blob)
        segments = []
        for s in r['segments']:
            segments.append((s['offset'], all_samples[s['start']:s['start'] + s['samples']]))
        # Old behaviour only differs on the decode_mono path (single segment);
        # simulate the tail truncation on that segment exactly as the cap did.
        old_segments = []
        for off, samples in segments:
            if len(samples) * 4 > 1_600_000:
                samples = samples[-TAIL_SAMPLES:]
            old_segments.append((off, samples))
        old = ac.analyse_segments(old_segments)
        new_detail = {'bpm': r['python_bpm'], 'confidence': r['python_bpm_confidence'],
                      'alt_bpm': r['python_alt_bpm'], 'ambiguity': r['python_ambiguity'],
                      'e1_applied': r['python_e1_applied']}
        rows.append({
            'track_id': r['track_id'], 'genre': r['genre'],
            'old_bpm': old['tempo']['bpm'], 'new_bpm': new_detail['bpm'],
            'old_confidence': round(old['tempo']['confidence'], 4),
            'new_confidence': new_detail['confidence'],
            'old_key': old['key'], 'new_key': r['python_prod_key'],
            'old_e1': bool(old['tempo'].get('e1_applied')), 'new_e1': bool(new_detail['e1_applied']),
            'old_ambiguity': old['tempo']['ambiguity'], 'new_ambiguity': new_detail['ambiguity'],
            'span_affected': old_segments != segments,
        })
        print(f"{r['track_id']}: old_bpm={old['tempo']['bpm']} new_bpm={new_detail['bpm']} "
              f"old_key={old['key']} new_key={r['python_prod_key']}")
    ok = [r for r in rows if 'error' not in r]
    affected = [r for r in ok if r['span_affected']]
    summary = {
        'n_tracks': len(rows),
        'n_span_affected': len(affected),
        'bpm_changed': sum(1 for r in ok if r['old_bpm'] != r['new_bpm']),
        'key_changed': sum(1 for r in ok if r['old_key'] != r['new_key']),
        'refusal_bpm_gained': sum(1 for r in ok if r['old_bpm'] is None and r['new_bpm'] is not None),
        'refusal_bpm_lost': sum(1 for r in ok if r['old_bpm'] is not None and r['new_bpm'] is None),
        'refusal_key_gained': sum(1 for r in ok if r['old_key'] is None and r['new_key'] is not None),
        'refusal_key_lost': sum(1 for r in ok if r['old_key'] is not None and r['new_key'] is None),
        'e1_flips': sum(1 for r in ok if r['old_e1'] != r['new_e1']),
        'examples': [r for r in ok if r['old_bpm'] != r['new_bpm'] or r['old_key'] != r['new_key']][:12],
        'note': 'Old span = last 400k samples of the corrected segment (exact tail-cap simulation). '
                'Detector code identical both sides; differences are audio-span only.',
    }
    doc_out = {'generated_by': 'scripts/phase21_span_audit.py', 'summary': summary, 'rows': rows}
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc_out, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(summary, indent=1)[:1200])
    print(f"-> {out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
