"""Stage-4 spectral-flux experiment (negative result, kept for reproducibility).

Question: does frequency-domain onset information (full-band spectral flux, low/kick-band
flux, or a product-feasible one-pole filter-bank flux) peak at a different tempo than the
RMS-envelope tempogram on the cases where the envelope detector makes octave errors?

Answer (measured, synth + 9 real tracks, see evaluations/BPM_KEY_AUDIT.md stage-4 addendum): no.
Every flux variant reproduces the envelope detector's raw peak on the failing cases,
including the kick band. Verdict: not integrated into production. This script is the
runnable evidence; it uses only the standard library plus the audit generators.

Run:  python tests/flux_experiment.py
"""
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'app' / 'helper'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_core  # noqa: E402
import audit_bpm_key  # noqa: E402

SR = audio_core.DECODE_RATE


def _lowpass(samples, fc):
    alpha = 1 - math.exp(-2 * math.pi * fc / SR)
    y = 0.0
    out = []
    for v in samples:
        y += alpha * (v - y)
        out.append(y)
    return out


def _band_env(samples, band):
    """Onset envelope of one one-pole filter band (the product-feasible flux form)."""
    if band == 'low':
        signal = _lowpass(samples, 250)
    elif band == 'mid':
        low = _lowpass(samples, 250)
        high = _lowpass(samples, 2000)
        signal = [b - a for a, b in zip(low, high)]
    elif band == 'high':
        high = _lowpass(samples, 2000)
        signal = [a - b for a, b in zip(samples, high)]
    else:
        signal = samples
    rms = audio_core._rms_envelope(signal)
    return [max(0.0, b - a) for a, b in zip(rms, rms[1:])], SR / 128.0


def _raw_peak(env, frame_rate):
    """Harm-grid tempogram argmax without arbitration (the env detector's raw peak)."""
    mean = sum(env) / len(env)
    centred = [e - mean for e in env]
    grid = [50 + 0.5 * i for i in range(int((300 - 50) / 0.5) + 1)]
    cache = {}

    def mag(bpm):
        key = round(bpm, 3)
        if key not in cache:
            cache[key] = audio_core._goertzel_mag(centred, bpm / 60.0, frame_rate)
        return cache[key]

    scores = {b: mag(b) + 0.5 * mag(2 * b) + 0.33 * mag(3 * b) for b in grid}
    peak = max(scores, key=scores.get)
    return peak, scores[peak] / (sum(scores.values()) / len(scores))


def main():
    cases = [('hiphop', 72), ('hiphop', 90), ('rock', 95), ('swung_eighths', 89),
             ('four_floor', 180), ('four_floor', 214), ('dnb_hats', 174),
             ('syncopated_eighths', 120)]
    print(f"{'case':24s} {'ref':>4} {'product':>7} {'envRaw':>7} {'fluxLow':>8} {'fluxMid':>8} {'fluxHigh':>9}")
    for pattern, bpm in cases:
        sig = audit_bpm_key.bpm_signal(bpm, pattern)
        rms_env, fr = _band_env(sig, 'full')
        readings = {'env': _raw_peak(rms_env, fr)}
        for band in ('low', 'mid', 'high'):
            env, fr = _band_env(sig, band)
            readings[band] = _raw_peak(env, fr)
        product = audio_core.detect_bpm(sig)
        print(f"{pattern + str(bpm):24s} {bpm:4d} {str(product):>7} "
              f"{readings['env'][0]:7.0f} {readings['low'][0]:8.0f} "
              f"{readings['mid'][0]:8.0f} {readings['high'][0]:9.0f}")
    sig = audit_bpm_key.bpm_signal(128, 'four_floor')
    t0 = time.time()
    _band_env(sig, 'low')
    print(f"filter-bank low-band env on 30 s: {time.time() - t0:.2f}s (pure Python, for scale)")
    return 0


if __name__ == '__main__':
    sys.exit(main())
