"""Stage 6 bench over the Tier-S synthetic corpus (fresh, independent data).

One production decode per track, then:
  - BPM structured result (production bpm_from_segments) + per-candidate features
    (grid concentration, kick-band periodicity, third-stability) for primary and
    alternative candidates (R1 evidence).
  - Key: SHIP (production dispatch) and thirds-pooled HPCP variants from
    key_experiment (R2 confirmation), plus modal-template residual features (R4).
Raw rows are written to --out (keep outside the repo); summaries land in
evaluations/stage6-*.{csv,json} via the analysis step.
"""
import argparse
import json
import math
import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
sys.path.insert(0, str(ROOT / 'tests'))

import audio_core  # noqa: E402
import key_benchmark as bench  # noqa: E402
import key_experiment as kx  # noqa: E402

MODAL_PARENT_OFFSET = {'dorian': 2, 'phrygian': 4, 'lydian': 5, 'mixolydian': 7, 'aeolian': 9, 'locrian': 11}


MODAL_SCALES = {
    'dorian': [0, 2, 3, 5, 7, 9, 10], 'phrygian': [0, 1, 3, 5, 7, 8, 10],
    'lydian': [0, 2, 4, 6, 7, 9, 11], 'mixolydian': [0, 2, 4, 5, 7, 9, 10],
    'aeolian': [0, 2, 3, 5, 7, 8, 10], 'locrian': [0, 1, 3, 5, 6, 8, 10],
}


def modal_templates():
    """(tonic_pc, mode_name) -> constructed 12-vector template.

    Weights: tonic 1.0, dominant (scale degree 5) 0.65, other scale pcs 0.45,
    non-scale pcs 0.06 (small floor so correlations stay defined). These are
    constructed diatonic templates, NOT published profile values — the R4 probe
    tests whether pc-set fit alone separates modal from major/minor winners.
    (Rotating KK profiles by parent tonic degenerates to the major fit and was
    rejected during smoke testing.)
    """
    templates = {}
    for mode, scale in MODAL_SCALES.items():
        for tonic in range(12):
            vec = []
            for pc in range(12):
                rel = (pc - tonic) % 12
                if rel == 0:
                    vec.append(1.0)
                elif rel == scale[4]:
                    vec.append(0.65)
                elif rel in scale:
                    vec.append(0.45)
                else:
                    vec.append(0.06)
            templates[(tonic, mode)] = tuple(vec)
    return templates


def modal_features(chroma):
    """Best modal-template correlation vs best major/minor correlation (KK profiles)."""
    if not chroma:
        return {'modal_gap': 0.0, 'best_modal': None}
    templates = modal_templates()
    best_modal, best_name = -2.0, None
    for (tonic, mode), template in templates.items():
        score = audio_core._correlate(chroma, template)
        if score > best_modal:
            best_modal, best_name = score, f"{audio_core._PITCHES[tonic]} {mode}"
    major_best = max(audio_core._correlate(list(chroma[t:]) + list(chroma[:t]), audio_core._MAJOR)
                     for t in range(12))
    minor_best = max(audio_core._correlate(list(chroma[t:]) + list(chroma[:t]), audio_core._MINOR)
                     for t in range(12))
    best_mm = max(major_best, minor_best)
    return {'modal_gap': round(best_modal - best_mm, 4), 'best_modal': best_name,
            'best_modal_fit': round(best_modal, 4), 'best_mm_fit': round(best_mm, 4)}


def candidate_features(samples, tempo):
    """Grid concentration + kick periodicity + stability for one candidate tempo."""
    if not samples or not tempo:
        return {'grid_conc': 0.0, 'kick_periodicity': 0.0, 'stability': 0.0}
    rms = audio_core._rms_envelope(samples)
    env = [max(0.0, b - a) for a, b in zip(rms, rms[1:])]
    if not env or max(env) <= 0:
        return {'grid_conc': 0.0, 'kick_periodicity': 0.0, 'stability': 0.0}
    frame_rate = audio_core.DECODE_RATE / 128.0
    period = frame_rate * 60.0 / tempo

    def grid_conc(segment):
        bins = [0.0] * 16
        for i, v in enumerate(segment):
            bins[int((i % period) / period * 16) % 16] += v
        total = sum(bins)
        return max(bins) / total if total > 0 else 0.0

    thirds = [env[i * len(env) // 3:(i + 1) * len(env) // 3] for i in range(3)]
    # Kick-band periodicity: magnitude of the onset envelope at the candidate frequency,
    # computed on a lightly low-passed envelope (moving average over ~1/8 beat).
    lp = []
    acc = 0.0
    span = max(1, int(period // 8))
    for i, v in enumerate(env):
        acc += v
        if i >= span:
            acc -= env[i - span]
        lp.append(acc / min(i + 1, span))
    omega = 2 * math.pi * (tempo / 60.0) / frame_rate
    re = sum(v * math.cos(omega * i) for i, v in enumerate(lp))
    im = sum(v * math.sin(omega * i) for i, v in enumerate(lp))
    mean_lp = sum(lp) / len(lp) or 1.0
    kick = math.hypot(re, im) / (len(lp) * mean_lp * 0.5) if mean_lp else 0.0
    return {'grid_conc': round(grid_conc(env), 4), 'kick_periodicity': round(kick, 4),
            'stability': round(min(grid_conc(t) for t in thirds if t), 4)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--corpus', required=True, help='Tier-S corpus dir containing manifest.json + wavs')
    ap.add_argument('--out', required=True)
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--limit', type=int, default=0)
    args = ap.parse_args(argv)

    corpus = pathlib.Path(args.corpus)
    manifest = json.loads((corpus / 'manifest.json').read_text(encoding='utf-8'))
    entries = manifest['entries']
    if args.limit:
        entries = entries[:args.limit]
    job_command = bench.ffmpeg_command_factory(args.ffmpeg)
    ffprobe = args.ffmpeg.replace('ffmpeg', 'ffprobe')
    rows = []
    started = time.time()
    for entry in entries:
        t0 = time.time()
        track = corpus / entry['file']
        segments = audio_core.decode_segments(job_command, 'bench6', track,
                                              ffmpeg=args.ffmpeg, ffprobe=ffprobe)
        bpm_detail = audio_core.bpm_from_segments(segments) if segments else {}
        ship = audio_core.detect_key_segments(segments)
        ship_detail = kx.classify_hpcp(segments, 'edma', use_tuning=False)
        ship_detail['key'] = ship
        pooled_mean = kx.classify_hpcp_pooled(segments, 'edma', 'mean')
        pooled_med = kx.classify_hpcp_pooled(segments, 'edma', 'median')
        # Modal residuals from the shipped pooled HPCP chroma (first-stretch semantics).
        chromas = kx.hpcp_chroma(segments, tuning_cents=0.0)
        modal = modal_features(chromas[0]) if chromas else {'modal_gap': 0.0, 'best_modal': None}
        samples = next((s for _, s in segments if s), ())
        cand_feats = {}
        for label, tempo in (('primary', bpm_detail.get('bpm')), ('alternative', bpm_detail.get('alt_bpm'))):
            if tempo:
                cand_feats[label] = candidate_features(samples, tempo)
        rows.append({
            'track_id': entry['track_id'], 'cell': entry['cell'], 'genre': entry['genre'],
            'gt_keys': entry['gt_keys'], 'gt_bpm': entry['bpm'], 'mode_family': entry['mode_family'],
            'detune_cents': entry['detune_cents'],
            'bpm': bpm_detail, 'bpm_features': cand_feats,
            'key_SHIP': ship_detail, 'key_POOL_MEAN': pooled_mean, 'key_POOL_MED': pooled_med,
            'modal': modal, 'latency_s': round(time.time() - t0, 3),
        })
    result = {'corpus_tracks': len(manifest['entries']), 'n': len(rows),
              'wall_s': round(time.time() - started, 1), 'rows': rows,
              'manifest_sha256': bench.sha256(corpus / 'manifest.json')}
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    print(f"wrote {args.out} rows={len(rows)} wall={result['wall_s']}s")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
