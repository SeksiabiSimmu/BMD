"""EXPERIMENTAL key-detection variants (Stage 2 research component).

This module is NOT imported by production code and is excluded from the installer
payload (RESEARCH_ONLY in scripts/build_release.py). It exists to compare, under a
frozen evaluation harness (tests/key_benchmark.py):

  A  baseline      - production audio_core.detect_key_segments, unchanged
  B  profiles      - identical chroma/blocks/gates, alternative key profiles
                     (Temperley, Temperley-2005, edma; values retrieved from the
                     Essentia project's key.cpp profile tables)
  C  segment vote  - per-segment tonic votes + agreement-aware gate on top of the
                     pooled production scoring
  D  tuning-aware  - estimated global tuning offset (cents from A440) applied to
                     the Goertzel probe frequencies, then production scoring
  E  peak HPCP     - spectral-peak harmonic pitch-class profile (Essentia-style,
                     simplified) scored with the same profiles/gates

Feature extraction for B/C/D is deliberately identical to production (same blocks,
same Goertzel chroma) so each experiment isolates one variable. numpy is used only
inside the D/E estimators (lazy import); the module imports cleanly without it and
only those variants become unavailable. Nothing here may be wired into helper.py
without a separate, authorised integration stage.
"""
import math

import audio_core
from audio_core import (_KEY_WINDOW, _MAX_KEY_WINDOWS, _MINOR, _MAJOR, _PITCHES,
                        DECODE_RATE, KEY_MIN_FIT, KEY_MODE_MARGIN, KEY_TONIC_MARGIN)

# Profile vectors retrieved from Essentia (src/algorithms/tonal/key.cpp):
# temperley = SET_PROFILE(2), temperley2005 = SET_PROFILE(5), edma = SET_PROFILE_OTHER(2).
TEMPERLEY_MAJOR = (5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0)
TEMPERLEY_MINOR = (5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0)
TEMPERLEY2005_MAJOR = (0.748, 0.060, 0.488, 0.082, 0.67, 0.46, 0.096, 0.715, 0.104, 0.366, 0.057, 0.4)
TEMPERLEY2005_MINOR = (0.712, 0.084, 0.474, 0.618, 0.049, 0.46, 0.105, 0.747, 0.404, 0.067, 0.133, 0.33)
EDMA_MAJOR = (1.00, 0.29, 0.50, 0.40, 0.60, 0.56, 0.32, 0.80, 0.31, 0.45, 0.42, 0.39)
EDMA_MINOR = (1.00, 0.31, 0.44, 0.58, 0.33, 0.49, 0.29, 0.78, 0.43, 0.29, 0.53, 0.32)

PROFILES = {
    'kk': (_MAJOR, _MINOR),
    'temperley': (TEMPERLEY_MAJOR, TEMPERLEY_MINOR),
    'temperley2005': (TEMPERLEY2005_MAJOR, TEMPERLEY2005_MINOR),
    'edma': (EDMA_MAJOR, EDMA_MINOR),
}


def blocks_from_segments(segments):
    """Production-identical block selection of detect_key_segments (kept in lockstep
    deliberately: experiments must differ only in the variable under test)."""
    size = DECODE_RATE * _KEY_WINDOW
    blocks = []
    for _, samples in segments:
        for start in range(0, len(samples) - size + 1, size):
            block = samples[start:start + size]
            if sum(v * v for v in block) / size >= 1e-7:
                blocks.append(block)
    if len(blocks) > _MAX_KEY_WINDOWS:
        picks = sorted({round(i * (len(blocks) - 1) / (_MAX_KEY_WINDOWS - 1))
                        for i in range(_MAX_KEY_WINDOWS)})
        blocks = [blocks[i] for i in picks]
    return blocks


def _octave_powers_tuned(block, cents):
    """_octave_powers with every probe shifted by `cents` (negative = flatter tuning)."""
    factor = 2 ** (cents / 1200.0)
    offset = sum(block) / len(block)
    data = [(v - offset) * w for v, w in zip(block, audio_core._HANN)]
    powers = []
    for k in range(12):
        row = []
        for octave in (-2, -1, 0, 1):
            frequency = 440.0 * factor * 2 ** ((k - 9) / 12 + octave)
            coefficient = 2 * math.cos(2 * math.pi * frequency / DECODE_RATE)
            s1 = s2 = 0.0
            for v in data:
                s0 = v + coefficient * s1 - s2
                s2 = s1
                s1 = s0
            row.append(max(0.0, s1 * s1 + s2 * s2 - coefficient * s1 * s2))
        powers.append(row)
    return powers


def chromas_for_blocks(blocks, tuning_cents=0.0):
    if tuning_cents:
        return [audio_core._chroma(_octave_powers_tuned(b, tuning_cents)) for b in blocks]
    return [audio_core._chroma(audio_core._octave_powers(b)) for b in blocks]


def score_chromas(chromas, profiles=('kk'), weights=None):
    """Production scoring/gates (audio_core._key_from_blocks) returning full detail.

    `key` is None when any gate refuses; margins/fit always reported for calibration.
    """
    if not chromas:
        return {'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0, 'winner_fit': 0.0}
    major_profile, minor_profile = PROFILES[profiles]
    if weights is None:
        weights = [1.0] * len(chromas)
        if len(chromas) > 2:
            weights[0] = weights[-1] = 1.5
    weight_total = sum(weights)
    scores = {}
    for tonic in range(12):
        for mode, profile in (('', major_profile), ('m', minor_profile)):
            total = 0.0
            for weight, chroma in zip(weights, chromas):
                total += weight * audio_core._correlate(chroma[tonic:] + chroma[:tonic], profile)
            scores[(tonic, mode)] = total / weight_total
    tonic_score = {t: max(scores[(t, '')], scores[(t, 'm')]) for t in range(12)}
    ranked = sorted(tonic_score, key=tonic_score.get, reverse=True)
    tonic, second = ranked[0], ranked[1]
    major_score, minor_score = scores[(tonic, '')], scores[(tonic, 'm')]
    mode = '' if major_score > minor_score else 'm'
    detail = {
        'scores': {_PITCHES[t] + m: round(s, 4) for (t, m), s in scores.items()},
        'tonic_margin': tonic_score[tonic] - tonic_score[second],
        'mode_gap': abs(major_score - minor_score),
        'winner_fit': scores[(tonic, mode)],
        'runner_up': _PITCHES[second],
    }
    if detail['tonic_margin'] < KEY_TONIC_MARGIN or detail['mode_gap'] < KEY_MODE_MARGIN \
            or detail['winner_fit'] < KEY_MIN_FIT:
        detail['key'] = None
    else:
        detail['key'] = _PITCHES[tonic] + mode
    return detail


def classify_pooled(segments, profiles='kk', tuning_cents=0.0):
    """Baseline-equivalent classification with pluggable profiles/tuning."""
    blocks = blocks_from_segments(segments)
    if not blocks:
        return {'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0, 'winner_fit': 0.0}
    return score_chromas(chromas_for_blocks(blocks, tuning_cents), profiles)


def segment_votes(segments, profiles='kk'):
    """Temporal-section classifications: one score_chromas call per decoded stretch.

    Short excerpts decode as a single stretch, so sections fall back to contiguous
    block groups (thirds of the pooled block list): agreement then measures whether
    the track's beginning/middle/end independently support the pooled tonic.
    Returns redrawn votes; each entry is a score_chromas detail dict.
    """
    votes = []
    for offset, samples in segments:
        blocks = blocks_from_segments([(offset, samples)])
        if not blocks:
            continue
        votes.append(score_chromas(chromas_for_blocks(blocks), profiles))
    if len(votes) >= 2:
        return votes
    pooled_blocks = blocks_from_segments(segments)
    if len(pooled_blocks) < 3:
        return votes
    chromas = chromas_for_blocks(pooled_blocks)
    groups = [chromas[i::3] for i in range(3)]
    return [score_chromas(g, profiles) for g in groups if g]


def classify_segment_agreement(segments, profiles='kk', min_segments=2, agree_fraction=0.75):
    """Experiment C: pooled production scoring, rescued by segment agreement.

    The pooled result stands unless it refuses; then, if at least `min_segments`
    segments were scored and at least `agree_fraction` of them independently name
    the pooled winner tonic (with the pooled mode), answer it. Gates other than
    the tonic margin must still pass in the pooled scoring, so this recovers only
    correct-winner refusals, never low-fit guesses. Everything is reported.
    """
    pooled = classify_pooled(segments, profiles)
    votes = segment_votes(segments, profiles)
    pooled['segment_votes'] = len(votes)
    pooled['segment_agreement'] = 0.0
    winners = [v['key'] for v in votes if v['key']]
    if votes and pooled['scores']:
        # Pooled winner (pre-gate) reconstructed from the score table.
        best_name = max(pooled['scores'], key=pooled['scores'].get)
        pooled['segment_agreement'] = (sum(1 for name in winners
                                           if name.rstrip('m') == best_name.rstrip('m')) / len(votes))
        pooled['pooled_winner'] = best_name
    else:
        pooled['pooled_winner'] = None
    rescued = False
    if pooled['key'] is None and len(votes) >= min_segments and pooled['pooled_winner'] \
            and pooled['mode_gap'] >= KEY_MODE_MARGIN and pooled['winner_fit'] >= KEY_MIN_FIT \
            and pooled['segment_agreement'] >= agree_fraction:
        pooled['key'] = pooled['pooled_winner']
        rescued = True
    pooled['rescued_by_agreement'] = rescued
    return pooled


def _numpy():
    try:
        import numpy
        return numpy
    except ImportError as exc:
        raise RuntimeError('numpy is required for the tuning/HPCP experiments '
                           '(offline-only dependency; intentionally not shipped)') from exc


def estimate_tuning_cents(segments):
    """Global tuning offset in cents (deviation from A440), via spectral peaks.

    Median of magnitude-weighted peak deviations from the nearest equal-tempered
    pitch, pooled over the first segment's frames. Positive = sharp.
    """
    np = _numpy()
    samples = next((s for _, s in segments if s), None)
    if not samples:
        return 0.0
    x = np.asarray(samples[:DECODE_RATE * 30], dtype=np.float64)
    frame, hop = 4096, 2048
    window = np.hanning(frame)
    deviations, weights = [], []
    for start in range(0, max(0, len(x) - frame), hop):
        spec = np.abs(np.fft.rfft(x[start:start + frame] * window))
        if len(spec) < 3 or spec.max() <= 0:
            continue
        for i in range(1, len(spec) - 1):
            if spec[i] > spec[i - 1] and spec[i] >= spec[i + 1] and spec[i] > 0.08 * spec.max():
                # Parabolic interpolation of the peak bin (sub-bin frequency refinement).
                a, b, c = spec[i - 1], spec[i], spec[i + 1]
                denom = (a - 2 * b + c)
                shift = 0.5 * (a - c) / denom if denom else 0.0
                freq = (i + shift) * DECODE_RATE / frame
                if not 50.0 <= freq <= 1000.0:
                    continue
                midi = 69 + 12 * math.log2(freq / 440.0)
                cents = (midi - round(midi)) * 100.0
                deviations.append(cents)
                weights.append(float(spec[i]))
    if not deviations:
        return 0.0
    order = np.argsort(deviations)
    devs = np.asarray(deviations, dtype=np.float64)[order]
    wts = np.asarray(weights, dtype=np.float64)[order]
    cumulative = np.cumsum(wts)
    median = float(devs[np.searchsorted(cumulative, 0.5 * cumulative[-1])])
    return max(-50.0, min(50.0, median))


def classify_tuned(segments, profiles='kk'):
    """Experiment D: estimate tuning, then classify pooled at that offset."""
    cents = estimate_tuning_cents(segments)
    # Audio measured +35 cents sharp needs probes shifted up by the same amount.
    result = classify_pooled(segments, profiles, tuning_cents=cents)
    result['tuning_cents'] = round(cents, 1)
    return result


def _hpcp_stretch_chroma(samples, np, tuning_cents=0.0, max_peaks=60, harmonics=4, min_freq=20.0):
    """One stretch's pooled HPCP chroma (12-bin, L1-normalized) or None."""
    if not samples:
        return None
    x = np.asarray(samples[:DECODE_RATE * 60], dtype=np.float64)
    frame, hop = 4096, 2048
    window = np.hanning(frame)
    chroma = np.zeros(12)
    frames = 0
    for start in range(0, max(0, len(x) - frame), hop):
        spec = np.abs(np.fft.rfft(x[start:start + frame] * window))
        if len(spec) < 3 or spec.max() <= 0:
            continue
        peaks = [i for i in range(1, len(spec) - 1)
                 if spec[i] > spec[i - 1] and spec[i] >= spec[i + 1]]
        peaks = [i for i in peaks if min_freq <= i * DECODE_RATE / frame <= 3500.0]
        peaks.sort(key=lambda i: spec[i], reverse=True)
        acc = np.zeros(12)
        for i in peaks[:max_peaks]:
            base_freq = i * DECODE_RATE / frame
            for h in range(1, harmonics + 1):
                freq = base_freq * h
                if freq >= DECODE_RATE / 2:
                    break
                # Subtract the measured deviation: sharp audio measures above its true pitch.
                midi = 69 + 12 * math.log2(freq / 440.0) - tuning_cents / 100.0
                nearest = round(midi)
                frac = abs(midi - nearest)
                weight = float(spec[i]) / h * (1.0 - frac)
                acc[int(nearest) % 12] += weight
                acc[int(nearest - 1) % 12] += weight * frac * 0.5
                acc[int(nearest + 1) % 12] += weight * frac * 0.5
        total = acc.sum()
        if total > 0:
            chroma += acc / total
            frames += 1
    if not frames:
        return None
    chroma /= frames
    total = chroma.sum() or 1.0
    return [float(v / total) for v in chroma]


def hpcp_chroma(segments, tuning_cents=0.0, max_peaks=60, harmonics=4):
    """Experiment E chroma: spectral peaks folded to pitch classes (numpy STFT).

    Simplified Essentia-style HPCP: per frame, the strongest spectral peaks vote
    for their pitch class (fractional split between neighbouring semitones) at
    their first `harmonics` partials with 1/h decay; frames are L1-normalized
    and mean-pooled. `tuning_cents` (estimated separately) recentres the mapping.
    First stretch only (Stage-2 validated configuration).
    """
    np = _numpy()
    samples = next((s for _, s in segments if s), None)
    chroma = _hpcp_stretch_chroma(samples, np, tuning_cents, max_peaks, harmonics)
    return [chroma] if chroma else []


def hpcp_chroma_pooled(segments, aggregate='mean', min_freq=20.0):
    """Stage 5 R2/R5: per-stretch HPCP chromas aggregated across every stretch.

    aggregate: 'mean' (frame-weighted by stretch chroma mean), 'median' (per-bin
    median across stretches — robust to one unrepresentative stretch), or 'first'
    (production-equivalent control). min_freq raises the peak floor (R5 probe:
    excludes sub-bass fundamentals below 60 Hz).
    """
    np = _numpy()
    chromas = []
    for _, samples in segments:
        chroma = _hpcp_stretch_chroma(samples, np, 0.0, 60, 4, min_freq)
        if chroma:
            chromas.append(chroma)
    if not chromas:
        return []
    if aggregate == 'first':
        pooled = chromas[0]
    elif aggregate == 'median':
        pooled = [float(np.median([c[k] for c in chromas])) for k in range(12)]
    elif aggregate == 'mean':
        pooled = [float(np.mean([c[k] for c in chromas])) for k in range(12)]
    else:
        raise ValueError(f'unknown aggregate {aggregate!r}')
    total = sum(pooled) or 1.0
    return [[v / total for v in pooled]]


def classify_hpcp_pooled(segments, profiles='edma', aggregate='mean', min_freq=20.0):
    """Stage 5: pooled-HPCP classification with pooled scorer/gates + entropy."""
    chromas = hpcp_chroma_pooled(segments, aggregate, min_freq)
    result = score_chromas(chromas, profiles) if chromas else {
        'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0, 'winner_fit': 0.0}
    if chromas:
        pooled = chromas[0]
        result['hpcp_entropy'] = round(-sum(p * math.log2(p) for p in pooled if p > 0), 4)
    return result


def classify_hpcp(segments, profiles='kk', use_tuning=True):
    """Experiment E: peak-HPCP chroma scored with the pooled scorer/gates."""
    cents = estimate_tuning_cents(segments) if use_tuning else 0.0
    chromas = hpcp_chroma(segments, tuning_cents=cents)
    result = score_chromas(chromas, profiles) if chromas else {
        'key': None, 'scores': {}, 'tonic_margin': 0.0, 'mode_gap': 0.0, 'winner_fit': 0.0}
    result['tuning_cents'] = round(cents, 1)
    if chromas:
        pooled = chromas[0]
        result['hpcp_entropy'] = round(-sum(p * math.log2(p) for p in pooled if p > 0), 4)
    return result
