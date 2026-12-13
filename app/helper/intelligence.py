"""Audio intelligence service (BMD 3.0 Prompt 7).

Deep, versioned, cached analysis of library tracks on top of the preserved
production detectors in audio_core (BPM/key behaviour is unchanged — this
module *records* its labelled version and never alters its algorithms):

- loudness (LUFS) + true peak via the existing BS.1770 ffmpeg measurement;
- clipping + dynamic range from a native-rate streaming decode;
- silence intervals via ffmpeg silencedetect;
- spectral features (band energies, centroid, rolloff, HF ratio) from a
  22.05 kHz Goertzel band analysis — approximations, labelled as such;
- a chroma-sequence fingerprint for acoustic near-duplicate detection
  (identical recordings under different metadata/transcodes), with the
  explicit non-goal of merging remixes/edits/live versions on weak evidence;
- factual quality indicators — objective measurements only, no subjective
  composite score, and no quality verdict from bitrate alone.

Results persist in analysis_reports (algo version + source size/mtime) with
headline fields mirrored onto tracks; an unchanged file is never re-analysed.
Every section degrades independently to a recorded error/None — analysis
failure never touches the audio file.
"""
import array
import json
import logging
import math
import queue
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import audio_core
import bmdfs
import helper as core

LOG = logging.getLogger('bmd.intelligence')

ALGO_VERSION = 'bmd-intelligence-1'
BPM_KEY_ALGO = 'bmd-audio-core-production (E1 tempo prior + HPCP/EDMA key, KK fallback)'
SPECTRAL_RATE = 22050
SPECTRAL_SECONDS = 60
_BANDS = ((63, 125), (125, 250), (250, 500), (500, 1000), (1000, 2000),
          (2000, 4000), (4000, 8000), (8000, 10000), (10000, 11025))
_SILENCE_RE = re.compile(r'silence_(start|end):\s*([0-9.]+)')
FP_BLOCK_SECONDS = 4
FP_MIN_BLOCKS = 4
FP_MATCH_THRESHOLD = 0.95


# ---------------------------------------------------------------- pure DSP --
def clip_stats(samples):
    """Clipping statistics over an int16 sample iterable (pure, testable)."""
    total = clipped = near = run = max_run = peak = 0
    for sample in samples:
        total += 1
        value = abs(int(sample))
        if value > peak:
            peak = value
        if value >= 32760:
            clipped += 1
            run += 1
            max_run = max(max_run, run)
        else:
            run = 0
            if value >= 32113:   # >= -0.18 dBFS approx (0.98 FS)
                near += 1
    frac = clipped / total if total else 0.0
    near_frac = near / total if total else 0.0
    if clipped and (frac >= 0.001 or max_run >= 32):
        classification = 'present'
    elif clipped or near_frac >= 0.005:
        classification = 'suspected'
    else:
        classification = 'none'
    return {'peak_linear': peak / 32768.0, 'clipped_samples': clipped,
            'clipped_fraction': frac, 'near_clip_fraction': near_frac,
            'max_clip_run': max_run, 'classification': classification}


def _percentile(sorted_values, q):
    if not sorted_values:
        return 0.0
    pos = min(len(sorted_values) - 1, int(q * len(sorted_values)))
    return sorted_values[pos]


def dynamic_range_db(rms_windows):
    """Percentile dynamic range (p95/p10 of 1 s RMS windows), capped at 60 dB."""
    values = sorted(v for v in rms_windows if v > 0)
    if len(values) < 3:
        return None
    hi = _percentile(values, 0.95)
    lo = max(_percentile(values, 0.10), 1e-6)
    return round(min(60.0, 20 * math.log10(hi / lo)), 2)


def band_energies(blocks, rate=SPECTRAL_RATE):
    """Mean Goertzel band energies for log-spaced bands (pure given blocks)."""
    totals = [0.0] * len(_BANDS)
    count = 0
    for block in blocks:
        if not block:
            continue
        count += 1
        for i, (lo, hi) in enumerate(_BANDS):
            freq = math.sqrt(lo * hi)
            totals[i] += audio_core._goertzel_mag(block, freq, rate) ** 2
    if not count:
        return None
    return [t / count for t in totals]


def spectral_summary(energies):
    """Centroid / 85% rolloff / HF ratio from band energies (labelled approx)."""
    if not energies or sum(energies) <= 0:
        return None
    total = sum(energies)
    centroid = sum(math.sqrt(lo * hi) * e for (lo, hi), e in zip(_BANDS, energies)) / total
    cumulative, rolloff = 0.0, _BANDS[-1][1]
    for (lo, hi), energy in zip(_BANDS, energies):
        cumulative += energy
        if cumulative >= 0.85 * total:
            rolloff = hi
            break
    hf = sum(energies[i] for i in (7, 8)) / total
    return {'centroid_hz': round(centroid, 1), 'rolloff_hz': float(rolloff),
            'hf_energy_ratio': round(hf, 6),
            'band_energies': [round(e / total, 6) for e in energies]}


def parse_silence(text, duration):
    """Parse ffmpeg silencedetect output into summary intervals (pure)."""
    starts = [float(v) for kind, v in _SILENCE_RE.findall(text or '') if kind == 'start']
    ends = [float(v) for kind, v in _SILENCE_RE.findall(text or '') if kind == 'end']
    intervals = [(s, e) for s, e in zip(starts, ends) if e > s]
    total_silence = sum(end - start for start, end in intervals)
    # Leading silence runs from the track start to the first interval's end;
    # trailing silence only counts when the last interval runs to (near) EOF.
    leading = intervals[0][1] if intervals and intervals[0][0] < 1.0 else 0.0
    trailing = 0.0
    if intervals and duration:
        last_start, last_end = intervals[-1]
        if last_end >= duration - 0.5:
            trailing = last_end - last_start
    ratio = min(1.0, total_silence / duration) if duration else None
    return {'silence_ratio': round(ratio, 6) if ratio is not None else None,
            'leading_silence_sec': round(leading, 3),
            'trailing_silence_sec': round(trailing, 3),
            'longest_silence_sec': round(max((e - s for s, e in intervals), default=0.0), 3),
            'silence_intervals': len(intervals)}


def fingerprint_from_segments(segments):
    """Chroma-sequence fingerprint: per 4 s block [offset_s, top1, top2, energy_q].
    Built from the same 8 kHz decode windows the detectors hear, so two analyses
    of the same recording align block-for-block."""
    blocks = []
    size = audio_core.DECODE_RATE * FP_BLOCK_SECONDS
    for offset, samples in segments or []:
        for start in range(0, len(samples) - size + 1, size):
            block = samples[start:start + size]
            rms = math.sqrt(sum(v * v for v in block) / size) if block else 0.0
            if rms < 1e-4:
                continue
            chroma = audio_core._chroma(audio_core._octave_powers(block))
            ranked = sorted(range(12), key=lambda k: chroma[k], reverse=True)
            blocks.append([int(offset + start // audio_core.DECODE_RATE), ranked[0], ranked[1],
                           min(9, int(rms * 30))])
            if len(blocks) >= 512:
                return {'version': 1, 'blocks': blocks}
    return {'version': 1, 'blocks': blocks}


def fingerprint_similarity(a_blocks, b_blocks):
    """Best block-alignment match fraction (both top-2 pitch classes equal and
    energy buckets within 2). A shift counts only with a meaningful overlap:
    at least FP_MIN_BLOCKS blocks AND half the shorter sequence — a single
    coincident overlapping block can never score 1.0."""
    def _valid(blocks):
        return [b for b in (blocks or [])
                if isinstance(b, (list, tuple)) and len(b) >= 4
                and all(isinstance(v, int) for v in b[:4])]
    a_blocks, b_blocks = _valid(a_blocks), _valid(b_blocks)
    if len(a_blocks) < FP_MIN_BLOCKS or len(b_blocks) < FP_MIN_BLOCKS:
        return 0.0
    min_overlap = max(FP_MIN_BLOCKS, (min(len(a_blocks), len(b_blocks)) + 1) // 2)
    best = 0.0
    for shift in range(-3, 4):
        matched = compared = 0
        for i, block in enumerate(a_blocks):
            j = i + shift
            if 0 <= j < len(b_blocks):
                compared += 1
                other = b_blocks[j]
                if block[1] == other[1] and block[2] == other[2] and abs(block[3] - other[3]) <= 2:
                    matched += 1
        if compared >= min_overlap:
            best = max(best, matched / compared)
    return round(best, 4)


# --------------------------------------------------------- subprocess seams --
def _run_capture(job_id, args, timeout=180, binary=False):
    """job_command-compatible capture that never consults the jobs table.

    helper.command() treats an unknown job id as canceled (by design, for real
    queue jobs), so intelligence work — which is not a queue job — must not route
    through it with a synthetic id. This runs the same pinned-tool argv with the
    same scrubbed env, bounded by timeout, and returns (rc, output).
    """
    run = subprocess.run(args, capture_output=True, timeout=timeout,
                         creationflags=core._flags(), env=core.tool_env())
    if binary:
        data = run.stdout or b''
        # Downstream bound only: subprocess.run has already buffered the output.
        # Legitimate decode windows are ffmpeg -t bounded (<= DECODE_SECONDS at
        # 8 kHz f32 = ~3.9 MB); cap at 4x that and fail loud beyond it upstream.
        cap = audio_core.DECODE_SECONDS * audio_core.DECODE_RATE * 4 * 4
        if len(data) > cap:
            raise RuntimeError('ffmpeg decode output exceeded safety bound')
        return run.returncode, data
    text = (run.stdout or b'').decode('utf-8', 'replace') + (run.stderr or b'').decode('utf-8', 'replace')
    return run.returncode, text[-12000:]


def _run_loudnorm(path):
    """BS.1770 loudness via ffmpeg loudnorm measurement (same filters/targets
    as helper.measure_loudness, without the queue-job command path)."""
    args = [core.tool('ffmpeg'), '-hide_banner', '-nostdin', '-i', str(path),
            '-map', '0:a:0', '-vn', '-af',
            audio_core.audio_filters(True, None, False) + ':print_format=json', '-f', 'null', '-']
    rc, text = _run_capture('intel-loudnorm', args, timeout=300)
    if rc:
        raise RuntimeError('ffmpeg loudness analysis failed')
    matches = core.LOUDNESS.findall(text)
    if not matches:
        raise RuntimeError('ffmpeg did not provide loudness measurements')
    measurements = json.loads(matches[-1])
    pairs = {'measured_I': 'input_i', 'measured_TP': 'input_tp', 'measured_LRA': 'input_lra',
             'measured_thresh': 'input_thresh', 'offset': 'target_offset'}
    try:
        result = {dst: float(measurements[src]) for dst, src in pairs.items()}
        return result if all(math.isfinite(x) for x in result.values()) else None
    except (KeyError, ValueError, TypeError):
        return None


def _iter_pcm16(path, rate, max_seconds=None, channels=1, deadline_seconds=600):
    proc = subprocess.Popen([core.tool('ffmpeg'), '-v', 'error', '-nostdin', '-i', str(path),
                             '-map', '0:a:0', '-vn']
                            + (['-ac', str(channels)] if channels else [])
                            + ['-ar', str(rate), '-f', 's16le', '-'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=core._flags(), env=core.tool_env())
    remaining = int(max_seconds * rate * (channels or 1)) if max_seconds else None
    # Timed reads via a reader thread: a bare proc.stdout.read() blocks forever
    # on a stalled ffmpeg, wedging the calling (threaded-lane) thread. The
    # deadline bounds the whole stream; expiry kills the process (finally).
    chunks = queue.Queue(maxsize=8)
    stop = threading.Event()

    def _put(item):
        # Timed put: after abandonment (stop set) the reader must exit instead
        # of wedging forever on a full queue nobody drains.
        while not stop.is_set():
            try:
                chunks.put(item, timeout=0.2)
                return True
            except queue.Full:
                continue
        return False

    def _reader():
        try:
            while not stop.is_set():
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                if not _put(chunk):
                    return
        except Exception:
            pass
        finally:
            _put(None)

    threading.Thread(target=_reader, daemon=True).start()
    deadline = time.monotonic() + deadline_seconds if deadline_seconds else None
    exhausted = False
    try:
        while True:
            if remaining is not None and remaining <= 0:
                break
            timeout = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                chunk = chunks.get(timeout=timeout)
            except queue.Empty:
                raise TimeoutError('ffmpeg decode exceeded its time budget') from None
            if chunk is None:
                exhausted = True
                break
            samples = array.array('h')
            samples.frombytes(chunk[:len(chunk) - (len(chunk) % 2)])
            if sys.byteorder == 'big':
                samples.byteswap()
            if remaining is not None:
                samples = samples[:remaining]
                remaining -= len(samples)
            yield from samples
        if exhausted and proc.wait(timeout=10) not in (0, None):
            raise RuntimeError('ffmpeg decode failed')
    finally:
        stop.set()
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
        if proc.stdout:
            proc.stdout.close()


def _probe_streams(path):
    run = subprocess.run([core.tool('ffprobe'), '-v', 'error', '-select_streams', 'a:0', '-show_entries',
                          'stream=codec_name,bit_rate,sample_rate,channels:format=duration',
                          '-of', 'json', str(path)],
                         capture_output=True, text=True, timeout=60,
                         creationflags=core._flags(), env=core.tool_env())
    if run.returncode:
        raise RuntimeError('ffprobe failed')
    data = json.loads(run.stdout or '{}')
    stream = (data.get('streams') or [{}])[0]
    try:
        bit_rate = int(int(stream['bit_rate']) / 1000)
    except (KeyError, TypeError, ValueError):
        bit_rate = None
    return {'codec': stream.get('codec_name'),
            'bit_rate_kbps': bit_rate,
            'sample_rate': int(stream['sample_rate']) if stream.get('sample_rate') else None,
            'channels': stream.get('channels'),
            'duration_sec': float((data.get('format') or {}).get('duration') or 0) or None}


def _run_silencedetect(path):
    run = subprocess.run([core.tool('ffmpeg'), '-v', 'info', '-nostdin', '-i', str(path),
                          '-map', '0:a:0', '-af', 'silencedetect=noise=-50dB:d=0.5',
                          '-f', 'null', '-'],
                         capture_output=True, text=True, encoding='utf-8', errors='replace',
                         timeout=300, creationflags=core._flags(), env=core.tool_env())
    if run.returncode:
        raise RuntimeError('ffmpeg silence detection failed')
    return run.stderr or ''


def _stream_stats(path, rate, deadline_seconds=600):
    """One streaming native-rate pass: clipping counters + 1 s RMS windows."""
    rms_windows = []
    clip_iter = _iter_pcm16(path, rate, channels=0, deadline_seconds=deadline_seconds)
    # tee: collect rms windows while clip_stats consumes the same generator.
    # The stream deadline is enforced inside _iter_pcm16's timed reads; the
    # check below (at the window-append point, where count actually reaches
    # rate) is a second, consumer-side bound on total elapsed time.
    started = time.monotonic()

    def tapped():
        acc = 0.0
        count = 0
        for sample in clip_iter:
            acc += (sample / 32768.0) ** 2
            count += 1
            if count >= rate:
                if time.monotonic() - started > deadline_seconds:
                    raise TimeoutError('streaming analysis exceeded its time budget')
                rms_windows.append(math.sqrt(acc / count))
                acc, count = 0.0, 0
            yield sample
        if count:
            rms_windows.append(math.sqrt(acc / count))
    stats = clip_stats(tapped())
    if stats['clipped_samples'] == 0 and stats['peak_linear'] == 0.0:
        raise RuntimeError('ffmpeg produced no audio samples')
    return stats, rms_windows


def _spectral(path):
    samples = array.array('h', _iter_pcm16(path, SPECTRAL_RATE, max_seconds=SPECTRAL_SECONDS))
    blocks = [samples[i:i + SPECTRAL_RATE] for i in range(0, len(samples) - SPECTRAL_RATE + 1, SPECTRAL_RATE)]
    energies = band_energies(blocks)
    return spectral_summary(energies) if energies else None


# ------------------------------------------------------------- orchestration --
_track_lock_stripes = [threading.Lock() for _ in range(64)]


def _lock_for(track_id):
    return _track_lock_stripes[hash(track_id) % len(_track_lock_stripes)]


def analyse_track(track, force=False):
    """Public entry: one analysis per track at a time (threaded-lane safe)."""
    with _lock_for(str(track.get('id') or '')):
        return _analyse_track_locked(track, force=force)


def _analyse_track_locked(track, force=False):
    """Full versioned analysis for one tracks row; persists + mirrors results.

    Sections degrade independently (recorded as *_error); the audio file and
    the preserved BPM/key behaviour are never modified by failures here.
    """
    track_id = track.get('id') or ''
    if not re.fullmatch(r'[0-9a-f]{32}', track_id):
        raise ValueError('Invalid track ID')
    path = Path(track['path'])
    if not path.is_file() or bmdfs.is_link(str(path)) or not bmdfs.is_within(path, core.OUTPUT):
        raise ValueError('Track file is unavailable')
    stat = path.stat()
    store = core.STORE
    if not force:
        latest = store.latest_analysis_report(track_id)
        if latest and latest.get('algo_version') == ALGO_VERSION \
                and latest.get('source_size') == stat.st_size \
                and latest.get('source_mtime') == stat.st_mtime \
                and not any(k.endswith('_error') for k in latest):
            return {**latest, 'cached': True}
    ident = f'intel-{track_id[:16]}'
    report = {'track_id': track_id, 'algo_version': ALGO_VERSION, 'bpm_key_algo': BPM_KEY_ALGO,
              'created': time.time(), 'source_size': stat.st_size, 'source_mtime': stat.st_mtime}
    mirror = {}

    def section(name, fn):
        try:
            value = fn()
            if value is not None:
                report[name] = value
            return value
        except Exception as exc:   # recorded, never fabricated
            LOG.warning('intelligence section %s failed for track %s: %s', name, track_id,
                        core._strip_url_queries(str(exc))[:300])
            report[name + '_error'] = core._strip_url_queries(str(exc))[:300]
            return None

    streams = section('source', lambda: _probe_streams(path))
    duration = (streams or {}).get('duration_sec') or track.get('duration_sec')
    measured = section('loudness', lambda: _run_loudnorm(path))
    if isinstance(measured, dict):
        report['loudness_lufs'] = measured.get('measured_I')
        report['true_peak_dbtp'] = measured.get('measured_TP')
        mirror['loudness_lufs'] = report['loudness_lufs']
        mirror['true_peak_dbtp'] = report['true_peak_dbtp']

    def _clip_and_range():
        rate = int((streams or {}).get('sample_rate') or 44100)
        stats, windows = _stream_stats(path, rate)
        report['clipping'] = stats
        report['dynamic_range_db'] = dynamic_range_db(windows)
        mirror['clipping'] = stats['classification']
        mirror['dynamic_range_db'] = report['dynamic_range_db']
        return stats
    section('clipping', _clip_and_range)

    silence = section('silence', lambda: parse_silence(_run_silencedetect(path), duration))
    if silence:
        mirror['silence_ratio'] = silence['silence_ratio']
        mirror['leading_silence_sec'] = silence['leading_silence_sec']
        mirror['trailing_silence_sec'] = silence['trailing_silence_sec']

    spectral = section('spectral', lambda: _spectral(path))
    if spectral:
        spectral['window'] = f'first {SPECTRAL_SECONDS}s at {SPECTRAL_RATE} Hz (band-energy approx.)'
    if spectral:
        mirror['spectral_centroid_hz'] = spectral['centroid_hz']
        mirror['spectral_rolloff_hz'] = spectral['rolloff_hz']
        mirror['hf_energy_ratio'] = spectral['hf_energy_ratio']

    def _bpm_key():
        segments = audio_core.decode_segments(_run_capture, ident, path,
                                              ffmpeg=core.tool('ffmpeg'), ffprobe=core.tool('ffprobe'),
                                              known_duration=duration)
        if not segments:
            return None
        analysis = audio_core.analyse_segments(segments)
        detail = analysis['tempo']
        bpm = None if detail.get('rescued') else detail.get('bpm')
        result = {'bpm': bpm, 'bpm_alt': detail.get('alt_bpm') if bpm else None,
                  'bpm_ambiguity': detail.get('ambiguity'), 'bpm_confidence': detail.get('confidence'),
                  'rescued': bool(detail.get('rescued')), 'key': analysis.get('key'),
                  'camelot': analysis.get('camelot')}
        report['fingerprint'] = fingerprint_from_segments(segments)
        mirror['fingerprint'] = json.dumps(report['fingerprint'], separators=(',', ':'))
        if bpm is not None:
            mirror.update({'bpm': bpm, 'bpm_alt': result['bpm_alt'],
                           'bpm_ambiguity': result['bpm_ambiguity'],
                           'bpm_confidence': result['bpm_confidence']})
        if result['key']:
            mirror.update({'key_sig': result['key'], 'camelot': result['camelot']})
        return result
    section('bpm_key', _bpm_key)

    # Mirror headline fields unconditionally (None clears a stale success from
    # a previous run when this run's section failed).
    # Spectral/silence/fingerprint mirrors follow the same clear-on-failure rule
    # as loudness/clipping: a failed section must not leave last run's values
    # presented as current. (BPM/key mirrors deliberately preserve download-time
    # measurements on section *error* — they are independent measurements.)
    _spec = report.get('spectral') or {}
    mirror.setdefault('spectral_centroid_hz', _spec.get('centroid_hz'))
    mirror.setdefault('spectral_rolloff_hz', _spec.get('rolloff_hz'))
    mirror.setdefault('hf_energy_ratio', _spec.get('hf_energy_ratio'))
    _sil = report.get('silence') or {}
    mirror.setdefault('silence_ratio', _sil.get('silence_ratio'))
    mirror.setdefault('leading_silence_sec', _sil.get('leading_silence_sec'))
    mirror.setdefault('trailing_silence_sec', _sil.get('trailing_silence_sec'))
    if 'bpm_key' not in report:
        mirror.setdefault('fingerprint', None)
    mirror.setdefault('loudness_lufs', report.get('loudness_lufs'))
    mirror.setdefault('true_peak_dbtp', report.get('true_peak_dbtp'))
    if 'clipping' not in mirror and isinstance(report.get('clipping'), dict):
        mirror['clipping'] = report['clipping']['classification']
    elif 'clipping' not in mirror:
        mirror['clipping'] = None
    mirror.setdefault('dynamic_range_db', report.get('dynamic_range_db'))
    report['indicators'] = _indicators(report)
    try:
        after = path.stat()
        report['source_changed_during_analysis'] = (
            after.st_size != stat.st_size or after.st_mtime != stat.st_mtime)
    except OSError:
        report['source_changed_during_analysis'] = True
    mirror['analysed_at'] = time.time()
    mirror['analysis_version'] = ALGO_VERSION
    store.save_analysis_report(track_id, ALGO_VERSION, report, mirror=mirror)
    return report


def _indicators(report):
    """Factual, objective observations only — no composite quality score."""
    notes = []
    source = report.get('source') or {}
    if source.get('codec'):
        bits = f"Source codec: {source['codec']}"
        if source.get('bit_rate_kbps'):
            bits += f" at {source['bit_rate_kbps']} kbps (measured; bitrate alone does not prove quality)"
        notes.append(bits)
    clipping = report.get('clipping') or {}
    if clipping.get('classification') == 'present':
        notes.append(f"Clipping present: {clipping['clipped_fraction']:.3%} of samples at full scale")
    elif clipping.get('classification') == 'suspected':
        notes.append('Possible clipping: isolated full-scale or near-full-scale samples')
    if report.get('loudness_lufs') is not None:
        notes.append(f"Integrated loudness {report['loudness_lufs']:.1f} LUFS (BS.1770 via ffmpeg loudnorm)")
    if report.get('true_peak_dbtp') is not None:
        notes.append(f"True peak {report['true_peak_dbtp']:.1f} dBTP")
    silence = report.get('silence') or {}
    if silence.get('silence_ratio'):
        notes.append(f"Silence below -50 dB: {silence['silence_ratio']:.1%} of the track")
    spectral = report.get('spectral') or {}
    if spectral.get('hf_energy_ratio') is not None:
        notes.append(f"Energy above 8 kHz: {spectral['hf_energy_ratio']:.2%} (22.05 kHz band analysis)")
    if report.get('dynamic_range_db') is not None:
        notes.append(f"Percentile dynamic range: {report['dynamic_range_db']:.1f} dB (p95/p10 RMS windows)")
    return notes
