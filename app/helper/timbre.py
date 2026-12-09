"""EXPERIMENTAL timbre-aware event classifier (Stage 6 research component).

Stage 5 showed frequency-band energy cannot tell a kick from a bassline. This module
tests whether *event timbre* can: for each detected onset it measures band energy shares
(kick/snare/hat one-pole bands), low-band decay, post-onset pitchiness (autocorrelation),
and low-band pitch trajectory (kicks drop in pitch after the attack; bass notes hold pitch
- measured separation on synthetic events: drop ratio 1.39-1.55 for kicks vs 1.00 for
bass). Scores are transparent products of those bounded features; events below the
confidence floor are reported as 'unknown' rather than forced into a class.

This is a hand-built DSP classifier, not source separation and not a trained model. It is
not imported by production code. Pretrained alternatives (YAMNet via a community ONNX
conversion in a scratch environment) were evaluated in stage 6 and rejected on measured
drum-class recall and unverified weight licensing - see BPM_KEY_AUDIT.md.

Pure standard library, same decoded mono 8 kHz input as audio_core/beat_tracker.
"""
import audio_core
import beat_tracker

UNKNOWN_THRESHOLD = 0.35


def _pitchiness(segment):
    """Normalized autocorrelation peak of a low-band segment at lags 40-200 samples."""
    x = segment[:960]
    energy = sum(v * v for v in x)
    if len(x) < 220 or energy <= 0:
        return 0.0
    best = 0.0
    for lag in range(40, 201):
        total = 0.0
        for i in range(len(x) - lag):
            total += x[i] * x[i + lag]
        if total / energy > best:
            best = total / energy
    return best


def _dominant_freq(segment, rate):
    """Dominant frequency (Hz) of a short segment by autocorrelation peak lag."""
    if len(segment) < 260:
        return 0.0
    x = segment[:1200]
    energy = sum(v * v for v in x)
    if energy <= 0:
        return 0.0
    best_lag, best = 0, -1.0
    for lag in range(30, 241):
        total = 0.0
        for i in range(min(len(x) - lag, 960)):
            total += x[i] * x[i + lag]
        value = total / energy
        if value > best:
            best, best_lag = value, lag
    return rate / best_lag if best_lag else 0.0


def _pitch_drop(low_signal, frame, rate):
    """Early/late dominant-frequency ratio after an onset (frame = env frame index)."""
    start = frame * 128
    early = _dominant_freq(low_signal[start:start + int(0.03 * rate) + 240], rate)
    late_start = start + int(0.08 * rate)
    late = _dominant_freq(low_signal[late_start:late_start + int(0.03 * rate) + 240], rate)
    if early <= 0 or late <= 0:
        return 1.0
    return early / late


def classify_events(samples, frame_rate=62.5):
    """Classify onset events in one decoded stretch.

    Returns a list of dicts sorted by time: {time, label, scores{...}, features{...}}.
    Labels: 'kick', 'bass', 'snare', 'hat', or 'unknown' when no class clears
    UNKNOWN_THRESHOLD. Event detection rides the full-band onset envelope peaks
    (>=35% of the envelope maximum, >=96 ms apart) on the same 62.5/s grid as the
    envelope detector.
    """
    rate = audio_core.DECODE_RATE
    envs, _ = beat_tracker.band_envs(samples)
    full = envs['full']
    if len(full) < 17 or max(full) <= 0:
        return []
    low_signal = beat_tracker._lowpass(samples, 250, rate)
    lp2000 = beat_tracker._lowpass(samples, 2000, rate)
    band_signals = {
        'low': low_signal,
        'mid': [b - a for a, b in zip(low_signal, lp2000)],
        'high': [a - b for a, b in zip(samples, lp2000)],
    }
    band_rms = {name: audio_core._rms_envelope(sig) for name, sig in band_signals.items()}
    threshold = 0.35 * max(full)
    events = []
    frame = 1
    while frame < len(full) - 1:
        if not (full[frame] >= threshold and full[frame] >= full[frame - 1]
                and full[frame] >= full[frame + 1]):
            frame += 1
            continue

        def band_peak(env):
            lo = max(0, frame - 2)
            hi = min(len(env), frame + 5)
            return max(env[lo:hi]) if hi > lo else 0.0

        low_v = band_peak(band_rms['low'])
        mid_v = band_peak(band_rms['mid'])
        high_v = band_peak(band_rms['high'])
        total = low_v + mid_v + high_v or 1e-12
        low_share, mid_share, high_share = low_v / total, mid_v / total, high_v / total
        low_env = band_rms['low']
        low_peak = max(low_env[max(0, frame - 2):frame + 5] or [0.0])
        later = low_env[min(len(low_env) - 1, frame + 12)] if low_env else 0.0
        decay = later / low_peak if low_peak > 0 else 1.0
        pitchiness = _pitchiness(low_signal[frame * 128:frame * 128 + 960])
        drop = _pitch_drop(low_signal, frame, rate)
        drop_term = max(0.0, min(1.0, (drop - 1.15) / 0.3))
        kick_score = low_share * (0.3 + 0.7 * max(1.0 - decay, drop_term)) * (1 - 0.5 * pitchiness)
        bass_score = low_share * (0.3 + 0.7 * decay) * (0.4 + 0.6 * pitchiness) * (1 - drop_term)
        snare_score = mid_share * (1 - 0.5 * decay)
        hat_score = high_share
        scores = {'kick': kick_score, 'bass': bass_score,
                  'snare': snare_score, 'hat': hat_score}
        label = max(scores, key=scores.get)
        if scores[label] < UNKNOWN_THRESHOLD:
            label = 'unknown'
        events.append({
            'time': frame / frame_rate, 'frame': frame, 'label': label, 'scores': scores,
            'features': {'low_share': low_share, 'mid_share': mid_share,
                         'high_share': high_share, 'decay': decay,
                         'pitchiness': pitchiness, 'pitch_drop': drop},
        })
        frame += 6
    return events


def score_envs(samples, frame_rate=62.5):
    """Per-class score envelopes on the env frame grid (for tracker evidence).

    Each classified event deposits its class score at its frame (max-pooled if two events
    share a frame after rounding). Classes with no events produce a zero envelope, which
    downstream evidence treats as 'no such evidence' rather than forcing an interpretation.
    """
    envs, _ = beat_tracker.band_envs(samples)
    n = len(envs['full'])
    per_class = {name: [0.0] * n for name in ('kick', 'bass', 'snare', 'hat')}
    for event in classify_events(samples, frame_rate):
        frame = min(n - 1, int(round(event['frame'])))
        for name, value in event['scores'].items():
            if value > per_class[name][frame]:
                per_class[name][frame] = value
    return per_class, envs, frame_rate
