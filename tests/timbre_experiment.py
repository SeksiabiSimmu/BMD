"""Stage-6 timbre experiment: DSP event classifier + tracker integration test.

Sections:
  isolated  - single synthetic events in silence (confusion by construction)
  mixed     - kick/snare/bass/hat pattern with known event times (per-class P/R)
  synth     - metrical suite: production vs stage-5 tracker vs timbre-evidence tracker
  --real    - held-out 100-track comparison (needs stage-4 downloads + BMD_TEST_TOOLS)

Run:  python tests/timbre_experiment.py [--real]
Classifier weights were fixed during isolated/mixed prototyping on synthetic events
only; the real set is untouched by tuning.
"""
import argparse
import math
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_core  # noqa: E402
import audit_bpm_key as audit  # noqa: E402
import beat_tracker  # noqa: E402
import timbre  # noqa: E402

SR = audio_core.DECODE_RATE


def isolated(kind):
    rng = random.Random(5)
    x = [0.0] * (SR * 3)
    s0 = SR
    t = [i / SR for i in range(SR * 2)]
    if kind == 'elec_kick':
        phase = 0.0
        for i, tt in enumerate(t):
            phase += (120 * math.exp(-tt * 9) + 45) / SR
            x[s0 + i] += 0.9 * math.sin(2 * math.pi * phase) * math.exp(-tt * 10)
    elif kind == 'acous_kick':
        phase = 0.0
        for i, tt in enumerate(t):
            phase += (95 * math.exp(-tt * 7) + 40) / SR
            x[s0 + i] += 0.85 * math.sin(2 * math.pi * phase) * math.exp(-tt * 8)
        for i in range(800):
            x[s0 + i] += 0.3 * rng.uniform(-1, 1)
    elif kind == 'snare':
        for i, tt in enumerate(t):
            x[s0 + i] += 0.7 * rng.uniform(-1, 1) * math.exp(-tt * 14) \
                + 0.4 * math.sin(2 * math.pi * 185 * tt) * math.exp(-tt * 18)
    elif kind == 'hat':
        prev = 0.0
        for i, tt in enumerate(t[:SR // 8]):
            v = rng.uniform(-1, 1)
            x[s0 + i] += 0.5 * (v - prev) * math.exp(-tt * 60)
            prev = v
    elif kind == 'synth_bass':
        for i, tt in enumerate(t):
            x[s0 + i] += 0.5 * sum((1.0 / h) * math.sin(2 * math.pi * 55 * h * tt)
                                    for h in range(1, 7)) * min(1, tt * 30)
    elif kind == 'bass_pluck':
        for i, tt in enumerate(t):
            x[s0 + i] += 0.6 * sum((1.0 / h) * math.sin(2 * math.pi * 55 * h * tt)
                                    for h in range(1, 5)) * math.exp(-tt * 2.2)
    elif kind == 'piano':
        for i, tt in enumerate(t):
            x[s0 + i] += 0.4 * sum(math.sin(2 * math.pi * f * tt)
                                    for f in (220, 277, 330)) * math.exp(-tt * 3)
    return x


def run_isolated():
    print("isolated events (label at the event near t=1.0s):")
    expect = {'elec_kick': 'kick', 'acous_kick': 'kick', 'snare': 'snare', 'hat': 'hat',
              'synth_bass': 'bass', 'bass_pluck': 'bass', 'piano': 'unknown'}
    for kind in ('elec_kick', 'acous_kick', 'snare', 'hat', 'synth_bass', 'bass_pluck', 'piano'):
        events = timbre.classify_events(isolated(kind))
        near = [e for e in events if 0.9 < e['time'] < 1.3]
        label = near[0]['label'] if near else 'missed'
        mark = 'OK' if label == expect[kind] or (expect[kind] == 'unknown' and label != 'kick') else 'MISS'
        print(f"  {kind:12s} -> {label:8s} (expect ~{expect[kind]}) {mark}")


def mixed_pattern():
    rng = random.Random(11)
    buf = [0.0] * (SR * 16)
    gt = {'kick': [], 'snare': [], 'bass': [], 'hat': []}
    t = 0.0
    beat = 0
    while t < 16:
        audit._kick(buf, int(t * SR))
        gt['kick'].append(t)
        if beat % 2 == 1:
            audit._noise_burst(buf, int(t * SR), 0.18, 0.55, rng, 22)
            gt['snare'].append(t)
        for off in (0.0, 0.25):
            s0 = int((t + off) * SR)
            gt['bass'].append(t + off)
            for k in range(min(int(0.22 * SR), len(buf) - s0)):
                t2 = k / SR
                buf[s0 + k] += 0.35 * sum((1.0 / h) * math.sin(2 * math.pi * 55 * h * t2)
                                           for h in range(1, 5)) * math.exp(-t2 * 3)
        audit._noise_burst(buf, int((t + 0.25) * SR), 0.04, 0.15, rng, 100)
        gt['hat'].append(t + 0.25)
        t += 0.5
        beat += 1
    return buf, gt


def run_mixed():
    buf, gt = mixed_pattern()
    events = timbre.classify_events(buf)
    print("\nmixed pattern per-class (event matched within 70 ms):")
    for cls in ('kick', 'snare', 'bass', 'hat'):
        preds = [e['time'] for e in events if e['label'] == cls]
        hits = sum(1 for g in gt[cls] if any(abs(p - g) <= 0.07 for p in preds))
        fp = sum(1 for p in preds if not any(abs(p - g) <= 0.07 for g in gt[cls]))
        print(f"  {cls:6s} GT={len(gt[cls]):2d} pred={len(preds):2d} hits={hits} false_pos={fp}")


def timbre_track(samples):
    per_class, band_envs, fr = timbre.score_envs(samples)
    envs = {'full': band_envs['full'], 'kick': per_class['kick'],
            'snare': per_class['snare'], 'hat': band_envs['hat']}
    return beat_tracker.track_beats(samples, envs=envs, frame_rate=fr)


def run_synth_tracker():
    import beat_experiment
    print("\nmetrical suite: production vs band tracker vs timbre tracker")
    for name, sig, bpm, _gt, _note in beat_experiment.synth_cases():
        prod = audio_core.detect_bpm(sig)
        band = beat_tracker.track_beats(sig)['bpm']
        timb = timbre_track(sig)['bpm']
        print(f"  {name:14s} ref={bpm:3d} prod={prod} band={band} timbre={timb}")


def run_real():
    import json
    import os
    import subprocess
    tools = os.environ.get('BMD_TEST_TOOLS', '/tmp/audit/testtools')
    ff = str(Path(tools) / 'ffmpeg.exe')
    fp = str(Path(tools) / 'ffprobe.exe')
    if not Path(ff).exists():
        print('--real: ffmpeg not found; skipping')
        return

    def jc(_job, args, timeout, binary=False):
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout)
        return r.returncode, (r.stdout if binary else r.stdout.decode('utf-8', 'replace'))

    base = Path(r'C:/Users/Simon/AppData/Local/Temp/audit/real')
    results = json.loads((base / 'results100.json').read_text())
    counts = {'prod': 0, 'band': 0, 'timbre': 0}
    n = 0
    for row in results:
        path = base / row['track']
        if not path.exists():
            continue
        segments = audio_core.decode_segments(jc, 't', str(path), ffmpeg=ff, ffprobe=fp)
        if not segments:
            continue
        band_votes, timb_votes = [], []
        for _off, seg in segments:
            for start in range(0, max(1, len(seg) - SR * 30 + 1), SR * 30) \
                    if len(seg) >= SR * 30 else [0]:
                chunk = seg[start:start + SR * 30]
                b = beat_tracker.track_beats(chunk)['bpm']
                t = timbre_track(chunk)['bpm']
                if b:
                    band_votes.append(b)
                if t:
                    timb_votes.append(t)
        band_bpm = statistics.median(band_votes) if band_votes else None
        timb_bpm = statistics.median(timb_votes) if timb_votes else None
        ref = row['ref']
        n += 1
        for key, value in (('prod', row.get('got')), ('band', band_bpm), ('timbre', timb_bpm)):
            if value is not None and abs(value - ref) <= max(1, 0.01 * ref):
                counts[key] += 1
    print(f"\nreal n={n}: exact prod={counts['prod']} band-tracker={counts['band']} timbre-tracker={counts['timbre']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--real', action='store_true')
    args = parser.parse_args()
    run_isolated()
    run_mixed()
    run_synth_tracker()
    if args.real:
        run_real()
    return 0


if __name__ == '__main__':
    sys.exit(main())
