"""Stage-5 beat-tracker experiment (research component; production detector untouched).

Synthetic metrical suite with known ground-truth beat times -> tempo accuracy, beat
F-measure at +/-70 ms, alignment MAE, and a Cemgil-style interval-continuity fraction
(both members of a ground-truth beat pair matched and the predicted interval within
17.5% of the true interval; simplified Cemgil continuity, not the full CMLS score).
Metrical weights are ablated/tuned on this synthetic suite ONLY; the 100-track real set
(--real, needs the stage-4 downloads) is held-out validation.

Run:  python tests/beat_experiment.py [--real]
"""
import argparse
import math
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_core  # noqa: E402
import audit_bpm_key as audit  # noqa: E402
import beat_tracker  # noqa: E402

SR = audio_core.DECODE_RATE


def triplet_signal(bpm, seconds=30, seed=3):
    rng = random.Random(seed)
    buf = [0.0] * (SR * seconds)
    spb = 60.0 / bpm
    t = 0.0
    while t < seconds:
        audit._kick(buf, int(t * SR))
        for frac in (1 / 3, 2 / 3):
            audit._noise_burst(buf, int((t + frac * spb) * SR), 0.04, 0.18, rng, 100)
        t += spb
    return buf


def subdiv_signal(bpm, seconds=30, seed=3):
    """Kick on the beat, eighth-note hats between (beat = `bpm`, pulse at 2x)."""
    rng = random.Random(seed)
    buf = [0.0] * (SR * seconds)
    spb = 60.0 / bpm
    t = 0.0
    while t < seconds:
        audit._kick(buf, int(t * SR))
        audit._noise_burst(buf, int((t + spb / 2) * SR), 0.05, 0.30, rng, 80)
        t += spb
    return buf


def synth_cases():
    cases = []

    def add(name, sig, bpm, note=''):
        spb = 60.0 / bpm
        gt = [round(i * spb, 6) for i in range(int(30 / spb))]
        cases.append((name, sig, bpm, gt, note))

    add('four_floor120', audit.bpm_signal(120, 'four_floor'), 120)
    add('subdiv60', subdiv_signal(60), 60)
    add('hiphop72', audit.bpm_signal(72, 'hiphop'), 72)
    add('swung89', audit.bpm_signal(89, 'swung_eighths'), 89)
    add('syncop140', audit.bpm_signal(140, 'syncopated_eighths'), 140)
    add('dnb174', audit.bpm_signal(174, 'dnb_hats'), 174)
    add('ff240', audit.bpm_signal(240, 'four_floor'), 240)
    add('triplet90', triplet_signal(90), 90)
    add('halftime100', audit.bpm_signal(100, 'sparse_half'), 100, note='ambiguous by construction')
    add('rock95', audit.bpm_signal(95, 'rock'), 95)
    return cases


def beat_metrics(gt, pred, tol=0.07):
    """Greedy sequential matching within tol; returns (F1, alignment MAE, continuity)."""
    if not gt or not pred:
        return 0.0, 0.0, 0.0
    matched_gt = {}
    used = set()
    errors = []
    for gi, g in enumerate(gt):
        best, best_err = None, tol
        for pi, p in enumerate(pred):
            if pi in used:
                continue
            err = abs(p - g)
            if err <= best_err:
                best, best_err = pi, err
        if best is not None:
            used.add(best)
            matched_gt[gi] = best
            errors.append(best_err)
    precision = len(used) / len(pred)
    recall = len(matched_gt) / len(gt)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    mae = sum(errors) / len(errors) if errors else 0.0
    continuity_hits = total_pairs = 0
    for gi in range(len(gt) - 1):
        if gi in matched_gt and gi + 1 in matched_gt:
            total_pairs += 1
            true_interval = gt[gi + 1] - gt[gi]
            pred_interval = pred[matched_gt[gi + 1]] - pred[matched_gt[gi]]
            if true_interval > 0 and abs(pred_interval - true_interval) <= 0.175 * true_interval:
                continuity_hits += 1
    continuity = continuity_hits / total_pairs if total_pairs else 0.0
    return f1, mae, continuity


def run_synth(weight_sets):
    cases = synth_cases()
    for label, weights in weight_sets:
        tempo_ok = 0
        f1s = []
        print(f"\n[{label}] weights={weights}")
        for name, sig, bpm, gt, note in cases:
            prod = audio_core.detect_bpm(sig)
            result = beat_tracker.track_beats(sig, weights=weights)
            got = result['bpm']
            ok = got is not None and abs(got - bpm) <= max(1, 0.02 * bpm)
            tempo_ok += ok
            f1, mae, cont = beat_metrics(gt, result['beats'])
            f1s.append(f1)
            print(f"  {name:14s} ref={bpm:3d} prod={prod} tracker={got} "
                  f"alt={result['alt_bpm']} contested={result['contested']} "
                  f"F1={f1:.2f} MAE={mae * 1000:.0f}ms cont={cont:.2f} {note}")
        print(f"  -> tempo {tempo_ok}/{len(cases)}, mean beat F1 {statistics.mean(f1s):.2f}")


def run_real():
    import json
    import os
    import subprocess
    ffmpeg = os.environ.get('BMD_TEST_TOOLS', '/tmp/audit/testtools')
    ff = str(Path(ffmpeg) / 'ffmpeg.exe')
    fp = str(Path(ffmpeg) / 'ffprobe.exe')
    if not Path(ff).exists():
        print('--real: ffmpeg not found at', ff, '(set BMD_TEST_TOOLS); skipping')
        return

    def jc(_job, args, timeout, binary=False):
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout)
        return r.returncode, (r.stdout if binary else r.stdout.decode('utf-8', 'replace'))

    base = Path(os.environ.get('BMD_REAL_DIR', r'C:/Users/Simon/AppData/Local/Temp/audit/real'))
    results = json.loads(Path(
        r'C:/Users/Simon/AppData/Local/Temp/audit/real/results100.json').read_text())
    refs = {r['track']: r['ref'] for r in results}
    prod = {r['track']: r.get('got') for r in results}
    counts = {'prod': 0, 'tracker': 0, 'combined': 0}
    n = 0
    for fn, ref in refs.items():
        path = base / fn
        if not path.exists():
            continue
        segments = audio_core.decode_segments(jc, 'b', str(path), ffmpeg=ff, ffprobe=fp)
        if not segments:
            continue
        readings = []
        for _off, seg in segments:
            # Track in 30 s windows like production (a 120 s segment in one call is
            # needlessly slow in pure Python and no more accurate).
            for start in range(0, max(1, len(seg) - 8000 * 30 + 1), 8000 * 30) \
                    if len(seg) >= 8000 * 30 else [0]:
                readings.append(beat_tracker.track_beats(seg[start:start + 8000 * 30]))
        votes = [r['bpm'] for r in readings if r['bpm']]
        if not votes:
            tracker_bpm = None
        else:
            tracker_bpm = statistics.median(votes)
        prod_bpm = prod.get(fn)
        combined = tracker_bpm if (tracker_bpm and readings and
                                   max(r['confidence'] for r in readings) >= 0.6) else prod_bpm
        n += 1
        for key, value in (('prod', prod_bpm), ('tracker', tracker_bpm), ('combined', combined)):
            if value is not None and abs(value - ref) <= max(1, 0.01 * ref):
                counts[key] += 1
        print(f"{fn:38s} ref={ref:3d} prod={prod_bpm} tracker={tracker_bpm} combined={combined}")
    print(f"\nreal n={n}: exact prod={counts['prod']} tracker={counts['tracker']} combined={counts['combined']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--real', action='store_true')
    args = parser.parse_args()
    t0 = time.time()
    run_synth([
        ('harm-only', {}),
        ('kick-only', {'kick': 1.5}),
        ('snare-only', {'snare': 3.0}),
        ('combined (default)', dict(beat_tracker.DEFAULT_WEIGHTS)),
    ])
    print(f"\nsynth wall time {time.time() - t0:.0f}s")
    if args.real:
        run_real()
    return 0


if __name__ == '__main__':
    sys.exit(main())
