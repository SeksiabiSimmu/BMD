"""BMD 3.0 Prompt 7 synthetic benchmark for audio intelligence.

Dataset: 100% GENERATED synthetic signals (seeded PRNG, written by this
script, no external audio, no licensing encumbrance — CC0 by construction).
Corpus v1: click/kick patterns at known tempos, harmonic chord progressions
at known keys, plus pure-function checks (clipping, silence parsing, band
energies, fingerprint similarity).

It measures the PRESERVED production detectors (audio_core.analyse_segments)
and the Prompt 7 pure DSP helpers. It never promotes a detector: results are
recorded verbatim, including octave errors and misses, with the environment
(numpy present/absent -> HPCP vs Goertzel/KK key path) stated in the report.

Usage (repo root):  python scripts/benchmark_intelligence.py [--out evaluations/audio-intelligence]
"""
import argparse
import array
import json
import math
import random
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app' / 'helper'))

import audio_core          # noqa: E402
import intelligence        # noqa: E402

SEED = 20261007
RATE = 8000


def _click_track(bpm, seconds=30.0, seed=SEED):
    rng = random.Random(seed + bpm)
    beat = 60.0 / bpm
    samples = array.array('f', [0.0]) * int(seconds * RATE)
    pos = 0.25
    while pos < seconds - 0.1:
        start = int(pos * RATE)
        for i in range(int(0.09 * RATE)):          # kick: decaying 110 Hz sine
            t = i / RATE
            samples[start + i] += 0.85 * math.exp(-t * 28) * math.sin(2 * math.pi * 110 * t)
        hat = start + int(beat / 2 * RATE)         # quieter offbeat hat
        for i in range(int(0.03 * RATE)):
            if hat + i < len(samples):
                samples[hat + i] += 0.18 * rng.uniform(-1, 1) * math.exp(-i / RATE * 90)
        pos += beat
    return samples


def _chord_freqs(root_pc, mode):
    # root_pc: 0=C. Triad pitch classes (semitone offsets from root).
    major = [0, 4, 7]
    minor = [0, 3, 7]
    return major if mode == 'major' else minor


def _freq(pc, octave=4):
    return 440.0 * 2 ** ((pc - 9) / 12 + (octave - 4))


def _chord_track(root_pc, mode, seconds=32.0, seed=SEED):
    # Progression I-vi-IV-V (major) / i-VI-III-VII (minor): standards-based
    # functional harmony, generated sine+harmonic partials, 2 s per chord.
    if mode == 'major':
        roots = [root_pc, (root_pc + 9) % 12, (root_pc + 5) % 12, (root_pc + 7) % 12]
        modes = ['major', 'minor', 'major', 'major']
    else:
        roots = [root_pc, (root_pc + 8) % 12, (root_pc + 3) % 12, (root_pc + 10) % 12]
        modes = ['minor', 'major', 'major', 'major']
    samples = array.array('f', [0.0]) * int(seconds * RATE)
    block = 2 * RATE
    for b in range(len(samples) // block):
        root = roots[b % 4]
        triad = _chord_freqs(root, modes[b % 4])
        bass_pc = (root - 12) % 12
        for i in range(block):
            t = i / RATE
            env = min(1.0, i / (0.05 * RATE)) * min(1.0, (block - i) / (0.08 * RATE))
            value = 0.0
            for pc in triad:
                f = _freq(pc)
                value += 0.30 * math.sin(2 * math.pi * f * t) + 0.12 * math.sin(2 * math.pi * 2 * f * t)
            bass = _freq(bass_pc, octave=2)
            value += 0.35 * math.sin(2 * math.pi * bass * t)
            samples[b * block + i] = value * env * 0.5
    return samples


def _sine(freq, seconds=2.0, rate=22050, amp=0.5):
    return [amp * math.sin(2 * math.pi * freq * i / rate) for i in range(int(seconds * rate))]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', default=str(ROOT / 'evaluations' / 'audio-intelligence'))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    try:
        import numpy
        key_path = f'HPCP+EDMA (numpy {numpy.__version__})'
    except Exception:
        key_path = 'Goertzel/KK fallback (numpy unavailable in this environment)'

    bpm_cases, timings = [], []
    class_counts = {'exact': 0, 'half': 0, 'double': 0, 'other': 0, 'missed': 0}
    for bpm in (60, 85, 90, 120, 128, 174, 200):
        samples = _click_track(bpm)
        start_t = time.monotonic()
        result = audio_core.analyse_segments([(0.0, samples)])
        timings.append(time.monotonic() - start_t)
        detected = result['tempo'].get('bpm')
        if detected is None:
            cls = 'missed'
        elif abs(detected - bpm) <= 1:
            cls = 'exact'
        elif abs(detected * 2 - bpm) <= 2:
            cls = 'half'
        elif abs(detected - bpm * 2) <= 2:
            cls = 'double'
        else:
            cls = 'other'
        class_counts[cls] += 1
        bpm_cases.append({'expected_bpm': bpm, 'detected_bpm': detected,
                          'rescued': bool(result['tempo'].get('rescued')),
                          'confidence': result['tempo'].get('confidence'),
                          'ambiguity': result['tempo'].get('ambiguity'), 'class': cls})

    key_cases = []
    key_exact = 0
    for root_pc, mode, expected in ((0, 'major', 'C'), (7, 'major', 'G'), (5, 'major', 'F'),
                                    (9, 'minor', 'Am'), (2, 'minor', 'Dm'), (4, 'minor', 'Em')):
        samples = _chord_track(root_pc, mode)
        start_t = time.monotonic()
        result = audio_core.analyse_segments([(0.0, samples)])
        timings.append(time.monotonic() - start_t)
        got = result.get('key')
        key_exact += int(got == expected)
        key_cases.append({'expected_key': expected, 'detected_key': got,
                          'camelot': result.get('camelot'), 'exact': got == expected})

    bench_samples = _click_track(128)
    tracemalloc.start()
    _ = audio_core.analyse_segments([(0.0, bench_samples)])
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # Pure-DSP checks (no ffmpeg needed).
    clipped = [32767 if i % 97 < 12 else int(8000 * math.sin(i / 9)) for i in range(80000)]
    clip = intelligence.clip_stats(clipped)
    clean = intelligence.clip_stats([int(12000 * math.sin(i / 7)) for i in range(80000)])
    silence_text = ('silence_start: 0.001\nsilence_end: 1.510 | silence_duration: 1.509\n'
                    'silence_start: 28.0\nsilence_end: 30.0 | silence_duration: 2.0\n')
    silence = intelligence.parse_silence(silence_text, 30.0)
    low = intelligence.spectral_summary(intelligence.band_energies([_sine(440)]))
    high = intelligence.spectral_summary(intelligence.band_energies([_sine(4000)]))
    fp_a = intelligence.fingerprint_from_segments([(0.0, _chord_track(0, 'major'))])
    fp_same = intelligence.fingerprint_from_segments([(0.0, _chord_track(0, 'major'))])
    fp_transposed = intelligence.fingerprint_from_segments([(0.0, _chord_track(2, 'major'))])
    fp_sim_same = intelligence.fingerprint_similarity(fp_a['blocks'], fp_same['blocks'])
    fp_sim_transposed = intelligence.fingerprint_similarity(fp_a['blocks'], fp_transposed['blocks'])

    report = {
        'dataset': {'name': 'bmd-synthetic-v1', 'provenance': 'generated by scripts/benchmark_intelligence.py',
                    'licence': 'CC0 (synthetic, no external audio)', 'seed': SEED,
                    'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())},
        'environment': {'python': sys.version.split()[0], 'key_path': key_path,
                        'bpm_key_algo': intelligence.BPM_KEY_ALGO, 'algo_version': intelligence.ALGO_VERSION},
        'bpm': {'cases': bpm_cases, 'class_counts': class_counts,
                'exact_rate': round(class_counts['exact'] / max(1, len(bpm_cases)), 4)},
        'key': {'cases': key_cases, 'exact_rate': round(key_exact / max(1, len(key_cases)), 4)},
        'pure_dsp': {
            'clipping_present_classified_present': clip['classification'] == 'present',
            'clipping_clean_classified_none': clean['classification'] == 'none',
            'silence_parse': silence,
            'spectral_centroid_low_hz': (low or {}).get('centroid_hz'),
            'spectral_centroid_high_hz': (high or {}).get('centroid_hz'),
            'spectral_ordering_correct': bool(low and high and low['centroid_hz'] < high['centroid_hz']),
            'fingerprint_identical_similarity': fp_sim_same,
            'fingerprint_transposed_similarity': fp_sim_transposed,
        },
        'performance': {'median_case_seconds': round(statistics.median(timings), 4) if timings else None,
                        'max_case_seconds': round(max(timings), 4) if timings else None,
                        'peak_memory_bytes_bpm_case': peak_bytes},
        'promotion_note': 'Production detectors unchanged by this benchmark; no detector is promoted without '
                          'statistically meaningful improvement on human-labelled data (0 labels to date) '
                          'and independent review.',
    }
    (out / 'benchmark-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    lines = [
        '# Audio Intelligence Benchmark — synthetic v1',
        '',
        f"- Generated: {report['dataset']['generated_at']} · dataset `{report['dataset']['name']}` "
        f"(seed {SEED}, CC0 synthetic — see script docstring)",
        f"- Environment: Python {report['environment']['python']} · key path: {report['environment']['key_path']}",
        f"- Algorithms: {report['environment']['bpm_key_algo']} · intelligence {report['environment']['algo_version']}",
        '',
        '| Expected BPM | Detected | Class | Confidence | Ambiguity |',
        '|---|---|---|---|---|',
    ]
    for case in bpm_cases:
        lines.append(f"| {case['expected_bpm']} | {case['detected_bpm']} | {case['class']} | "
                     f"{case['confidence']} | {case['ambiguity']} |")
    lines += ['', '| Expected key | Detected | Camelot | Exact |', '|---|---|---|---|']
    for case in key_cases:
        lines.append(f"| {case['expected_key']} | {case['detected_key']} | {case['camelot']} | {case['exact']} |")
    pd = report['pure_dsp']
    lines += [
        '', f"BPM exact {report['bpm']['exact_rate']:.0%} (classes {report['bpm']['class_counts']}); "
        f"key exact {report['key']['exact_rate']:.0%}.",
        f"Clipping: planted→present={pd['clipping_present_classified_present']}, clean→none={pd['clipping_clean_classified_none']}.",
        f"Spectral centroid ordering correct: {pd['spectral_ordering_correct']} "
        f"({pd['spectral_centroid_low_hz']} Hz vs {pd['spectral_centroid_high_hz']} Hz).",
        f"Fingerprint similarity: identical={pd['fingerprint_identical_similarity']}, "
        f"transposed(+2 semitones)={pd['fingerprint_transposed_similarity']}.",
        f"Median case {report['performance']['median_case_seconds']} s, max {report['performance']['max_case_seconds']} s, "
        f"peak traced memory {report['performance']['peak_memory_bytes_bpm_case']} bytes (one BPM case).",
        '',
        '> Synthetic signals are a regression/characterisation corpus, not a substitute for '
        'human-labelled accuracy validation (0 labels to date — see evaluations/BPM_KEY_AUDIT.md).',
        ('> Key figures above are path-dependent: this run used the Goertzel/KK fallback '
         '(no NumPy). The production HPCP+EDMA path measured 43.0% exact / 57.6% precision on the '
         'GiantSteps holdout (evaluations/BPM_KEY_AUDIT.md) — pure-sine synthetic progressions are a known '
         'weak spot for the fallback and must not be read as production accuracy in either direction.'
         if 'fallback' in report['environment']['key_path'] else
         '> This run used the NumPy HPCP path. Compare with the GiantSteps holdout figures in '
         'evaluations/BPM_KEY_AUDIT.md (43.0% exact / 57.6% precision) — synthetic pure-sine progressions are a '
         'characterisation corpus, not a substitute for human-labelled validation.'),
        '',
    ]
    (out / 'BENCHMARK.md').write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'bpm_classes': class_counts, 'key_exact': f"{key_exact}/{len(key_cases)}",
                      'report': str(out / 'benchmark-report.json')}, indent=2))


if __name__ == '__main__':
    main()
