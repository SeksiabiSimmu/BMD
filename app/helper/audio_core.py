"""Metadata and FFmpeg command generation for WAV / FLAC / MP3 outputs.

All three formats carry the tags and the cover art *inside* the file:
  * FLAC stores artwork as a `metadata_block_picture` (FFmpeg handles this when the
    input streams include the picture, or via `-attach`).
  * MP3 stores artwork as an APIC ID3v2 frame (FFmpeg muxes it when `-i cover.jpg`
    is an extra input and `-map` includes the video stream with `-c:v copy` into the
    ID3 muxer).
  * WAV: FFmpeg writes the text tags into the RIFF `LIST/INFO` chunk; we then inject
    an `id3 ` chunk (ID3v2.3) carrying the same text tags, BPM, key and the cover art.

Tempo and key are measured from the audio itself (no external database holds them):
one decode of the first 30 s feeds the BPM autocorrelation and the Goertzel-chroma
key estimate. Both are written into the file as `TBPM` / `TKEY`-style tags.
"""
import math
import os
import struct
from pathlib import Path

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
        "artist": val("artist", "artists", "creator", "uploader", "channel") or "Unknown artist",
        "album": val("album"),
        "track_number": val("track_number"),
        "date": val("release_date", "upload_date"),
        "genre": val("genre"),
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


def _metadata_args(tags, fmt):
    """Textual metadata arguments. The same fields map cleanly to WAV RIFF INFO,
    FLAC VORBIS_COMMENT and MP3 ID3v2 tags."""
    args = []
    for field in ("title", "artist", "album", "date", "genre"):
        if tags.get(field):
            args += ["-metadata", f"{field}={tags[field]}"]
    if tags.get("album_artist"):
        args += ["-metadata", f"album_artist={tags['album_artist']}"]
    track = str(tags.get("track_number") or '')
    if tags.get("total_tracks") and track.isdigit():
        track = f"{track}/{tags['total_tracks']}"
    if track:
        args += ["-metadata", f"track={track}"]
    if tags.get("disc_number"):
        args += ["-metadata", f"disc={tags['disc_number']}"]
    if tags.get("source_url"):
        args += ["-metadata", f"comment=Source: {tags['source_url']}"]
    if tags.get("bpm"):
        # TBPM is the ID3v2 / VORBIS standard key for beats per minute.
        args += ["-metadata", f"TBPM={int(tags['bpm'])}", "-metadata", f"bpm={int(tags['bpm'])}"]
    if tags.get("key"):
        # Musical key: TKEY frame in ID3v2 (MP3), INITIALKEY is the VORBIS convention (FLAC).
        args += ["-metadata", f"{'INITIALKEY' if fmt == 'flac' else 'TKEY'}={tags['key']}",
                 "-metadata", f"key={tags['key']}"]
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
# Both come from one decode of the first seconds: mono 8 kHz float PCM on a pipe. No extra
# tools, no numpy. The tempo is the periodicity of the onset envelope; the key is the
# pitch-class balance (Goertzel probes at the 12 pitch classes over four octaves, the bass
# weighted most) matched against the Krumhansl-Kessler major/minor profiles. MusicBrainz
# holds neither value, so they are measured.
DECODE_RATE = 8000
DECODE_SECONDS = 30


def decode_mono(job_command, job_id, source, ffmpeg='ffmpeg', max_seconds=DECODE_SECONDS):
    """Decode up to `max_seconds` of mono float PCM. Returns a float tuple, or None."""
    args = [ffmpeg, "-hide_banner", "-nostdin", "-i", str(source), "-map", "0:a:0",
            "-vn", "-ac", "1", "-ar", str(DECODE_RATE), "-t", str(max_seconds),
            "-f", "f32le", "pipe:1"]
    rc, output = job_command(job_id, args, 180, binary=True)
    if rc or len(output) < DECODE_RATE * 4:
        return None
    n = len(output) // 4
    return struct.unpack_from(f'<{n}f', output) if n > 0 else None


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


def detect_bpm(samples, min_bpm=60, max_bpm=200):
    """Estimate the tempo from the onset envelope's autocorrelation. Returns an int, or None."""
    rms = _rms_envelope(samples)
    if len(rms) < 17:
        return None
    # The onset envelope is the positive change of the energy: beats show up as peaks. A steady
    # signal has no onsets; float rounding would otherwise look like periodicity.
    env = [max(0.0, b - a) for a, b in zip(rms, rms[1:])]
    if max(env) < 0.05 * (sum(rms) / len(rms) or 1.0):
        return None
    mean = sum(env) / len(env)
    centred = [e - mean for e in env]
    frame_rate = DECODE_RATE / 128.0
    min_lag = max(2, int(60 * frame_rate / max_bpm))
    max_lag = min(len(centred) // 2, int(60 * frame_rate / min_bpm))
    scores = []
    for lag in range(min_lag, max_lag + 1):
        scores.append(sum(a * b for a, b in zip(centred, centred[lag:])))
    if not scores or max(scores) <= 0:
        return None
    peak = scores.index(max(scores))
    # A parabola through the peak's neighbourhood reads the period between two frames.
    shift = 0.0
    if 0 < peak < len(scores) - 1:
        left, mid, right = scores[peak - 1], scores[peak], scores[peak + 1]
        denominator = left - 2 * mid + right
        if denominator < 0:
            shift = max(-1.0, min(1.0, 0.5 * (left - right) / denominator))
    lag = peak + min_lag + shift
    bpm = 60 * frame_rate / lag
    # Fold into the musical 60-200 envelope: half/double-time detection.
    while bpm < min_bpm:
        bpm *= 2
    while bpm > max_bpm:
        bpm /= 2
    return int(round(bpm))


# Krumhansl-Kessler key profiles: how much each of the 12 pitch classes belongs to a major/minor
# scale. Temperley's profiles were also measured here (they expect the raised seventh a
# natural-minor song does not have) and lost more minor keys to their relative major.
_MAJOR = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
_MINOR = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
_PITCHES = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')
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
    """Goertzel power of every pitch class in each of the four octaves C2..B5."""
    data = [v * w for v, w in zip(block, _HANN)]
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
    blocks = [samples[i:i + size] for i in range(0, len(samples) - size + 1, size)][:_MAX_KEY_WINDOWS]
    if not blocks:
        return None
    if sum(v * v for v in samples[:size]) / size < 1e-7:
        return None
    chromas = [_chroma(_octave_powers(block)) for block in blocks]
    scores = {}
    for tonic in range(12):
        for mode, profile in (('', _MAJOR), ('m', _MINOR)):
            total = 0.0
            for chroma in chromas:
                total += _correlate(chroma[tonic:] + chroma[:tonic], profile)
            scores[(tonic, mode)] = total / len(blocks)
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
    _text = lambda fid, val: frames.extend(_text_frame(fid, val))
    _text('TIT2', tags.get('title'))
    _text('TPE1', tags.get('artist'))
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
    if tags.get('disc_number'):
        _text('TPOS', tags['disc_number'])
    if tags.get('bpm') is not None:
        _text('TBPM', int(tags['bpm']))
    key = tags.get('key')
    if key:
        _text('TKEY', key)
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
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    return True
