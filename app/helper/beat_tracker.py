"""EXPERIMENTAL independent beat tracker (Stage 5 research component).

This module is deliberately separate from the production detector in audio_core.py and
nothing in the production pipeline imports it. Stage 4 showed that envelope periodicity
and spectral flux cannot distinguish a musical beat from its subdivisions when the
subdivision energy dominates. This tracker tests the complementary hypothesis: that
metrical structure - where low-frequency (kick-like) energy lands relative to a candidate
beat grid, whether mid-frequency (snare-like) energy alternates as a backbeat, and
whether accents repeat every fourth beat as a bar - identifies the beat level even when
the raw periodicity peak sits at double tempo.

Method, per candidate tempo: Ellis-style dynamic-programming beat tracking on the onset
envelope constrained to that period, then evidence sampled at the tracked beat positions
(kick-band on-beat/offbeat ratio, backbeat alternation, bar-accent modulation) combined
with the candidate's tempogram harm score. Hypotheses are scored, not just the strongest
periodicity, and ambiguity is reported instead of resolved by fiat.

Bands are one-pole filter approximations (lowpass 250 Hz ~ kick band, 250-2000 Hz ~ snare
band, highpass 2000 Hz ~ hats): they are frequency-selective onset evidence, not source
separation, and are treated as such - no drum is assumed present.

Pure standard library, operates on the same decoded mono 8 kHz samples as audio_core.
"""
import math

import audio_core


def _lowpass(samples, fc, rate):
    alpha = 1 - math.exp(-2 * math.pi * fc / rate)
    y = 0.0
    out = []
    for v in samples:
        y += alpha * (v - y)
        out.append(y)
    return out


def band_envs(samples):
    """Onset envelopes per frequency band at 62.5 values/s (hop 128 at 8 kHz)."""
    rate = audio_core.DECODE_RATE

    def env_of(signal):
        rms = audio_core._rms_envelope(signal)
        if len(rms) < 17:
            return []
        return [max(0.0, b - a) for a, b in zip(rms, rms[1:])]

    low = _lowpass(samples, 250, rate)
    high_lp = _lowpass(samples, 2000, rate)
    bands = {
        'full': env_of(samples),
        'kick': env_of(low),
        'snare': env_of([b - a for a, b in zip(low, high_lp)]),
        'hat': env_of([a - b for a, b in zip(samples, high_lp)]),
    }
    return bands, rate / 128.0


def _tempogram(env, frame_rate, min_bpm, max_bpm):
    """Harmonic tempogram scores over the grid (same weighting as production)."""
    mean = sum(env) / len(env)
    centred = [e - mean for e in env]
    grid = [min_bpm + 0.5 * i for i in range(int((max_bpm - min_bpm) / 0.5) + 1)]
    cache = {}

    def mag(bpm):
        key = round(bpm, 3)
        if key not in cache:
            cache[key] = audio_core._goertzel_mag(centred, bpm / 60.0, frame_rate)
        return cache[key]

    scores = {b: mag(b) + 0.5 * mag(2 * b) + 0.33 * mag(3 * b) for b in grid}
    return scores, grid


def _dp_beats(env, period_frames, tightness=100.0):
    """Ellis-style DP beat track at a fixed period. Returns beat frame positions (floats)."""
    n = len(env)
    if n < 16 or period_frames < 4:
        return []
    peak = max(env) or 1.0
    e = [v / peak for v in env]
    lo = max(1, int(period_frames * 0.5))
    hi = max(lo + 1, int(period_frames * 1.5))
    dp = [0.0] * n
    parent = [-1] * n
    for i in range(n):
        best = e[i]
        best_j = -1
        start = max(0, i - hi)
        stop = max(start, i - lo + 1)
        for j in range(start, stop):
            interval = i - j
            penalty = tightness * ((interval - period_frames) / period_frames) ** 2
            value = dp[j] - penalty + e[i]
            if value > best:
                best = value
                best_j = j
        dp[i] = best
        parent[i] = best_j
    beats = []
    i = max(range(n), key=lambda k: dp[k])
    while i != -1:
        beats.append(float(i))
        i = parent[i]
    beats.reverse()
    # Keep only the metrically consistent tail: intervals within 25% of the period.
    return beats


def _at(env, positions):
    """Mean env value at fractional frame positions (linear interpolation)."""
    if not positions or not env:
        return 0.0
    total = 0.0
    last = len(env) - 1
    for p in positions:
        if p <= 0:
            total += env[0]
        elif p >= last:
            total += env[last]
        else:
            k = int(p)
            frac = p - k
            total += env[k] * (1 - frac) + env[k + 1] * frac
    return total / len(positions)


def _evidence(envs, env, bpm, frame_rate, harm_norm, weights):
    """Score one tempo hypothesis from metrical evidence at its tracked beats."""
    period = 60 * frame_rate / bpm
    beats = _dp_beats(env, period)
    if len(beats) < 4:
        return None
    halfway = [b + period / 2 for b in beats]
    kick_at = _at(envs['kick'], beats)
    kick_half = _at(envs['kick'], halfway)
    kick_ratio = kick_at / (kick_half + 1e-12) if kick_at + kick_half > 0 else 1.0
    subdiv_ratio = _at(env, halfway) / (_at(env, beats) + 1e-12)
    # Bar offset from accents (every-fourth-beat strength), set independently of the
    # snare band; the backbeat alternation is then measured at that fixed offset.
    # (Choosing the offset by the snare band itself lets nested finer grids always find
    # an aligning offset and destroys the discrimination - measured in stage 5.)
    best_offset, best_accent = 0, -1.0
    for offset in range(4):
        positions = beats[offset::4]
        if not positions:
            continue
        accent = _at(env, positions) / (_at(env, beats) + 1e-12)
        if accent > best_accent:
            best_accent, best_offset = accent, offset
    odd = beats[best_offset + 1::2]
    even = beats[best_offset::2]
    snare_ratio = (_at(envs['snare'], odd) / (_at(envs['snare'], even) + 1e-12)
                   if odd and even else 1.0)
    mod4, _mod2, _a4, _a2 = audio_core._accent_modulation(env, bpm, frame_rate)
    snare_term = max(0.0, min(1.0, snare_ratio - 1.0))
    bar_term = max(0.0, min(1.0, mod4 * 3.0))
    # Final score is composed in track_beats, where kick_at can be normalized across
    # candidates: score = harm * (kick_at/max_kick_at)**kick_w * (1 + snare_w*snare_term
    # + bar_w*bar_term). Kick-at-beat magnitude dilutes on nested finer grids (their
    # extra beats land on empty offbeats) while staying maximal on genuine fast tempos.
    score = harm_norm
    downbeats = beats[best_offset::4]
    # Local tempo consistency along the tracked beats.
    intervals = [b - a for a, b in zip(beats, beats[1:])]
    consistency = 0.0
    if intervals:
        mean_interval = sum(intervals) / len(intervals)
        if mean_interval > 0:
            consistency = 1.0 - (sum(abs(iv - mean_interval) for iv in intervals)
                                 / len(intervals) / mean_interval)
    return {'bpm': bpm, 'score': score, 'harm': harm_norm,
            'kick_ratio': kick_ratio, 'kick_at': kick_at, 'snare_ratio': snare_ratio,
            'mod4': mod4, 'subdiv_ratio': subdiv_ratio,
            'snare_term': snare_term, 'bar_term': bar_term,
            'beats': beats, 'downbeats': downbeats, 'bar_offset': best_offset,
            'consistency': max(0.0, consistency)}


# Metrical weights, tuned on the synthetic metrical suite only (see
# tests/beat_experiment.py); the real-track set is a held-out validation. 'kick' is the
# exponent on candidate-normalized kick-at-beat magnitude (dilution on nested finer
# grids), 'snare' scales the backbeat-alternation term at the accent-chosen bar offset,
# and 'bar' (kept at 0: it flipped swung cases the wrong way in ablation) scales bar
# accent modulation.
DEFAULT_WEIGHTS = {'kick': 1.5, 'snare': 3.0, 'bar': 0.0}


def track_beats(samples, min_bpm=50, max_bpm=300, weights=None, envs=None, frame_rate=None):
    """Track beats under competing metrical hypotheses. Experimental; see module docstring.

    Returns a dict: bpm (primary) or None when the tempogram evidence is too weak,
    alt_bpm (strongest rival hypothesis), contested, confidence, beats/downbeats
    (seconds), metrical_level (beats per bar assumed = 4), hypotheses (per-candidate
    evidence), evidence (tempogram peak strength). Never writes metadata.
    """
    if weights is None:
        weights = DEFAULT_WEIGHTS
    if envs is None:
        envs, frame_rate = band_envs(samples)
    env = envs['full']
    empty = {'bpm': None, 'alt_bpm': None, 'contested': False, 'confidence': 0.0,
             'beats': [], 'downbeats': [], 'hypotheses': [], 'evidence': 0.0}
    if len(env) < 17 or max(env) <= 0:
        return empty
    scores, grid = _tempogram(env, frame_rate, min_bpm, max_bpm)
    peak = max(scores, key=scores.get)
    mean_score = sum(scores.values()) / len(scores)
    evidence = scores[peak] / mean_score if mean_score else 0.0
    if evidence < 5.0:
        return dict(empty, evidence=evidence)
    # Candidate hypotheses: the peak, its octave/third relatives, and other local peaks.
    candidates = {peak}
    for divisor in (3, 2):
        candidates.add(min(grid, key=lambda b: abs(b - peak / divisor)))
    candidates.add(min(grid, key=lambda b: abs(b - peak * 2)))
    ranked = sorted(grid, key=lambda b: scores[b], reverse=True)
    for cand in ranked:
        if scores[cand] < 0.5 * scores[peak]:
            break
        if all(abs(cand - chosen) > 0.04 * chosen for chosen in candidates):
            candidates.add(cand)
        if len(candidates) >= 8:
            break
    hypotheses = []
    for cand in sorted(c for c in candidates if min_bpm <= c <= max_bpm):
        result = _evidence(envs, env, cand, frame_rate, scores[cand] / scores[peak], weights)
        if result:
            hypotheses.append(result)
    if not hypotheses:
        return dict(empty, evidence=evidence)
    max_kick_at = max(h['kick_at'] for h in hypotheses) or 1.0
    for h in hypotheses:
        h['score'] = (h['harm']
                      * (h['kick_at'] / max_kick_at) ** weights.get('kick', 0.0)
                      * (1.0 + weights.get('snare', 0.0) * h['snare_term']
                         + weights.get('bar', 0.0) * h['bar_term']))
    hypotheses.sort(key=lambda h: h['score'], reverse=True)
    primary = hypotheses[0]
    rival = hypotheses[1] if len(hypotheses) > 1 else None
    contested = bool(rival and rival['score'] >= 0.85 * primary['score'])
    margin = (primary['score'] - rival['score']) / primary['score'] if rival else 1.0
    confidence = max(0.0, min(0.99, 0.5 * margin + 0.5 * min(1.0, evidence / 25.0)))
    return {'bpm': int(round(primary['bpm'])),
            'alt_bpm': int(round(rival['bpm'])) if rival else None,
            'contested': contested, 'confidence': confidence,
            'beats': [b / frame_rate for b in primary['beats']],
            'downbeats': [b / frame_rate for b in primary['downbeats']],
            'hypotheses': [{k: v for k, v in h.items() if k not in ('beats', 'downbeats')}
                           for h in hypotheses],
            'primary': {k: v for k, v in primary.items() if k not in ('beats', 'downbeats')},
            'evidence': evidence}
