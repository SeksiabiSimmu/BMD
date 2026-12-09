"""Reproducible BPM/key audit against synthetic ground truth (stdlib only).

Run:  python tests/audit_bpm_key.py [--json out.json]
Generators are deterministic (seeded); expected values are the generation
parameters, never the detector's own output. Synthetic results are reported
separately from any real-world performance claim.
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
import audio_core  # noqa: E402

SR = audio_core.DECODE_RATE  # 8000
NAMES = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')


def midi_hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


# ---------------------------------------------------------------- BPM synth --
def _kick(buf, at, amp=0.9):
    n = int(0.18 * SR)
    for k in range(min(n, len(buf) - at)):
        t = k / SR
        buf[at + k] += amp * math.exp(-t * 18) * math.sin(2 * math.pi * 100 * t)
        if k < 60:
            buf[at + k] += amp * 0.5 * math.exp(-t * 220)


def _noise_burst(buf, at, dur_s, amp, rng, decay=30.0):
    n = int(dur_s * SR)
    for k in range(min(n, len(buf) - at)):
        buf[at + k] += amp * math.exp(-k / SR * decay) * rng.uniform(-1, 1)


def bpm_signal(bpm, pattern='four_floor', seconds=30, seed=7, swing=0.0):
    rng = random.Random(seed)
    buf = [0.0] * (SR * seconds)
    spb = 60.0 / bpm                       # seconds per beat
    bar = spb * 4
    eighth = spb / 2

    def pos(t):                            # apply swing to offbeat eighths
        return t

    t = 0.0
    while t < seconds:
        beat = int(round(t / spb))
        if pattern == 'four_floor':
            _kick(buf, int(t * SR))
            if beat % 2 == 1:              # clap on 3
                _noise_burst(buf, int(t * SR), 0.12, 0.4, rng, 40)
            t += spb
        elif pattern == 'edm_hats':
            _kick(buf, int(t * SR))
            _noise_burst(buf, int((t + eighth) * SR), 0.05, 0.35, rng, 90)
            if beat % 2 == 1:
                _noise_burst(buf, int(t * SR), 0.15, 0.5, rng, 35)
            t += spb
        elif pattern == 'rock':
            b = beat % 4
            if b in (0, 2):
                _kick(buf, int(t * SR))
            if b == 3:
                _kick(buf, int((t + eighth) * SR), 0.7)
            if b in (1, 3):
                _noise_burst(buf, int(t * SR), 0.18, 0.6, rng, 25)
            _noise_burst(buf, int(t * SR), 0.04, 0.18, rng, 100)
            _noise_burst(buf, int((t + eighth) * SR), 0.04, 0.12, rng, 100)
            t += spb
        elif pattern == 'hiphop':
            b = beat % 4
            if b == 0 or (b == 2 and rng.random() < 0.8):
                _kick(buf, int(t * SR))
            if b == 3:
                _kick(buf, int((t + eighth * (1 + swing)) * SR), 0.8)
            if b in (1, 3):
                _noise_burst(buf, int(t * SR), 0.2, 0.55, rng, 22)
            t += spb
        elif pattern == 'syncopated_eighths':
            # burst every eighth, accents on beat 1 and the 'and' of 3
            acc = 0.9 if beat % 4 == 0 else 0.45
            _kick(buf, int(t * SR), acc)
            t += eighth
        elif pattern == 'swung_eighths':
            # straight kicks, eighth-note hats swung to 62% of the beat (jazz/hip-hop feel)
            _kick(buf, int(t * SR))
            _noise_burst(buf, int((t + 0.62 * spb) * SR), 0.05, 0.30, rng, 80)
            if beat % 2 == 1:
                _noise_burst(buf, int((t + 0.62 * spb) * SR), 0.12, 0.35, rng, 40)
            t += spb
        elif pattern == 'hiphop_hats':
            # hiphop groove plus eighth-note hats (the classic double-time trap).
            b = beat % 4
            if b == 0 or (b == 2 and rng.random() < 0.8):
                _kick(buf, int(t * SR))
            if b == 3:
                _kick(buf, int((t + eighth) * SR), 0.8)
            if b in (1, 3):
                _noise_burst(buf, int(t * SR), 0.2, 0.55, rng, 22)
            _noise_burst(buf, int(t * SR), 0.04, 0.16, rng, 100)
            _noise_burst(buf, int((t + eighth) * SR), 0.04, 0.12, rng, 100)
            t += spb
        elif pattern == 'dnb':
            b = beat % 8
            if b in (0, 3, 6):
                _kick(buf, int(t * SR))
            if b in (2, 6):
                _noise_burst(buf, int(t * SR), 0.2, 0.6, rng, 25)
            _noise_burst(buf, int(t * SR), 0.03, 0.15, rng, 110)
            if t + spb < seconds:
                _noise_burst(buf, int((t + eighth) * SR), 0.03, 0.15, rng, 110)
            t += spb
        elif pattern == 'dnb_hats':
            # DnB as usually produced: syncopated kick, snare on beats 2 and 4, quiet 16th hats.
            b = beat % 4
            if b in (0, 2):
                _kick(buf, int(t * SR), 0.9 if b == 0 else 0.7)
            if b in (1, 3):
                _noise_burst(buf, int(t * SR), 0.2, 0.6, rng, 25)
            for sixteenth in range(4):
                _noise_burst(buf, int((t + sixteenth * spb / 4) * SR), 0.03, 0.16, rng, 110)
            t += spb
        elif pattern == 'sparse_half':
            # half-time feel: kick on 1, snare on 3 only (bar = 2 detected beats?)
            b = beat % 4
            if b == 0:
                _kick(buf, int(t * SR))
            if b == 2:
                _noise_burst(buf, int(t * SR), 0.2, 0.6, rng, 25)
            t += spb
        elif pattern == 'pad_only':
            for midi in (60, 64, 67):
                f = midi_hz(midi)
                for i in range(int(t * SR), min(int((t + spb) * SR), len(buf))):
                    tt = (i - t * SR) / SR
                    env = min(1.0, tt * 4) * (0.7 + 0.3 * math.sin(2 * math.pi * 0.25 * tt))
                    buf[i] += 0.15 * env * math.sin(2 * math.pi * f * tt)
            t += spb
        else:
            raise ValueError(pattern)
        _ = pos, bar
    # gentle chord pad underneath percussive patterns so it is not clicks in vacuum
    if pattern != 'pad_only':
        for midi in (48, 52, 55):
            f = midi_hz(midi)
            for i, v in enumerate(buf):
                buf[i] = max(-1.0, min(1.0, v + 0.05 * math.sin(2 * math.pi * f * i / SR)))
    return buf


def run_bpm():
    rows = []
    tempos = [40, 50, 60, 70, 80, 90, 100, 110, 120, 128, 130, 140, 144, 150, 160, 170, 174, 180,
              190, 200, 205, 214, 220, 240, 260, 280, 300]
    for bpm in tempos:
        sig = bpm_signal(bpm, 'four_floor')
        t0 = time.time()
        got = audio_core.detect_bpm(sig)
        rows.append(dict(case='four_floor', expected=bpm, got=got, secs=round(time.time() - t0, 2)))
    for pattern, bpm in [('edm_hats', 128), ('edm_hats', 85), ('edm_hats', 170), ('rock', 120),
                         ('rock', 95), ('hiphop', 90), ('hiphop', 72), ('hiphop_hats', 90),
                         ('hiphop_hats', 72), ('swung_eighths', 89), ('swung_eighths', 120),
                         ('syncopated_eighths', 120),
                         ('syncopated_eighths', 140), ('dnb', 174), ('dnb_hats', 174),
                         ('sparse_half', 140),
                         ('sparse_half', 85)]:
        sig = bpm_signal(bpm, pattern)
        got = audio_core.detect_bpm(sig)
        row = dict(case=pattern, expected=bpm, got=got)
        if pattern in ('sparse_half', 'hiphop'):
            detail = audio_core.detect_bpm_detailed(sig)
            row.update(alt=detail['alt_bpm'], contested=detail['contested'],
                       confidence=round(detail['confidence'], 2))
        rows.append(row)
    # long drumless intro, then the real track: multi-window aggregation must find 128
    intro = [0.0] * (SR * 35)
    for midi in (57, 60, 64):
        freq = midi_hz(midi)
        for i in range(len(intro)):
            intro[i] += 0.15 * math.sin(2 * math.pi * freq * i / SR)
    rows.append(dict(case='long_intro_then_128', expected=128,
                     got=audio_core.detect_bpm(intro + bpm_signal(128, 'edm_hats', seconds=60))))
    # distributed segments from a 400 s track: silent opening, main section at 180 s and 360 s
    seg_detail = audio_core.bpm_from_segments(
        [(0.0, [0.0] * (SR * 30)), (180.0, bpm_signal(128, 'edm_hats', seconds=30)),
         (360.0, bpm_signal(128, 'edm_hats', seconds=30))])
    rows.append(dict(case='segments_long_track_128', expected=128, got=seg_detail['bpm'],
                     sections=seg_detail['sections'], section_times=seg_detail['section_times']))
    # abrupt tempo change and gradual drift: recorded with section detail, not scored as one truth
    change = bpm_signal(120, 'four_floor', seconds=60) + bpm_signal(140, 'four_floor', seconds=60)
    detail = audio_core.detect_bpm_detailed(change)
    rows.append(dict(case='tempo_change_120_to_140', expected='contested', got=detail['bpm'],
                     alt=detail['alt_bpm'], contested=detail['contested'],
                     sections=detail['sections'], unscored=True))
    drift = [0.0] * (SR * 120)
    t, bpm_now = 0.0, 118.0
    while t < 119:
        _kick(drift, int(t * SR))
        t += 60.0 / bpm_now
        bpm_now = min(122.0, 118.0 + t / 120 * 4)
    detail = audio_core.detect_bpm_detailed(drift)
    rows.append(dict(case='gradual_drift_118_to_122', expected='~120', got=detail['bpm'],
                     sections=detail['sections'], unscored=True))
    # pad-only (no percussion): honest answer is None or the bar pulse; record, don't score harshly
    got = audio_core.detect_bpm(bpm_signal(100, 'pad_only'))
    rows.append(dict(case='pad_only', expected=100, got=got, unscored=True))
    # durations
    for secs in (5, 10, 20):
        got = audio_core.detect_bpm(bpm_signal(128, 'four_floor', seconds=secs))
        rows.append(dict(case=f'duration_{secs}s', expected=128, got=got))
    # section consistency: 60 s at 120, three windows
    sig60 = bpm_signal(120, 'edm_hats', seconds=60)
    for name, seg in [('sec_0_30', sig60[:SR * 30]), ('sec_15_45', sig60[SR * 15:SR * 45]),
                      ('sec_30_60', sig60[SR * 30:])]:
        rows.append(dict(case=name, expected=120, got=audio_core.detect_bpm(seg)))
    # edges
    for name, sig in [('silence', [0.0] * SR * 30), ('dc', [0.5] * SR * 20),
                      ('white_noise', None), ('short_1s', bpm_signal(120, seconds=1)),
                      ('empty', [])]:
        if sig is None:
            rng = random.Random(3)
            sig = [rng.uniform(-1, 1) for _ in range(SR * 30)]
        rows.append(dict(case=name, expected=None, got=audio_core.detect_bpm(sig), edge=True))
    return rows


# ---------------------------------------------------------------- key synth --
def _note(buf, start, dur_s, midi, amp, harmonics=(1.0, 0.5, 0.3, 0.18, 0.1)):
    f = midi_hz(midi)
    s0, n = int(start * SR), int(dur_s * SR)
    for i in range(s0, min(s0 + n, len(buf))):
        t = (i - s0) / SR
        env = min(1.0, t * 20) * min(1.0, max(0.0, (dur_s - t) * 8))
        v = 0.0
        for h, a in enumerate(harmonics, 1):
            v += a * math.sin(2 * math.pi * f * h * t)
        buf[i] += amp * env * v


def _prog(root, mode, bass_amp=0.30, chord_amp=0.20, chord_s=4.0, noise_bpm=None, seed=11):
    """Tonic-anchored loop. Major: I-V-vi-IV-I. Minor: i-VI-III-VII-i."""
    if mode == 'major':
        ivals = [(0, (0, 4, 7)), (7, (0, 4, 7)), (9, (0, 3, 7)), (5, (0, 4, 7)), (0, (0, 4, 7))]
    else:
        ivals = [(0, (0, 3, 7)), (8, (0, 4, 7)), (3, (0, 4, 7)), (10, (0, 4, 7)), (0, (0, 3, 7))]
    buf = [0.0] * (SR * int(chord_s * len(ivals)))
    base = 36 + root  # C2-based bass register
    for ci, (off, tri) in enumerate(ivals):
        st = ci * chord_s
        _note(buf, st, chord_s, base + off, bass_amp, (1.0, 0.4, 0.2))
        for j, iv in enumerate(tri):
            _note(buf, st + j * 0.05, chord_s, base + 12 + off + iv, chord_amp)
    if noise_bpm:
        rng = random.Random(seed)
        spb = 60.0 / noise_bpm
        t = 0.0
        while t < len(buf) / SR:
            _kick(buf, int(t * SR), 0.5)
            _noise_burst(buf, int(t * SR), 0.15, 0.3, rng, 25)
            t += spb
    return buf


def run_key():
    rows = []
    for root in range(12):
        expected = NAMES[root]
        got = audio_core.detect_key(_prog(root, 'major'))
        rows.append(dict(case='major_prog', expected=expected, got=got))
    for root in range(12):
        expected = NAMES[root] + 'm'
        got = audio_core.detect_key(_prog(root, 'minor'))
        rows.append(dict(case='minor_prog', expected=expected, got=got))
    # harmonic minor (raised 7th): i-iv-V-i in A minor / all roots sampled
    def harm_minor(root):
        ivals = [(0, (0, 3, 7)), (5, (0, 3, 7)), (7, (0, 4, 7)), (0, (0, 3, 7))]
        buf = [0.0] * (SR * 16)
        base = 36 + root
        for ci, (off, tri) in enumerate(ivals):
            for j, iv in enumerate(tri):
                _note(buf, ci * 4 + j * 0.05, 4, base + 12 + off + iv, 0.2)
            _note(buf, ci * 4, 4, base + off, 0.3, (1.0, 0.4, 0.2))
        return buf
    for root in (9, 4, 2):
        rows.append(dict(case='harmonic_minor', expected=NAMES[root] + 'm',
                         got=audio_core.detect_key(harm_minor(root))))
    # bass-heavy major/minor
    rows.append(dict(case='bass_heavy_Cmaj', expected='C',
                     got=audio_core.detect_key(_prog(0, 'major', bass_amp=0.55, chord_amp=0.08))))
    rows.append(dict(case='bass_heavy_Am', expected='Am',
                     got=audio_core.detect_key(_prog(9, 'minor', bass_amp=0.55, chord_amp=0.08))))
    # with percussion at 128 BPM
    rows.append(dict(case='percussive_128_Gmaj', expected='G',
                     got=audio_core.detect_key(_prog(7, 'major', noise_bpm=128))))
    rows.append(dict(case='percussive_128_Dm', expected='Dm',
                     got=audio_core.detect_key(_prog(2, 'minor', noise_bpm=128))))
    # scale melody only (no bass, no chords): C major scale up/down x4
    buf = [0.0] * (SR * 16)
    scale = [0, 2, 4, 5, 7, 9, 11, 12, 11, 9, 7, 5, 4, 2, 0]
    for i, iv in enumerate(scale * 2):
        _note(buf, i * 0.5, 0.5, 60 + iv, 0.3)
    rows.append(dict(case='scale_melody_C', expected='C', got=audio_core.detect_key(buf)))
    # single sustained tonic triad
    buf = [0.0] * (SR * 16)
    for iv in (0, 4, 7):
        _note(buf, 0, 16, 48 + iv, 0.25)
    _note(buf, 0, 16, 36, 0.3, (1.0, 0.4, 0.2))
    rows.append(dict(case='single_triad_C', expected='C', got=audio_core.detect_key(buf)))
    # short audio (one 4 s chord only)
    rows.append(dict(case='short_4s_Am_chord', expected='Am',
                     got=audio_core.detect_key(_prog(9, 'minor')[:SR * 4])))
    # 20 s of silence before the progression: spread blocks must skip the silent opening
    rows.append(dict(case='silent_intro_Am', expected='Am',
                     got=audio_core.detect_key([0.0] * (SR * 20) + _prog(9, 'minor'))))
    # distributed segments: silent stretch at 0 s, harmony only in a stretch at 300 s
    rows.append(dict(case='segments_silent_then_Am', expected='Am',
                     got=audio_core.detect_key_segments(
                         [(0.0, [0.0] * (SR * 30)), (300.0, _prog(9, 'minor'))])))
    # edges: expect None
    rng = random.Random(5)
    atonal = [0.0] * (SR * 16)
    for midi in range(48, 60):
        _note(atonal, 0, 16, midi, 0.12)
    for name, sig in [('silence', [0.0] * SR * 16), ('dc', [0.4] * SR * 16),
                      ('white_noise', [rng.uniform(-1, 1) for _ in range(SR * 16)]),
                      ('atonal_cluster', atonal), ('short_2s', _prog(0, 'major')[:SR * 2])]:
        rows.append(dict(case=name, expected=None, got=audio_core.detect_key(sig), edge=True))
    # modulation C -> G halfway: ambiguous by construction, record only
    buf = _prog(0, 'major') + _prog(7, 'major')
    rows.append(dict(case='modulation_C_to_G', expected='C-or-G', got=audio_core.detect_key(buf),
                     unscored=True))
    return rows


def bpm_verdict(row):
    exp, got = row['expected'], row.get('got')
    if row.get('edge'):
        return 'refused' if got is None else 'FALSE_POSITIVE'
    if row.get('unscored'):
        return 'recorded'
    if got is None:
        return 'missed(None)'
    if abs(got - exp) <= max(1.0, 0.02 * exp):
        return 'correct'
    if abs(got - exp / 2) <= max(1.0, 0.02 * exp / 2):
        return 'half-time'
    if abs(got - 2 * exp) <= max(1.0, 0.04 * exp):
        return 'double-time'
    return 'wrong'


def key_verdict(row):
    exp, got = row['expected'], row.get('got')
    if row.get('edge'):
        return 'refused' if got is None else 'FALSE_POSITIVE'
    if row.get('unscored'):
        return 'recorded'
    if got == exp:
        return 'correct'
    if got is None:
        return 'missed(None)'
    # relative major/minor confusion
    root_of = lambda k: NAMES.index(k.rstrip('m')) if k else -1
    if root_of(got) != root_of(exp) and (root_of(got) - root_of(exp)) % 12 in (3, 9) \
            and (got.endswith('m') != exp.endswith('m')):
        return 'relative_confusion'
    if root_of(got) == root_of(exp):
        return 'mode_confusion'
    return 'wrong_root'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json')
    ap.add_argument('--only', choices=('bpm', 'key'))
    args = ap.parse_args()
    out = {}
    if args.only in (None, 'bpm'):
        rows = run_bpm()
        for r in rows:
            r['verdict'] = bpm_verdict(r)
        out['bpm'] = rows
        scored = [r for r in rows if not r.get('edge') and not r.get('unscored')]
        ok = [r for r in scored if r['verdict'] == 'correct']
        errs = [abs(r['got'] - r['expected']) for r in ok]
        print(f"BPM: {len(ok)}/{len(scored)} correct "
              f"({100*len(ok)/max(1,len(scored)):.0f}%), half={sum(r['verdict']=='half-time' for r in scored)}, "
              f"double={sum(r['verdict']=='double-time' for r in scored)}, "
              f"missed={sum(r['verdict']=='missed(None)' for r in scored)}, "
              f"wrong={sum(r['verdict']=='wrong' for r in scored)}, "
              f"mean|err| (correct)={sum(errs)/len(errs) if errs else float('nan'):.2f}")
        for r in rows:
            print(f"  {r['case']:24s} exp={r['expected']} got={r['got']} -> {r['verdict']}")
    if args.only in (None, 'key'):
        rows = run_key()
        for r in rows:
            r['verdict'] = key_verdict(r)
        out['key'] = rows
        scored = [r for r in rows if not r.get('edge') and not r.get('unscored')]
        ok = [r for r in scored if r['verdict'] == 'correct']
        print(f"KEY: {len(ok)}/{len(scored)} correct ({100*len(ok)/max(1,len(scored)):.0f}%)")
        for r in rows:
            print(f"  {r['case']:24s} exp={r['expected']} got={r['got']} -> {r['verdict']}")
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
