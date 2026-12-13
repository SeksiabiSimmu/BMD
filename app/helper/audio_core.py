"""Metadata and FFmpeg command generation for WAV / FLAC / MP3 outputs.

All three formats carry the tags and the cover art *inside* the file:
  * FLAC stores artwork as a `metadata_block_picture` (FFmpeg handles this when the
    input streams include the picture, or via `-attach`).
  * MP3 stores artwork as an APIC ID3v2 frame (FFmpeg muxes it when `-i cover.jpg`
    is an extra input and `-map` includes the video stream with `-c:v copy` into the
    ID3 muxer).
  * WAV: FFmpeg writes the text tags into the RIFF `LIST/INFO` chunk; we then inject
    an `id3 ` chunk (ID3v2.3) carrying the same text tags, BPM, key and the cover art.

Tempo and key are measured from the audio itself (no external database holds them).
Key estimation (detect_key_segments) prefers a spectral-peak HPCP chroma scored
against EDMA profiles when NumPy is available, and falls back to the original
bass-weighted Goertzel chroma + Krumhansl-Kessler profiles otherwise — same gates,
same output format. Both paths write `TBPM` / `TKEY`-style tags.
"""
import json
import logging
import math
import os
import struct
from array import array
from pathlib import Path
from typing import Optional, Sequence, TypedDict

import bmdfs

LOG = logging.getLogger('bmd.audio_core')

LOUDEST_TARGET = -16
TRUE_PEAK = -1.5
LRA = 11

# Output formats. WAV stays 24-bit PCM (lossless, the original product behaviour).
# FLAC is lossless compressed from the same 24-bit source. MP3 is a high-quality
# 320 kbps CBR export for compatibility / smaller files.
FORMATS = {
    'wav':  {'ext': 'wav',  'codec': 'pcm_s24le', 'container': 'wav',  'lossless': True,
             'embeds_art': False, 'label': 'WAV · 24-bit PCM (lossless)'},
    'flac': {'ext': 'flac', 'codec': 'flac',     'container': 'flac', 'lossless': True,
             'compression': 5, 'embeds_art': True, 'label': 'FLAC · 24-bit (lossless, ~50% smaller)'},
    'mp3':  {'ext': 'mp3',  'codec': 'libmp3lame', 'container': 'mp3', 'lossless': False,
             'bitrate': '320k', 'embeds_art': True, 'label': 'MP3 · 320 kbps (compatible)'},
}
SUPPORTED_FORMATS = tuple(FORMATS)


def format_spec(fmt):
    spec = FORMATS.get((fmt or 'wav').lower())
    if spec is None:
        raise ValueError(f'Unsupported format: {fmt!r}. Choose one of: {", ".join(FORMATS)}')
    return spec


def metadata_from_info(info, url):
    def val(*keys):
        for key in keys:
            v = info.get(key)
            if isinstance(v, list):
                v = ", ".join(str(item) for item in v if item)
            if isinstance(v, (str, int)) and str(v).strip():
                return str(v).strip()
        return ""

    return {
        "title": val("track", "title") or "Untitled",
        # Empty when the source names no artist: display fallbacks ("Unknown artist") are
        # applied at filename/UI time, never embedded as if they were the real artist.
        "artist": val("artist", "artists", "creator", "uploader", "channel"),
        "album": val("album"),
        "album_artist": val("album_artist"),
        "track_number": val("track_number"),
        "disc_number": val("disc_number"),
        "disc_total": val("disc_total"),
        "date": val("release_date", "release_year", "upload_date"),
        "genre": val("genre"),
        "composer": val("composer"),
        "publisher": val("publisher", "label"),
        "isrc": val("isrc"),
        "source_url": url,
        "video_id": val("id"),
        "source_codec": val("acodec"),
        "normalization": {"enabled": True, "target_lufs": LOUDEST_TARGET, "true_peak_dbtp": TRUE_PEAK},
    }


def make_filter(measurements):
    filter_text = f"loudnorm=I={LOUDEST_TARGET}:TP={TRUE_PEAK}:LRA={LRA}"
    if measurements is not None:
        filter_text += ":" + ":".join(f"{key}={value:.8f}" for key, value in measurements.items())
        filter_text += ":linear=true"
    return filter_text


def audio_filters(normalize, measurements=None, trim_start=False):
    """Build optional filters. The helper trims into a lossless temporary WAV
    before running either loudness pass, avoiding combined-filter FFmpeg bugs.

    Only leading silence is optional: trimming the end risks cutting natural
    fades, reverb tails, or quiet musical passages.
    """
    filters = []
    if trim_start:
        filters.append('silenceremove=start_periods=1:start_duration=0:start_threshold=-55dB:start_silence=0.03')
    if normalize:
        filters.append(make_filter(measurements))
    return ','.join(filters)


def _is_placeholder_artist(value):
    """The extraction fallback for a missing artist. Filenames/UI may need a display
    value, but a placeholder must never be embedded as if it were the real artist."""
    return str(value or '').strip().casefold() == 'unknown artist'


def _metadata_args(tags, fmt):
    """Textual metadata arguments. The same fields map cleanly to WAV RIFF INFO,
    FLAC VORBIS_COMMENT and MP3 ID3v2 tags."""
    args = []
    for field in ("title", "artist", "album", "date", "genre"):
        if field == 'artist' and _is_placeholder_artist(tags.get(field)):
            continue
        if tags.get(field):
            args += ["-metadata", f"{field}={tags[field]}"]
    if tags.get("album_artist") and not _is_placeholder_artist(tags['album_artist']):
        args += ["-metadata", f"album_artist={tags['album_artist']}"]
    track = str(tags.get("track_number") or '')
    if tags.get("total_tracks") and track.isdigit():
        track = f"{track}/{tags['total_tracks']}"
    if track:
        args += ["-metadata", f"track={track}"]
    disc = str(tags.get("disc_number") or '')
    if tags.get("disc_total") and disc.isdigit():
        disc = f"{disc}/{tags['disc_total']}"
    if disc:
        args += ["-metadata", f"disc={disc}"]
    # Composer/publisher/ISRC are rare in video metadata but are passed through whenever the
    # source (or a MusicBrainz match) provides them; absent fields stay absent, never invented.
    if tags.get("composer"):
        args += ["-metadata", f"composer={tags['composer']}"]
    if tags.get("publisher"):
        args += ["-metadata", f"publisher={tags['publisher']}"]
    if tags.get("isrc"):
        args += ["-metadata", f"isrc={tags['isrc']}"]
    if tags.get("source_url"):
        args += ["-metadata", f"comment=Source: {tags['source_url']}"]
    if tags.get("bpm"):
        # TBPM is the ID3v2 / VORBIS standard key for beats per minute.
        args += ["-metadata", f"TBPM={int(tags['bpm'])}", "-metadata", f"bpm={int(tags['bpm'])}"]
    if tags.get("key"):
        # Musical key: TKEY frame in ID3v2 (MP3), INITIALKEY is the VORBIS convention (FLAC).
        args += ["-metadata", f"{'INITIALKEY' if fmt == 'flac' else 'TKEY'}={tags['key']}",
                 "-metadata", f"key={tags['key']}"]
        camelot = camelot_key(tags["key"])
        if camelot:
            args += ["-metadata", f"camelot={camelot}"]
    return args


def encode_command(source, destination, tags, fmt, normalize, rate, measurements=None,
                   trim_start=False, ffmpeg="ffmpeg", cover=None):
    """Construct a fixed-argument FFmpeg command for the requested format.

    `cover` is an optional path to a JPEG; for FLAC and MP3 it is attached as an
    extra input and muxed into the file so the artwork travels with the audio.
    Metadata values never become shell code — they are passed as separate argv items.
    """
    spec = format_spec(fmt)
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(source)]
    if cover and spec['embeds_art']:
        # Second input is the picture; -map 0:a keeps the audio, -map 1:v takes the cover,
        # -c:v copy lets the muxer store the JPEG bytes verbatim (FLAC/MP3 picture frames).
        cmd += ["-i", str(cover)]
    cmd += ["-map", "0:a:0"]
    if cover and spec['embeds_art']:
        # Map the picture stream too; -c:v copy stores the JPEG bytes verbatim into the
        # FLAC/MP3 picture frame. Do NOT add -vn here: it would drop the just-mapped cover.
        cmd += ["-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"]
    else:
        cmd += ["-vn"]                  # audio-only: drop any video from the source (thumbnails)
    cmd += ["-map_metadata", "-1"]
    effects = audio_filters(normalize, measurements, trim_start)
    if effects:
        cmd += ["-af", effects]
    cmd += _metadata_args(tags, spec['container'])
    if spec['container'] == 'wav':
        cmd += ["-ar", str(rate), "-c:a", spec['codec'], "-rf64", "auto", "-f", "wav", str(destination)]
    elif spec['container'] == 'flac':
        cmd += ["-ar", str(rate), "-c:a", spec['codec'],
                "-compression_level", str(spec.get('compression', 5)),
                "-f", "flac", str(destination)]
    elif spec['container'] == 'mp3':
        cmd += ["-ar", str(rate), "-c:a", spec['codec'], "-b:a", spec['bitrate'], "-f", "mp3", str(destination)]
    else:
        raise ValueError(f'No encoder for container {spec["container"]!r}')
    return cmd


# ----------------------------------------------------------------- tempo and key ----
# Both come from one decode of the opening minutes: mono 8 kHz float PCM on a pipe. No extra
# tools, no numpy. The tempo is the onset envelope's Fourier tempogram, aggregated over 30 s
# windows so a drumless intro or a breakdown does not decide the answer; the key is the
# pitch-class balance (Goertzel probes at the 12 pitch classes over four octaves, the bass
# weighted most) matched against the Krumhansl-Kessler major/minor profiles over blocks spread
# through the same audio. MusicBrainz holds neither value, so they are measured.
DECODE_RATE = 8000
DECODE_SECONDS = 120


def decode_mono(job_command, job_id, source, ffmpeg='ffmpeg', max_seconds=DECODE_SECONDS):
    """Decode up to `max_seconds` of mono float PCM. Returns float32 samples
    (array('f'): values identical to the unpacked tuple, ~8x less memory), or None."""
    args = [ffmpeg, "-hide_banner", "-nostdin", "-i", str(source), "-map", "0:a:0",
            "-vn", "-ac", "1", "-ar", str(DECODE_RATE), "-t", str(max_seconds),
            "-f", "f32le", "pipe:1"]
    rc, output = job_command(job_id, args, 180, binary=True)
    if rc or len(output) < DECODE_RATE * 4:
        return None
    n = len(output) // 4
    return array('f', struct.unpack_from(f'<{n}f', output)) if n > 0 else None


# Tracks longer than this are sampled at distributed windows instead of only their opening
# minutes: long electronic intros and delayed drum entrances otherwise decide the answer.
_SEGMENT_THRESHOLD_SECONDS = 150


def probe_duration(job_command, job_id, source, ffprobe='ffprobe'):
    """Track duration in seconds via ffprobe, or None when it cannot be determined."""
    args = [ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", str(source)]
    try:
        rc, output = job_command(job_id, args, 30, binary=True)
        if rc:
            return None
        duration = float(output.decode('utf-8', 'replace').splitlines()[0])
        return duration if duration > 0 else None
    except (ValueError, IndexError, UnicodeDecodeError, OSError):
        # OSError covers a missing ffprobe executable (FileNotFoundError from the runner):
        # duration is best-effort here - callers fall back to the opening stretch.
        return None


def probe_source(job_command, job_id, source, ffprobe='ffprobe'):
    """(duration_seconds, sample_rate), each or None, from ONE ffprobe call.

    Replaces the two per-job probes (duration for segment sampling, sample rate for
    the encoder) with a single spawn. Values are container-derived exactly as the
    separate probes derived them; any failure degrades per-field to None and the
    callers keep their historical fallbacks (opening stretch / 48000 Hz)."""
    args = [ffprobe, "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=sample_rate:format=duration", "-of", "json", str(source)]
    try:
        rc, output = job_command(job_id, args, 30, binary=True)
        if rc:
            return None, None
        data = json.loads(output.decode('utf-8', 'replace'))
        duration = float(data['format']['duration'])
        rate = int(data['streams'][0]['sample_rate'])
        return (duration if duration > 0 else None,
                rate if 8000 <= rate <= 192000 else None)
    except (ValueError, IndexError, KeyError, TypeError, AttributeError, UnicodeDecodeError, OSError):
        return None, None


def decode_window(job_command, job_id, source, start_seconds, seconds=30, ffmpeg='ffmpeg'):
    """Decode one seeked stretch of mono float PCM. Returns float32 samples
    (array('f'), as decode_mono), or None."""
    args = [ffmpeg, "-hide_banner", "-nostdin", "-ss", f"{start_seconds:.3f}", "-i", str(source),
            "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(DECODE_RATE), "-t", str(seconds),
            "-f", "f32le", "pipe:1"]
    try:
        rc, output = job_command(job_id, args, 180, binary=True)
    except OSError:
        return None
    if rc or len(output) < DECODE_RATE * 4:
        return None
    n = len(output) // 4
    return array('f', struct.unpack_from(f'<{n}f', output)) if n > 0 else None


_PROBE_DURATION = object()    # sentinel: no caller-supplied duration, probe inside


def decode_segments(job_command, job_id, source, ffmpeg='ffmpeg', ffprobe='ffprobe',
                    known_duration=_PROBE_DURATION):
    """Decode [(offset_seconds, samples)] representative stretches of the track.

    Short tracks decode as one opening stretch (the historical behaviour). Longer tracks are
    sampled with 30 s windows spread from beginning to end, so the analysis hears the main
    sections rather than only a long intro. `known_duration` (from probe_source) skips the
    internal ffprobe call; the sentinel keeps the historical probe-inside behaviour."""
    duration = probe_duration(job_command, job_id, source, ffprobe=ffprobe) \
        if known_duration is _PROBE_DURATION else known_duration
    if duration is None or duration <= _SEGMENT_THRESHOLD_SECONDS:
        try:
            samples = decode_mono(job_command, job_id, source, ffmpeg=ffmpeg)
        except OSError:
            return []
        return [(0.0, samples)] if samples is not None and len(samples) else []
    window = float(_BPM_WINDOW_SECONDS)
    count = 4 if duration > 240 else 3
    last_start = max(0.0, duration - window)
    starts = [round(last_start * i / (count - 1), 3) for i in range(count)]
    segments = []
    for start in starts:
        samples = decode_window(job_command, job_id, source, start, _BPM_WINDOW_SECONDS,
                                ffmpeg=ffmpeg)
        if samples is not None and len(samples):
            segments.append((start, samples))
    return segments


def _rms_envelope(samples, frame=256, hop=128):
    """RMS energy at ~62.5 values/s (8000 Hz, 128-sample hop), in O(N) via prefix sums."""
    n = len(samples)
    if n < frame * 2:
        return []
    prefix = [0.0] * (n + 1)
    acc = 0.0
    for idx, v in enumerate(samples, 1):
        acc += v * v
        prefix[idx] = acc
    return [math.sqrt(max(0.0, prefix[i + frame] - prefix[i]) / frame)
            for i in range(0, n - frame + 1, hop)]


def _goertzel_mag(data, frequency_hz, rate):
    """Magnitude of one DFT bin, by Goertzel recurrence (the envelope is short)."""
    coefficient = 2 * math.cos(2 * math.pi * frequency_hz / rate)
    s1 = s2 = 0.0
    for v in data:
        s0 = v + coefficient * s1 - s2
        s2 = s1
        s1 = s0
    return math.sqrt(max(0.0, s1 * s1 + s2 * s2 - coefficient * s1 * s2))


# A tempo is only reported when some candidate stands this far above the average candidate:
# white noise reaches ~2.6x, real pulse patterns exceed 10x (measured on synthetic ground truth).
BPM_MIN_STRENGTH = 5.0
# Preferring the slower octave needs the subharmonic to score at least this fraction of the peak.
BPM_SUBHARMONIC_RATIO = 0.8
# Double-time arbitration (see _detect_window): all three cues must agree before the peak is
# halved, because each alone also fires on genuine fast tempos (measured on synthetic ground
# truth: genuine four-floor sits at harm-ratio ~0.29 and offbeat-ratio ~1.0; genuine DnB/rock
# at offbeat-ratio 0.45-0.48; the doubled slow patterns at harm-ratio 0.59-0.71 with
# offbeat-ratio 0.31-0.41. The threshold sits in the measured gap; a 72 BPM hip-hop pattern
# at offbeat-ratio 0.45 is knowingly left doubled rather than endangering genuine 174.)
BPM_OCTAVE_HARM_MIN = 0.55      # half-tempo candidate must reach this fraction of the peak score
BPM_OFFBEAT_RATIO_MAX = 0.42    # mean onset at offbeats must be at most this fraction of on-beat
BPM_ALT_RATIO = 0.55            # an octave rival this strong is reported as the alternative tempo
BPM_CONTESTED_RATIO = 0.70      # ... and at this fraction the result counts as contested
# Swing arbitration (see _swing_deviation): a swung subdivision sits measurably off the straight
# midpoint. Measured: straight patterns fold to deviation 0 bins, a 0.62-swing synth pattern and
# a real swung jazz track to 1-3 bins (of 16 per beat), with the true beat's harm score at
# 0.58-0.98 of the doubled peak. Genuine fast straight tempos score harm-ratio ~0.29, so the
# harm gate - not the phase - is what protects them.
BPM_SWING_HARM_MIN = 0.55       # ... for the half-tempo (double-time) swing reading
BPM_SWING_TRIPLET_HARM_MIN = 0.8  # ... and this much stronger for the third-tempo reading
BPM_SWING_SEC_MIN = 0.15        # subdivision must carry at least this fraction of beat strength
# Soft-music rescue: windows whose peak fails the strength gate still vote, but only when at
# least three of them independently agree (white-noise peaks scatter; a real soft pulse does not).
BPM_RESCUE_MIN_WINDOWS = 3
BPM_RESCUE_MIN_EVIDENCE = 2.5
_BPM_WINDOW_SECONDS = 30
_BPM_LONG_SECONDS = 35          # audio longer than this is analysed window by window
# Supported detection range (40 was measured and rejected: a sparse genuine 85 BPM pattern,
# whose onsets articulate only every second beat, collapses to 42.5 under the subharmonic
# preference - envelope-identical to a genuine 40. The 50 floor keeps 85 safe; slower pulses
# fold to double tempo and are documented as out of range). TBPM carries the value as found.
BPM_RANGE = (50, 300)


def _tempo_prior(bpm):
    """Mild musical prior (~110 BPM tapping centre, 0.8-octave spread), used only to arbitrate
    between octave rivals that already agree on the other cues."""
    return math.exp(-0.5 * (math.log2(bpm / 110.0) / 0.8) ** 2)


# Stage-6 E1 rule, integrated Stage 8 after four disjoint store-BPM validations
# (tuning 22 gained / 0 lost; dev 18/0; validation-230 27/0 CI [18,37];
# confirmation-241 24/0 CI [15,33]; see BPM_KEY_AUDIT.md Stage 8 addendum and
# tests/stage8_e1_recompute.py). The 1.4 threshold sits in the derivation gap
# (max primary-correct sibling ratio 1.3094, the 175/88 DnB sentinel, < 1.4).
E1_PRIOR_RATIO_MIN = 1.4


def _apply_e1_swap(detail):
    """E1 aggregate-level half-time rerank on a finished detail dict (in place).

    Swaps bpm/alt_bpm iff ambiguity is 'half-time', both BPMs are present and
    positive, and _tempo_prior(alt) / _tempo_prior(primary) >= E1_PRIOR_RATIO_MIN.
    Everything else (ambiguity, candidates, contested, rescued, confidence) is
    preserved exactly as the frozen experiment (app/helper/bpm_experiment.py,
    retained as the reference implementation) defines it. Idempotent via the
    e1_applied marker. Never raises on a well-formed production detail.
    """
    if not isinstance(detail, dict) or detail.get('e1_applied') is True:
        return detail
    primary, alt = detail.get('bpm'), detail.get('alt_bpm')
    applied = False
    if (detail.get('ambiguity') == 'half-time'
            and isinstance(primary, (int, float)) and not isinstance(primary, bool)
            and isinstance(alt, (int, float)) and not isinstance(alt, bool)
            and primary > 0 and alt > 0):
        try:
            prior_primary, prior_alt = _tempo_prior(primary), _tempo_prior(alt)
        except (ValueError, OverflowError):
            prior_primary = prior_alt = 0.0
        if prior_primary > 0 and prior_alt > 0 \
                and prior_alt / prior_primary >= E1_PRIOR_RATIO_MIN:
            detail['bpm'], detail['alt_bpm'] = alt, primary
            detail['e1_original_bpm'] = primary
            applied = True
    detail['e1_applied'] = applied
    if not applied:
        detail['e1_original_bpm'] = None
    return detail


def _offbeat_ratio(env, slow_bpm, frame_rate):
    """Mean onset strength at the eighth-note offbeats of `slow_bpm`, relative to its beats.

    When a slow pattern was read at double tempo, the offbeat positions of the true beat hold
    only hats or nothing; at a genuine fast tempo every candidate beat carries an onset.
    """
    period = 60 * frame_rate / slow_bpm
    window = max(1, int(0.18 * period))
    n = len(env)
    on_sum = on_count = off_sum = off_count = 0
    k = 0
    while True:
        for centre, is_beat in ((int(round(k * period)), True), (int(round((k + 0.5) * period)), False)):
            for i in range(centre - window, centre + window + 1):
                if 0 <= i < n:
                    if is_beat:
                        on_sum += env[i]
                        on_count += 1
                    else:
                        off_sum += env[i]
                        off_count += 1
        k += 1
        if k * period - window >= n and (k + 0.5) * period - window >= n:
            break
    on_mean = on_sum / on_count if on_count else 0.0
    return (off_sum / off_count / on_mean) if on_mean > 0 and off_count else 1.0


def _swing_deviation(env, bpm, frame_rate):
    """Where the subdivisions of `bpm` actually sit: (deviation in 16ths of a beat, strength).

    The envelope is folded at the candidate beat period (16 phase bins); the strongest bin is
    the beat (tracks need not start on beat 1), and the strongest bin a quarter-to-three-quarter
    beat later is the subdivision. Straight subdivisions sit exactly half a beat after the beat
    (deviation 0); swung ones sit late (deviation 1-3 bins). Returns (bins, sec/beat strength).
    """
    period = 60 * frame_rate / bpm
    bins = [0.0] * 16
    counts = [0] * 16
    for i, value in enumerate(env):
        slot = int(((i / period) % 1.0) * 16)
        bins[slot] += value
        counts[slot] += 1
    profile = [bins[i] / counts[i] if counts[i] else 0.0 for i in range(16)]
    beat = max(range(16), key=lambda i: profile[i])
    if profile[beat] <= 0:
        return 0, 0.0
    offset = max(range(4, 13), key=lambda k: profile[(beat + k) % 16])
    return abs(offset - 8), profile[(beat + offset) % 16] / profile[beat]


def _accent_modulation(env, bpm, frame_rate):
    """Per-cycle onset amplitudes: (period-4 modulation, period-2 modulation,
    every-4th-cycle accent ratio, every-2nd-cycle accent ratio), all normalized.

    A pure eighth-note pulse read at its subdivision rate accents every fourth cycle;
    a genuine fast tempo accents every second cycle at most (clap on 2 and 4). Two views
    of the same accent structure are measured because each alone is generator-sensitive:
    the modulation spectrum (subdivision pulses: period-4 depth 0.11-0.18, ratio to
    period-2 of 2.9-10.7; genuine four-floor 200-300: ratio 0.56-2.03) and the direct
    accent ratio (subdivision pulses 1.3-2.3 with accent4 >= 1.3x accent2; genuine
    patterns keep accent2 dominant or accent4 near 1). Used only as a final guard,
    with the tempo prior's agreement required.
    """
    period = 60 * frame_rate / bpm
    window = max(1, int(0.18 * period))
    amps = []
    k = 0
    n = len(env)
    while int(round(k * period)) + window < n:
        centre = int(round(k * period))
        amps.append(max(env[max(0, centre - window):centre + window + 1]))
        k += 1
    if len(amps) < 16:
        return 0.0, 0.0, 1.0, 1.0
    mean_amp = sum(amps) / len(amps) or 1.0

    def modulation(freq):
        re = sum(a * math.cos(2 * math.pi * freq * i) for i, a in enumerate(amps))
        im = -sum(a * math.sin(2 * math.pi * freq * i) for i, a in enumerate(amps))
        return math.hypot(re, im) / (len(amps) * mean_amp)

    def accent(period_cycles):
        best = 1.0
        for rotation in range(period_cycles):
            chosen = [a for i, a in enumerate(amps) if i % period_cycles == rotation]
            rest = [a for i, a in enumerate(amps) if i % period_cycles != rotation]
            if chosen and rest and sum(rest) > 0:
                best = max(best, (sum(chosen) / len(chosen)) / (sum(rest) / len(rest)))
        return best

    return modulation(0.25), modulation(0.5), accent(4), accent(2)


def _all_finite(samples):
    """True when every sample is finite. Corrupt f32le streams can carry NaN/Inf bit
    patterns; detectors must refuse such audio (a None reading / no key), never guess
    from it — an Inf sample otherwise propagates into envelope weights and crashes
    aggregation with a ZeroDivisionError (Phase 12 probe evidence)."""
    return all(map(math.isfinite, samples))


def _detect_window(samples, min_bpm, max_bpm):
    """One tempogram reading over a single stretch of audio. Returns a dict or None.

    A reading whose peak fails the strength gate is still returned, flagged `gated`: soft
    music has a real peak with weak evidence, and several such windows agreeing is itself
    evidence (see the rescue path in _aggregate_windows). Silence/DC still return None.
    Non-finite samples (corrupt stream) also return None: the window is unreadable,
    other windows in the same track still count.
    """
    if not _all_finite(samples):
        return None
    rms = _rms_envelope(samples)
    if len(rms) < 17:
        return None
    # A steady signal has no onsets; float rounding would otherwise look like periodicity.
    env = [max(0.0, b - a) for a, b in zip(rms, rms[1:])]
    if max(env) < 0.05 * (sum(rms) / len(rms) or 1.0):
        return None
    mean = sum(env) / len(env)
    centred = [e - mean for e in env]
    frame_rate = DECODE_RATE / 128.0
    step = 0.5
    grid = [min_bpm + step * i for i in range(int((max_bpm - min_bpm) / step) + 1)]
    magnitudes = {bpm: _goertzel_mag(centred, bpm / 60.0, frame_rate) for bpm in grid}

    def score(bpm):
        return (magnitudes[bpm]
                + 0.5 * _goertzel_mag(centred, 2 * bpm / 60.0, frame_rate)
                + 0.33 * _goertzel_mag(centred, 3 * bpm / 60.0, frame_rate))

    scores = {bpm: score(bpm) for bpm in grid}
    raw_peak = max(scores, key=scores.get)
    peak = raw_peak
    mean_mag = sum(magnitudes.values()) / len(magnitudes)
    mean_score = sum(scores.values()) / len(scores)
    gated = magnitudes[peak] < BPM_MIN_STRENGTH * mean_mag \
        and scores[peak] < BPM_MIN_STRENGTH * mean_score
    evidence = scores[raw_peak] / mean_score if mean_score else 0.0
    # Swing arbitration: when subdivisions sit measurably off the straight midpoint of a
    # slower candidate that itself scores strongly, the fast peak is swung subdivision
    # energy, not the beat. A one-bin deviation also needs the tempo prior's support; two
    # or more bins stand on their own (genuine fast straight tempos are kept out by the
    # harm-score gate, which they fail at ~0.29).
    swung = False
    for divisor, harm_min in ((2, BPM_SWING_HARM_MIN), (3, BPM_SWING_TRIPLET_HARM_MIN)):
        candidate = min(grid, key=lambda bpm: abs(bpm - peak / divisor))
        if candidate < min_bpm or candidate == peak or scores[candidate] < harm_min * scores[peak]:
            continue
        deviation, sec_strength = _swing_deviation(env, candidate, frame_rate)
        if deviation == 0 or sec_strength < BPM_SWING_SEC_MIN:
            continue
        if deviation < 2 and _tempo_prior(candidate) <= _tempo_prior(peak):
            continue
        peak = candidate
        swung = True
        break
    # Double-time arbitration: eighth-note activity can make the doubled candidate win the
    # plain score. Halve it only when the slower rival is genuinely strong (harm ratio), the
    # doubled grid's offbeats are musically empty (offbeat ratio), and the tempo prior does
    # not prefer the fast reading (which protects a true 120 from becoming 60).
    if not swung:
        half = min(grid, key=lambda bpm: abs(bpm - peak / 2))
        if half >= min_bpm and scores[half] >= BPM_OCTAVE_HARM_MIN * scores[peak] \
                and _tempo_prior(half) > _tempo_prior(peak) \
                and _offbeat_ratio(env, half, frame_rate) <= BPM_OFFBEAT_RATIO_MAX:
            peak = half
    # Subdivision-pulse guard: a steady eighth-note pulse whose only accents fall every
    # fourth cycle is a slower beat with subdivisions, not a fast tempo (see
    # _accent_modulation for the measured separation from genuine 200-300 BPM patterns).
    half = min(grid, key=lambda bpm: abs(bpm - peak / 2))
    if half >= min_bpm and _tempo_prior(half) > _tempo_prior(peak):
        mod4, mod2, accent4, accent2 = _accent_modulation(env, peak, frame_rate)
        if (mod4 >= 0.10 and mod4 >= 2.5 * mod2) \
                or (accent4 >= 1.6 and accent4 >= 1.3 * accent2):
            peak = half
    # Octave preference: when the slower candidate is nearly as strong, it is the beat -
    # unless the tempo prior strongly prefers the faster reading. The 0.35 prior-ratio guard
    # sits between the measured collapse cases (sparse 85 -> 42.5 at ratio 0.26, now also
    # below the 50 BPM floor) and a genuine 50 BPM pulse read at 100 (ratio 0.43).
    for _ in range(2):
        half = min(grid, key=lambda bpm: abs(bpm - peak / 2))
        if half < min_bpm or scores[half] < BPM_SUBHARMONIC_RATIO * scores[peak] \
                or _tempo_prior(half) < 0.35 * _tempo_prior(peak):
            break
        peak = half
    # A parabola through the peak's neighbourhood reads the tempo between grid points.
    bpm = peak
    index = grid.index(peak)
    if 0 < index < len(grid) - 1:
        left, mid, right = scores[grid[index - 1]], scores[peak], scores[grid[index + 1]]
        denominator = left - 2 * mid + right
        if denominator < 0:
            bpm = peak + step * max(-1.0, min(1.0, 0.5 * (left - right) / denominator))
    bpm = max(min_bpm, min(max_bpm, bpm))
    # The strongest octave rival, for honest reporting: a sparse pattern that articulates
    # only every second beat supports both readings, and pretending otherwise would be a guess.
    alt_bpm, alt_ratio = None, 0.0
    for rival in (min(grid, key=lambda x: abs(x - peak / 2)),
                  min(grid, key=lambda x: abs(x - peak * 2))):
        if rival != peak and scores[peak] > 0:
            ratio = scores[rival] / scores[peak]
            if ratio > alt_ratio:
                alt_bpm, alt_ratio = rival, ratio
    rival_ratio = alt_ratio
    if alt_ratio < BPM_ALT_RATIO:
        alt_bpm, alt_ratio = None, 0.0
    confidence = max(0.0, min(0.99, 1.0 - mean_score / scores[peak])) if scores[peak] > 0 else 0.0
    return {'bpm': bpm, 'confidence': confidence,
            'strength': scores[peak] / mean_score if mean_score else 0.0,
            'evidence': evidence, 'gated': gated, 'swung': swung, 'rival_ratio': rival_ratio,
            'alt_bpm': alt_bpm, 'alt_ratio': alt_ratio,
            'contested': alt_ratio >= BPM_CONTESTED_RATIO}


def _empty_detail():
    return {'bpm': None, 'confidence': 0.0, 'alt_bpm': None, 'contested': False,
            'rescued': False, 'sections': [], 'section_times': [],
            'candidates': [], 'ambiguity': 'insufficient-evidence',
            'confidence_detail': {'signal_quality': 0.0, 'evidence_strength': 0.0,
                                  'candidate_separation': 0.0, 'section_agreement': 0.0},
            'confidence_label': 'insufficient', 'coverage': 0.0}


def _relationship(primary, alt):
    """How `alt` relates to `primary`: double/half-time, triplet-related, or subdivision.

    A label is assigned only when the rival is within 2% of the exact ratio; a merely
    mathematically related candidate with no detector evidence behind it is never
    promoted into `candidates` by the aggregator in the first place.
    """
    if primary is None or alt is None or primary <= 0:
        return None
    ratio = alt / primary
    for target, label in ((2.0, 'double-time'), (0.5, 'half-time'),
                          (1.5, 'triplet-related'), (2.0 / 3.0, 'triplet-related')):
        if abs(ratio - target) <= 0.02 * target:
            return label
    return 'subdivision'


def _confidence_label(confidence, bpm, contested=False, alt_score=0.0):
    """Qualitative label for the confidence score (a score, not a calibrated probability).

    A strong periodicity alone does not earn 'high' when a rival interpretation scores
    nearly as well: contested readings are capped at 'moderate', and at 'low' when the
    rival reaches 85% of the primary's score.
    """
    if bpm is None:
        return 'insufficient'
    if confidence >= 0.8:
        label = 'high'
    elif confidence >= 0.55:
        label = 'moderate'
    elif confidence >= 0.3:
        label = 'low'
    else:
        return 'insufficient'
    if contested and alt_score >= 0.85 and label in ('high', 'moderate'):
        return 'low'
    if contested and label == 'high':
        return 'moderate'
    return label


def _cluster_windows(windows):
    """Group readings whose tempos agree within 2.5%, heaviest cluster first.

    Weight is the raw peak's evidence, not the arbitrated peak's score: a window whose
    doubled peak was swung down to the true beat must not vote weaker than a window that
    kept the doubled reading (measured on a real swung track: two windows arbitrated to
    the published tempo were outvoted by one that did not).
    """
    clusters = []
    for window in sorted(windows, key=lambda w: w['bpm']):
        weight = min(max(window['strength'], window.get('evidence', 0.0)), 25.0)
        if clusters and window['bpm'] <= (clusters[-1][0] / clusters[-1][1]) * 1.025:
            clusters[-1][0] += weight * window['bpm']
            clusters[-1][1] += weight
            clusters[-1][2].append(window)
        else:
            clusters.append([weight * window['bpm'], weight, [window]])
    clusters.sort(key=lambda cluster: cluster[1], reverse=True)
    return clusters


def _aggregate_windows(readings):
    """Aggregate (start_seconds, window-or-None) readings into the detailed result.

    Valid readings cluster normally. When none pass the strength gate, gated readings from
    soft music can still rescue a result - but only when at least BPM_RESCUE_MIN_WINDOWS of
    them independently agree on the tempo with at least BPM_RESCUE_MIN_EVIDENCE each: noise
    peaks scatter, a real soft pulse does not. Rescued results are flagged and capped at
    low confidence; detect_bpm() declines to return them as plain tempos.
    """
    sections = [int(round(w['bpm'])) if w else None for _, w in readings]
    section_times = [start + _BPM_WINDOW_SECONDS / 2 for start, _ in readings]
    valid = [w for _, w in readings if w and not w['gated']]
    gated_all = [w for _, w in readings if w and w['gated']]
    coverage = ((len(valid) + 0.5 * len(gated_all)) / len(readings)) if readings else 0.0
    if not valid:
        gated = [w for w in gated_all if w['evidence'] >= BPM_RESCUE_MIN_EVIDENCE]
        clusters = _cluster_windows(gated)
        if clusters and len(clusters[0][2]) >= BPM_RESCUE_MIN_WINDOWS:
            members = clusters[0][2]
            weight_total = sum(min(w['strength'], 25.0) for w in members)
            bpm = int(round(sum(w['bpm'] * min(w['strength'], 25.0) for w in members) / weight_total))
            mean_evidence = sum(w['evidence'] for w in members) / len(members)
            rivals = [w for w in members if w['alt_bpm']]
            alt_bpm = None
            if rivals:
                alt_bpm = int(round(sum(w['alt_bpm'] * min(w['strength'], 25.0) for w in rivals)
                                    / sum(min(w['strength'], 25.0) for w in rivals)))
            contested = any(w['contested'] or w['rival_ratio'] >= 0.4 for w in members)
            confidence = max(0.0, min(0.49, mean_evidence / 12.0))
            gated_total_weight = sum(cluster[1] for cluster in clusters)
            candidates = [{'bpm': bpm, 'relationship': 'primary', 'score': 1.0}]
            if alt_bpm is not None:
                candidates.append({'bpm': alt_bpm, 'relationship': _relationship(bpm, alt_bpm),
                                   'score': max(w['rival_ratio'] for w in members)})
            ambiguity = (_relationship(bpm, alt_bpm) if alt_bpm is not None
                         else 'subdivision' if contested else 'none')
            return {'bpm': bpm, 'confidence': confidence,
                    'alt_bpm': alt_bpm, 'contested': contested, 'rescued': True,
                    'sections': sections, 'section_times': section_times,
                    'candidates': candidates, 'ambiguity': ambiguity,
                    'confidence_detail': {
                        'signal_quality': coverage,
                        'evidence_strength': min(1.0, mean_evidence / 20.0),
                        'candidate_separation': max(0.0, 1.0 - max(w['rival_ratio'] for w in members)),
                        'section_agreement': clusters[0][1] / gated_total_weight if gated_total_weight else 0.0},
                    'confidence_label': _confidence_label(confidence, bpm, contested, max(w['rival_ratio'] for w in members)),
                    'coverage': coverage}
        return dict(_empty_detail(), sections=sections, section_times=section_times,
                    coverage=coverage)
    clusters = _cluster_windows(valid)
    dom_bpm = clusters[0][0] / clusters[0][1]
    dom_weight = clusters[0][1]
    total_weight = sum(cluster[1] for cluster in clusters)
    alt_bpm = None
    contested = False
    section_disagreement = False
    alt_score = 0.0
    if len(clusters) > 1 and clusters[1][1] >= 0.4 * dom_weight:
        alt_bpm = int(round(clusters[1][0] / clusters[1][1]))
        contested = True
        section_disagreement = True
        alt_score = clusters[1][1] / dom_weight if dom_weight else 0.0
    else:
        # No rival section: fall back to the dominant windows' own octave rivals, so a track
        # whose every window reads 70 with 140 nearly as strong still reports the ambiguity.
        rivals = [w for w in clusters[0][2] if w['alt_bpm']]
        if rivals:
            alt_bpm = int(round(sum(w['alt_bpm'] * min(w['strength'], 25.0) for w in rivals)
                                / sum(min(w['strength'], 25.0) for w in rivals)))
            contested = any(w['contested'] for w in rivals)
            alt_score = sum(w['alt_ratio'] * min(w['strength'], 25.0) for w in rivals) \
                / sum(min(w['strength'], 25.0) for w in rivals)
    dom_confidence = sum(w['confidence'] * min(w['strength'], 25.0)
                         for w in clusters[0][2]) / dom_weight
    confidence = max(0.0, min(0.99, dom_confidence * dom_weight / total_weight))
    primary_bpm = int(round(dom_bpm))
    members = clusters[0][2]
    mean_evidence = sum(w['evidence'] for w in members) / len(members)
    if section_disagreement:
        ambiguity = 'section-disagreement'
    elif alt_bpm is None:
        ambiguity = 'none'
    else:
        relationship = _relationship(primary_bpm, alt_bpm)
        ambiguity = ('swing-related' if relationship == 'double-time'
                     and any(w.get('swung') for w in members) else relationship)
    candidates = [{'bpm': primary_bpm, 'relationship': 'primary', 'score': 1.0}]
    if alt_bpm is not None:
        candidates.append({'bpm': alt_bpm,
                           'relationship': _relationship(primary_bpm, alt_bpm),
                           'score': round(alt_score, 4)})
    return {'bpm': primary_bpm, 'confidence': confidence,
            'alt_bpm': alt_bpm, 'contested': contested, 'rescued': False,
            'sections': sections, 'section_times': section_times,
            'candidates': candidates, 'ambiguity': ambiguity,
            'confidence_detail': {
                'signal_quality': coverage,
                'evidence_strength': min(1.0, mean_evidence / 20.0),
                'candidate_separation': max(0.0, 1.0 - alt_score),
                'section_agreement': dom_weight / total_weight if total_weight else 0.0},
            'confidence_label': _confidence_label(confidence, primary_bpm, contested, alt_score),
            'coverage': coverage}


def _window_readings(segments, min_bpm, max_bpm):
    """Readings for [(offset_seconds, samples)]: each stretch sliced into 30 s windows."""
    readings = []
    size = _BPM_WINDOW_SECONDS * DECODE_RATE
    for offset, samples in segments:
        if samples is None or len(samples) == 0:
            continue
        if len(samples) <= _BPM_LONG_SECONDS * DECODE_RATE:
            readings.append((offset, _detect_window(samples, min_bpm, max_bpm)))
            continue
        starts = list(range(0, len(samples) - size + 1, size))
        if len(samples) - size - starts[-1] >= 10 * DECODE_RATE:
            starts.append(len(samples) - size)
        for start in starts:
            readings.append((offset + start / DECODE_RATE,
                             _detect_window(samples[start:start + size], min_bpm, max_bpm)))
    return readings


def bpm_from_segments(segments, min_bpm=BPM_RANGE[0], max_bpm=BPM_RANGE[1]):
    """Detailed tempo from distributed [(offset_seconds, samples)] stretches of one track."""
    return _apply_e1_swap(_aggregate_windows(_window_readings(segments, min_bpm, max_bpm)))


def detect_bpm_detailed(samples, min_bpm=BPM_RANGE[0], max_bpm=BPM_RANGE[1]):
    """Estimate the tempo, with confidence and ambiguity made explicit.

    Returns {'bpm', 'confidence', 'alt_bpm', 'contested', 'rescued', 'sections',
    'section_times'}: `bpm` is the dominant tempo (int) or None; `alt_bpm` is the strongest
    rival tempo when one is genuinely supported (a competing octave reading, or another
    tempo in another section); `contested` means the rival is nearly as strong as the
    winner; `rescued` means the reading came only from sub-gate windows agreeing across
    sections (soft music - reported here, withheld from detect_bpm's plain answer);
    `sections`/`section_times` list the per-window readings and their centre times in
    seconds (None for a window with no readable pulse, e.g. a drumless intro). Audio
    longer than _BPM_LONG_SECONDS is read in 30 s windows and aggregated by
    confidence-weighted clusters, so intros, breakdowns and tempo changes surface instead
    of silently deciding the single number. The supported range is BPM_RANGE (50-300);
    values are reported as found - a genuine 214 BPM stays 214.
    """
    if samples is None or len(samples) == 0:
        return _empty_detail()
    return _apply_e1_swap(_aggregate_windows(_window_readings([(0.0, samples)], min_bpm, max_bpm)))


def detect_bpm(samples, min_bpm=BPM_RANGE[0], max_bpm=BPM_RANGE[1]):
    """Estimate the tempo from the onset envelope's Fourier tempogram. Returns an int, or None.

    The onset envelope is the positive change of the energy. Each candidate tempo is scored by
    the DFT magnitudes at its own frequency and the first two harmonics (1, 1/2, 1/3): impulses
    at every beat then score full at the beat rate, while the half-rate bin only sees the
    accents that alternate between beats. (Autocorrelation of the envelope gets this backwards:
    a clap on beats 2 and 4 makes the two-beat lag correlate better than the one-beat lag, so
    160 BPM came back as 80.) Longer audio is aggregated over windows, swung subdivisions and
    doubled candidates are arbitrated, and the supported range is 50-300 BPM. A reading that
    only soft, sub-gate windows support is reported by detect_bpm_detailed as `rescued` and
    withheld here, so a plain tempo tag is never a guess.
    """
    detail = detect_bpm_detailed(samples, min_bpm, max_bpm)
    return None if detail['rescued'] else detail['bpm']


# Krumhansl-Kessler key profiles: how much each of the 12 pitch classes belongs to a major/minor
# scale. Temperley's profiles were also measured here (they expect the raised seventh a
# natural-minor song does not have) and lost more minor keys to their relative major.
_MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
# EDMA profiles (Essentia project, key.cpp profileTypesWithOther[2]): derived from
# electronic-dance-music corpora; validated on GiantSteps+ in the Stage 2 experiments
# (43.0% exact / 57.6% precision / 74.7% coverage on the untouched holdout vs the
# KK/Goertzel detector's 21.8% / 48.1% / 45.4%). Used only with the HPCP chroma.
_EDMA_MAJOR = (1.00, 0.29, 0.50, 0.40, 0.60, 0.56, 0.32, 0.80, 0.31, 0.45, 0.42, 0.39)
_EDMA_MINOR = (1.00, 0.31, 0.44, 0.58, 0.33, 0.49, 0.29, 0.78, 0.43, 0.29, 0.53, 0.32)
_PITCHES = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')
# Camelot wheel by pitch class (index into _PITCHES). The wheel is a fixed public
# convention (adjacent codes are harmonically compatible), not a fitted model:
# major codes step up a fifth per position, minor codes sit on the relative major.
_CAMELOT_MAJOR = {0: '8B', 7: '9B', 2: '10B', 9: '11B', 4: '12B', 11: '1B',
                  6: '2B', 1: '3B', 8: '4B', 3: '5B', 10: '6B', 5: '7B'}
_CAMELOT_MINOR = {9: '8A', 4: '9A', 11: '10A', 6: '11A', 1: '12A', 8: '1A',
                  3: '2A', 10: '3A', 5: '4A', 0: '5A', 7: '6A', 2: '7A'}


def camelot_key(key):
    """Camelot wheel code for a detector key string ('Am', 'C#', 'F#m'), or None.

    Additive convenience for DJ tooling: the shipped TKEY/INITIALKEY value keeps
    its existing format; the `camelot` metadata field carries this code alongside.
    Anything that is not exactly a _PITCHES tonic with an optional 'm' suffix —
    the only two shapes the detectors emit — converts to None, never a guess.
    """
    if not key or not isinstance(key, str):
        return None
    text = key.strip()
    minor = text.endswith('m')
    tonic = text[:-1] if minor else text
    if tonic not in _PITCHES:
        return None
    table = _CAMELOT_MINOR if minor else _CAMELOT_MAJOR
    return table[_PITCHES.index(tonic)]
_KEY_WINDOW = 4            # seconds of audio per chroma frame; chord changes inside one frame still fit
_MAX_KEY_WINDOWS = 8
# The bass carries the chord root, so lower octaves weigh most. Without this the root of a
# chord drowns in its overtones and relative keys (C major / A minor) become indistinguishable.
_OCTAVE_WEIGHTS = (3.0, 2.0, 1.4, 1.0)   # C2..B5
KEY_TONIC_MARGIN = 0.05    # the tonic must beat the next-best tonic by this much, mode aside
KEY_MODE_MARGIN = 0.015    # major vs minor of that same tonic must be this far apart
KEY_MIN_FIT = 0.45         # and the winner's mean correlation with its profile must reach this
_HANN = [0.5 - 0.5 * math.cos(2 * math.pi * i / (DECODE_RATE * _KEY_WINDOW - 1))
         for i in range(DECODE_RATE * _KEY_WINDOW)]


def _correlate(a, b):
    """Pearson correlation of two 12-value vectors."""
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    den_a = math.sqrt(sum((x - mean_a) ** 2 for x in a))
    den_b = math.sqrt(sum((y - mean_b) ** 2 for y in b))
    return num / (den_a * den_b) if den_a and den_b else 0.0


def _octave_powers(block):
    """Goertzel power of every pitch class in each of the four octaves C2..B5.

    The block mean is removed first: a DC offset otherwise leaks through the Hann window's
    sidelobes into the lowest probes (C2 upward) and reads as a convincing C-major chroma.
    """
    offset = sum(block) / len(block)
    data = [(v - offset) * w for v, w in zip(block, _HANN)]
    powers = []
    for k in range(12):
        row = []
        for octave in (-2, -1, 0, 1):
            frequency = 440.0 * 2 ** ((k - 9) / 12 + octave)
            coefficient = 2 * math.cos(2 * math.pi * frequency / DECODE_RATE)
            s1 = s2 = 0.0
            for v in data:
                s0 = v + coefficient * s1 - s2
                s2 = s1
                s1 = s0
            row.append(max(0.0, s1 * s1 + s2 * s2 - coefficient * s1 * s2))
        powers.append(row)
    return powers


def _chroma(powers):
    """Relative magnitude of the 12 pitch classes, the bass register weighted most."""
    values = [math.sqrt(sum(p * w for p, w in zip(row, _OCTAVE_WEIGHTS))) for row in powers]
    total = sum(values) or 1.0
    return [v / total for v in values]


def detect_key(samples):
    """Name the musical key, e.g. 'Am' or 'C#', or None when the evidence is not clear.

    Each few seconds of audio are scored against all 24 keys on their own and the scores
    averaged: a song is recognized by its chords, not by their average. Two questions must
    each have a clear answer before a key is written into a file. First the tonic: it must
    beat every other tonic, whatever that other tonic's mode is. Then the mode: major and
    minor of the winning tonic must be apart, because a dominant chord (the raised seventh)
    pulls a minor song towards its parallel major. Relative keys share every pitch class,
    so a song that never emphasizes its root - no bass on the tonic, no opening or closing
    tonic chord - is reported as unclear instead of guessed.
    """
    size = DECODE_RATE * _KEY_WINDOW
    starts = list(range(0, len(samples) - size + 1, size))
    if not starts:
        return None
    if len(starts) > _MAX_KEY_WINDOWS:
        # Spread the measured blocks through the decoded audio instead of only hearing the
        # opening: an intro need not state the tonic, and a later section may state it better.
        picks = sorted({round(i * (len(starts) - 1) / (_MAX_KEY_WINDOWS - 1))
                        for i in range(_MAX_KEY_WINDOWS)})
        starts = [starts[i] for i in picks]
    blocks = []
    for start in starts:
        block = samples[start:start + size]
        if sum(v * v for v in block) / size >= 1e-7:   # silent blocks carry no harmony: skip
            blocks.append(block)
    return _key_from_blocks(blocks)


_NUMPY = None            # None=untried, False=unavailable (logged once), module=ready
_NUMPY_FAILURE_LOGGED = False


def _numpy_or_none():
    """Lazy NumPy (only the HPCP path needs it). Import failure is cached so a broken
    dependency degrades to the Goertzel/KK detector once, not on every track."""
    global _NUMPY, _NUMPY_FAILURE_LOGGED
    if _NUMPY is None:
        try:
            import numpy
            _NUMPY = numpy
        except Exception as exc:
            _NUMPY = False
            if not _NUMPY_FAILURE_LOGGED:
                _NUMPY_FAILURE_LOGGED = True
                LOG.warning('NumPy unavailable (%s); key detection uses the Goertzel/KK fallback', exc)
    return _NUMPY or None


def _hpcp_chroma(segments, np):
    """Peak-based HPCP chroma (one pooled 12-bin vector) from the first decoded stretch.

    Simplified Essentia-style HPCP: per STFT frame the strongest spectral peaks vote
    for their pitch class (fractional split, harmonics 2-4 at 1/h decay), frames are
    L1-normalized and mean-pooled. No tuning correction: the Stage 2 ablation showed
    tuning estimation is neutral on in-tune material and regressed when composed with
    the Goertzel path, so the validated configuration is HPCP + EDMA as measured.
    """
    samples = next((s for _, s in segments if s is not None and len(s)), None)
    if samples is None or len(samples) == 0:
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
        peaks = [i for i in peaks if 20.0 <= i * DECODE_RATE / frame <= 3500.0]
        peaks.sort(key=lambda i: spec[i], reverse=True)
        acc = np.zeros(12)
        for i in peaks[:60]:
            base_freq = i * DECODE_RATE / frame
            for h in range(1, 5):
                freq = base_freq * h
                if freq >= DECODE_RATE / 2:
                    break
                midi = 69 + 12 * math.log2(freq / 440.0)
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


def _score_key(chromas, weights, major_profile, minor_profile):
    """Two-stage tonic→mode scoring with the production gates. None when unclear."""
    weight_total = sum(weights)
    scores = {}
    for tonic in range(12):
        for mode, profile in (('', major_profile), ('m', minor_profile)):
            total = 0.0
            for weight, chroma in zip(weights, chromas):
                total += weight * _correlate(chroma[tonic:] + chroma[:tonic], profile)
            scores[(tonic, mode)] = total / weight_total
    # Stage one: the tonic. Both modes of a tonic compete together, so a song that is clearly
    # in A (but debatably major or minor) is not outvoted by an unrelated C major.
    tonic_score = {tonic: max(scores[(tonic, '')], scores[(tonic, 'm')]) for tonic in range(12)}
    ranked = sorted(tonic_score, key=tonic_score.get, reverse=True)
    tonic, second = ranked[:2]
    if tonic_score[tonic] - tonic_score[second] < KEY_TONIC_MARGIN:
        return None
    # Stage two: the mode of that tonic.
    major_score, minor_score = scores[(tonic, '')], scores[(tonic, 'm')]
    if abs(major_score - minor_score) < KEY_MODE_MARGIN:
        return None
    mode = '' if major_score > minor_score else 'm'
    if scores[(tonic, mode)] < KEY_MIN_FIT:
        return None
    return _PITCHES[tonic] + mode


def detect_key_segments(segments):
    """Name the key from distributed [(offset_seconds, samples)] stretches of one track.

    Primary path (Stage 3): peak-HPCP chroma + EDMA profiles when NumPy is available —
    measured on the GiantSteps+ holdout at 43.0% exact / 57.6% precision / 74.7%
    coverage vs 21.8% / 48.1% / 45.4% for the KK/Goertzel detector below, at about
    half the latency. Any NumPy/extract failure falls back to the original pooled
    Goertzel + Krumhansl-Kessler detector with identical gates and output format;
    a refusal from the HPCP path is a verdict, not a fallback trigger.
    """
    # Corrupt-stream stretches (non-finite samples) are dropped, never scored:
    # a finite stretch elsewhere in the track can still carry the key.
    segments = [(offset, s) for offset, s in segments
                if s is not None and len(s) and _all_finite(s)]
    if not segments:
        return None
    np = _numpy_or_none()
    if np is not None:
        try:
            chroma = _hpcp_chroma(segments, np)
        except Exception as exc:
            global _NUMPY_FAILURE_LOGGED
            if not _NUMPY_FAILURE_LOGGED:
                _NUMPY_FAILURE_LOGGED = True
                LOG.warning('HPCP key detection failed (%s); using Goertzel/KK fallback', exc)
            chroma = None
        if chroma:
            return _score_key([chroma], [1.0], _EDMA_MAJOR, _EDMA_MINOR)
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
    return _key_from_blocks(blocks)


# ------------------------------------------------- shared Audio Core facade ----
# Phase 14 WP2/WP3: the typed contract other runtimes (and helper.py) consume.
# The detectors above stay the implementation; this layer only names the
# contracts so a future JS core can be parity-tested against exactly them.

# One decoded stretch: (offset_seconds, mono float samples). Ownership: the
# CALLER owns the buffer; detectors never mutate or retain it (all reads,
# slices copy). Samples may be list/tuple/array('f')/ndarray of finite floats;
# non-finite stretches are refused per-window (BPM) or dropped (key).
Segment = tuple[float, Sequence[float]]


class TempoDetail(TypedDict, total=False):
    """Structured tempo result (see detect_bpm_detailed for semantics)."""
    bpm: Optional[int]
    confidence: float
    alt_bpm: Optional[int]
    contested: bool
    rescued: bool
    sections: list
    section_times: list
    candidates: list
    ambiguity: str
    confidence_detail: dict
    confidence_label: str
    coverage: float


class AnalysisResult(TypedDict):
    """One track's analysis: tempo detail + key + Camelot code (or None each)."""
    tempo: TempoDetail
    key: Optional[str]
    camelot: Optional[str]


def analyse_segments(segments: Sequence[Segment]) -> AnalysisResult:
    """Run the full production analysis over decoded segments (WP3 pipeline:
    ingestion already happened in decode_*; this is feature extraction +
    BPM + key + confidence, with metadata left to _metadata_args/wav_id3_tag).

    Error contract: detectors refuse unreadable audio by returning None fields,
    never by raising on audio content; caller-side errors (bad types, broken
    job runner) still propagate. Deterministic: same segments, same result.
    """
    detail = bpm_from_segments(segments)
    key = detect_key_segments(segments)
    return {'tempo': detail, 'key': key, 'camelot': camelot_key(key)}


def _key_from_blocks(blocks):
    """Score pre-selected non-silent blocks against all 24 keys. None when unclear."""
    if not blocks:
        return None
    chromas = [_chroma(_octave_powers(block)) for block in blocks]
    # The opening and closing blocks weigh more: songs state their tonic there, and relative
    # keys share every pitch class, so that emphasis is what separates C major from A minor
    # (measured: it lifts a true minor's tonic margin from ~0.04 to ~0.12 without letting a
    # tonic-less loop or a modulation through the 0.05 gate below).
    weights = [1.0] * len(blocks)
    if len(blocks) > 2:
        weights[0] = weights[-1] = 1.5
    return _score_key(chromas, weights, _MAJOR, _MINOR)


# -------------------------------------------------------- WAV ID3 chunk ----
# WAV has no native picture container, but an `id3 ` chunk (a complete ID3v2 tag)
# is widely supported by FFmpeg, tag editors and many players. We inject one after
# encoding so title/artist/album/date/genre/track/BPM and the cover art travel
# inside the file itself, instead of living only in the sidecar files.


def _syncsafe(value):
    value &= 0x0FFFFFFF
    return bytes(((value >> 21) & 0x7F, (value >> 14) & 0x7F, (value >> 7) & 0x7F, value & 0x7F))


def _id3_frame(frame_id, payload):
    if not payload:
        return b''
    return frame_id.encode('ascii') + struct.pack('>I', len(payload)) + b'\x00\x00' + payload


def _text_frame(frame_id, value):
    if not value:
        return b''
    # Encoding 0x01 = UTF-16 with BOM, as required by ID3v2.3.
    return _id3_frame(frame_id, b'\x01' + str(value).encode('utf-16'))


def wav_id3_tag(tags, cover_bytes=None):
    """Build an ID3v2.3 tag (bytes) carrying the textual tags and optional JPEG."""
    tags = tags or {}
    frames = bytearray()
    def _text(fid, val):
        frames.extend(_text_frame(fid, val))
    _text('TIT2', tags.get('title'))
    if not _is_placeholder_artist(tags.get('artist')):
        _text('TPE1', tags.get('artist'))
    if not _is_placeholder_artist(tags.get('album_artist')):
        _text('TPE2', tags.get('album_artist'))
    _text('TALB', tags.get('album'))
    date = tags.get('date')
    if date:
        _text('TYER', str(date)[:4])
    _text('TCON', tags.get('genre'))
    track = str(tags.get('track_number') or '')
    if tags.get('total_tracks') and track.isdigit():
        track = f"{track}/{tags['total_tracks']}"
    if track:
        _text('TRCK', track)
    disc = str(tags.get('disc_number') or '')
    if tags.get('disc_total') and disc.isdigit():
        disc = f"{disc}/{tags['disc_total']}"
    if disc:
        _text('TPOS', disc)
    _text('TCOM', tags.get('composer'))
    _text('TPUB', tags.get('publisher'))
    _text('TSRC', tags.get('isrc'))
    if tags.get('source_url'):
        # COMM (ISO-8859-1, language eng, empty description): the same "Source: <url>" line
        # the encoder writes for MP3/FLAC, so ID3-only readers (and the library scan's
        # anchored video-id recovery) find the provenance in the WAV tag too, not just INFO.
        comm = b'\x00eng\x00' + ('Source: ' + str(tags['source_url'])).encode('ascii', 'ignore')
        frames.extend(_id3_frame('COMM', comm))
    if tags.get('bpm') is not None:
        _text('TBPM', int(tags['bpm']))
    key = tags.get('key')
    if key:
        _text('TKEY', key)
        camelot = camelot_key(key)
        if camelot:
            # TXXX mirror of the ffmpeg `-metadata camelot=` field, same as COMM above.
            frames.extend(_id3_frame('TXXX', b'\x00camelot\x00' + camelot.encode('ascii')))
    if cover_bytes:
        # APIC: encoding 0 (ISO-8859-1), MIME, picture type 3 = front cover.
        apic = b'\x00' + b'image/jpeg\x00' + b'\x03' + b'\x00' + cover_bytes
        frames.extend(_id3_frame('APIC', apic))
    if not frames:
        return b''
    return b'ID3\x03\x00\x00' + _syncsafe(len(frames)) + bytes(frames)


_COPY_BLOCK = 1 << 20


def _copy_bytes(src, dst, count):
    while count > 0:
        block = src.read(min(_COPY_BLOCK, count))
        if not block:
            raise OSError('unexpected end of WAV file')
        dst.write(block)
        count -= len(block)


def _copy_skipping(src, dst, start, end, skip):
    """Copy `src[start:end]` to `dst`, leaving out the sorted (lo, hi) ranges in `skip`."""
    pos = start
    for lo, hi in skip:
        lo, hi = max(lo, start), min(hi, end)
        if lo >= hi or lo < pos:
            continue
        if lo > pos:
            src.seek(pos)
            _copy_bytes(src, dst, lo - pos)
        pos = hi
    if pos < end:
        src.seek(pos)
        _copy_bytes(src, dst, end - pos)


def embed_wav_metadata(path, tags=None, cover_bytes=None):
    """Inject an `id3 ` chunk into an existing WAV file. Returns True on success.

    The file is streamed through a temp file (constant memory: no full copy of a
    large lossless WAV) and replaced atomically. An `id3 ` chunk already present
    is replaced, so calling this twice never duplicates tags. RF64 files and
    anything that is not a RIFF/WAVE container are left untouched.
    """
    tag = wav_id3_tag(tags, cover_bytes)
    if not tag:
        return False
    # RIFF chunks are word-aligned; an even chunk size avoids relying on every
    # parser to skip a trailing pad byte for an unknown chunk.
    if len(tag) % 2:
        tag += b'\x00'
    target = Path(path)
    tmp = target.with_name(target.name + '.id3tmp')
    try:
        file_size = target.stat().st_size
        if file_size < 12:
            return False
        with target.open('rb') as src:
            if src.read(4) != b'RIFF':
                return False
            src.seek(8)
            if src.read(4) != b'WAVE':
                return False
            pos = 12
            data_pos = None
            old_tags = []
            while pos + 8 <= file_size:
                src.seek(pos)
                head = src.read(8)
                if len(head) < 8:
                    return False
                chunk_id = head[:4]
                chunk_size = struct.unpack('<I', head[4:])[0]
                end = pos + 8 + chunk_size + (chunk_size & 1)
                if chunk_id == b'data' and data_pos is None:
                    data_pos = pos
                elif chunk_id == b'id3 ':
                    old_tags.append((pos, min(end, file_size)))
                if end > file_size:
                    # A truncated final chunk, or a streaming `data` size, ends the list.
                    break
                pos = end
            if data_pos is None:
                return False
            added = 8 + len(tag)
            removed = sum(hi - lo for lo, hi in old_tags)
            new_size = file_size + added - removed
            if new_size > 0xFFFFFFFF:
                return False
            # Claim the temp exclusively first (review L4): a pre-planted link at the
            # predictable .id3tmp name must not be followed by the 'wb' open below.
            if tmp.exists() or tmp.is_symlink():
                if bmdfs.is_link(tmp):
                    return False
                bmdfs.safe_unlink(tmp, tmp.parent)
            claim = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(claim)
            with tmp.open('wb') as out:
                _copy_skipping(src, out, 0, data_pos, old_tags)
                out.write(b'id3 ' + struct.pack('<I', len(tag)) + tag)
                _copy_skipping(src, out, data_pos, file_size, old_tags)
                out.seek(4)
                out.write(struct.pack('<I', new_size - 8))
                out.flush()
                os.fsync(out.fileno())
        tmp.replace(target)
    except OSError:
        try:
            bmdfs.safe_unlink(tmp, tmp.parent)
        except (OSError, bmdfs.BoundaryError):
            pass
        return False
    return True
