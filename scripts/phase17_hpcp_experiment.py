"""Phase 17 WP6/WP7: HPCP refusal-recovery experiment on all 200 persistent tracks.

Policies (defined before looking at any labels — none exist):
  A (current): HPCP+EDMA key; refusal stays refusal.
  B (unconditional fallback): Goertzel+KK answers whenever HPCP refuses.
  C (confidence-gated fallback): Goertzel answers on HPCP refusal only when
     its tonic margin >= 0.10 (2x production gate), mode margin >= 0.03
     (2x production gate) and fit >= 0.55 (above production KEY_MIN_FIT 0.45).
These constants are a pre-registered candidate definition, NOT fitted (there
are no human labels to fit against). This run quantifies COVERAGE and refusal
reasons on real audio; accuracy per policy awaits adjudicated human labels.
Production code is untouched: scoring below replicates _score_key's gates
using audio_core's own _correlate/profiles so refusal reasons are attributed
exactly. E1 recount uses the production detail dict (e1_applied markers).
"""
import argparse
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORT_DIR = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase17-experiment'
os.environ.setdefault('BMD_DATA_DIR', str(EXPORT_DIR / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(EXPORT_DIR / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E402
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'
C_TONIC_MARGIN = 0.10
C_MODE_MARGIN = 0.03
C_MIN_FIT = 0.55


def score_with_reason(chromas, weights, major_profile, minor_profile):
    """Replicates _score_key returning (key|None, reason, margins)."""
    if not chromas:
        return None, 'no_chroma', {}
    weight_total = sum(weights)
    scores = {}
    for tonic in range(12):
        for mode, profile in (('', major_profile), ('m', minor_profile)):
            total = 0.0
            for weight, chroma in zip(weights, chromas):
                total += weight * ac._correlate(chroma[tonic:] + chroma[:tonic], profile)
            scores[(tonic, mode)] = total / weight_total
    tonic_score = {t: max(scores[(t, '')], scores[(t, 'm')]) for t in range(12)}
    ranked = sorted(tonic_score, key=tonic_score.get, reverse=True)
    tonic, second = ranked[:2]
    margins = {'tonic_margin': round(tonic_score[tonic] - tonic_score[second], 4)}
    if tonic_score[tonic] - tonic_score[second] < ac.KEY_TONIC_MARGIN:
        return None, 'tonic_margin', margins
    major_score, minor_score = scores[(tonic, '')], scores[(tonic, 'm')]
    margins['mode_margin'] = round(abs(major_score - minor_score), 4)
    if abs(major_score - minor_score) < ac.KEY_MODE_MARGIN:
        return None, 'mode_margin', margins
    mode = '' if major_score > minor_score else 'm'
    margins['fit'] = round(scores[(tonic, mode)], 4)
    if scores[(tonic, mode)] < ac.KEY_MIN_FIT:
        return None, 'min_fit', margins
    return ac._PITCHES[tonic] + mode, 'answered', margins


def fallback_chromas(segments):
    """Replicates detect_key_segments' fallback block selection + chroma (no scoring)."""
    clean = [(o, s) for o, s in segments if s is not None and len(s) and ac._all_finite(s)]
    size = ac.DECODE_RATE * ac._KEY_WINDOW
    blocks = []
    for _, samples in clean:
        for start in range(0, len(samples) - size + 1, size):
            block = samples[start:start + size]
            if sum(v * v for v in block) / size >= 1e-7:
                blocks.append(block)
    if len(blocks) > ac._MAX_KEY_WINDOWS:
        picks = sorted({round(i * (len(blocks) - 1) / (ac._MAX_KEY_WINDOWS - 1))
                        for i in range(ac._MAX_KEY_WINDOWS)})
        blocks = [blocks[i] for i in picks]
    chromas = [ac._chroma(ac._octave_powers(b)) for b in blocks]
    weights = [1.0] * len(blocks)
    if len(blocks) > 2:
        weights[0] = weights[-1] = 1.5
    return chromas, weights


def policy_c_accepts(margins):
    return (margins.get('tonic_margin', 0) >= C_TONIC_MARGIN
            and margins.get('mode_margin', 0) >= C_MODE_MARGIN
            and margins.get('fit', 0) >= C_MIN_FIT)


def summarize(rows):
    ok = [r for r in rows if 'error' not in r]
    return {
        'n_tracks': len(rows),
        'n_scored': len(ok),
        'n_decode_failed': len(rows) - len(ok),
        'coverage': {
            'A_production': sum(1 for r in ok if r['prod_key'] is not None),
            'B_unconditional_fallback': sum(1 for r in ok if r['policy_b_key'] is not None),
            'C_gated_fallback': sum(1 for r in ok if r['policy_c_key'] is not None),
        },
        'production_refusal_reasons': dict(Counter(r['prod_reason'] for r in ok)),
        'fallback_only_tracks': sum(1 for r in ok if r['prod_key'] is None and r['fb_key'] is not None),
        'both_answer_agree': sum(1 for r in ok
                                 if r['prod_key'] is not None and r['fb_key'] == r['prod_key']),
        'both_answer_disagree': sum(1 for r in ok
                                    if r['prod_key'] is not None and r['fb_key'] is not None
                                    and r['fb_key'] != r['prod_key']),
        'e1_swaps': [r['track_id'] for r in ok if r.get('e1_applied')],
        'e1_swaps_dnb': [r['track_id'] for r in ok if r.get('e1_applied') and r.get('genre') == 'Drum & Bass'],
        'note': 'Coverage/agreement only — NO accuracy claim (0 human labels). '
                'Policy C constants pre-registered in this file, not fitted.',
    }


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    return shutil.which('ffmpeg') or 'ffmpeg'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ffmpeg', default=None)
    ap.add_argument('--ffprobe', default=None)
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase17-hpcp-experiment.json'))
    args = ap.parse_args(argv)
    ffmpeg = find_ffmpeg(args.ffmpeg)
    ffprobe = args.ffprobe or str(pathlib.Path(ffmpeg).with_name('ffprobe.exe'))
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    helper.open_store(str(EXPORT_DIR / 'exp.db'))
    added = helper.STORE.enqueue([{'id': 'phase17exp'}], metadata=False, normalize=False)['added']
    job_id = added[0] if added else helper.STORE.enqueue(
        [{'id': f'phase17exp{int(time.time())}'}], metadata=False, normalize=False)['added'][0]
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    np = ac._numpy_or_none()
    rows = []
    for entry in sampling['entries']:
        tid = entry['track_id']
        segments = ac.decode_segments(_runner, job_id, AUDIO_DIR / f'{tid}.mp3',
                                      ffmpeg=ffmpeg, ffprobe=ffprobe)
        if not segments:
            rows.append({'track_id': tid, 'error': 'decode_failed'})
            continue
        detail = ac.bpm_from_segments(segments)
        prod_key, prod_reason, prod_margins = (None, 'no_numpy', {})
        if np is not None:
            try:
                chroma = ac._hpcp_chroma(segments, np)
            except Exception:
                chroma = None
            if chroma:
                prod_key, prod_reason, prod_margins = score_with_reason(
                    [chroma], [1.0], ac._EDMA_MAJOR, ac._EDMA_MINOR)
            else:
                prod_reason = 'no_chroma'
        fb_key, fb_reason, fb_margins = None, 'not_computed', {}
        if prod_key is None:  # fallback only matters where production refuses (policies B/C)
            chromas, weights = fallback_chromas(segments)
            fb_key, fb_reason, fb_margins = score_with_reason(chromas, weights, ac._MAJOR, ac._MINOR)
        rows.append({
            'track_id': tid, 'genre': entry.get('genre'),
            'prod_key': prod_key, 'prod_reason': prod_reason, 'prod_margins': prod_margins,
            'fb_key': fb_key, 'fb_reason': fb_reason, 'fb_margins': fb_margins,
            'policy_b_key': prod_key if prod_key is not None else fb_key,
            'policy_c_key': prod_key if prod_key is not None else (fb_key if policy_c_accepts(fb_margins) else None),
            'bpm': detail['bpm'], 'e1_applied': bool(detail.get('e1_applied')),
            'e1_original_bpm': detail.get('e1_original_bpm'),
        })
        print(f"{tid} ({entry.get('genre')}): prod={prod_key}/{prod_reason} fb={fb_key} e1={detail.get('e1_applied')}")
    doc = {'generated_by': 'scripts/phase17_hpcp_experiment.py',
           'policy_c_constants': {'tonic_margin_min': C_TONIC_MARGIN, 'mode_margin_min': C_MODE_MARGIN,
                                  'fit_min': C_MIN_FIT},
           'summary': summarize(rows), 'rows': rows}
    pathlib.Path(args.out).write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(doc['summary'], indent=1))
    print(f"-> {args.out}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
