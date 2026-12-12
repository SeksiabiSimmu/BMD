"""Phase 20 WP1 (Python exports): stereo-48k and mono-48k references for Experiments A/B/C.

Per track (first N sampling entries): ffmpeg-decode the persistent MP3 to
stereo 48000 Hz float32le (planar ch0/ch1 files) and mono 48000 Hz float32le
(production swresample downmix at native rate), recording per-file stats and
SHA-256. Exports land in <Antigravity>/bmd-phase20-tmp/ (outside the repo,
served to the browser harness). Interchange only — not campaign data.
"""
import argparse
import hashlib
import json
import math
import os
import pathlib
import shutil
import struct
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
TMPROOT = ROOT.parent / 'bmd-phase20-tmp'
os.environ.setdefault('BMD_DATA_DIR', str(TMPROOT / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(TMPROOT / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'
RAW48 = TMPROOT / 'raw48'


def _find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    return shutil.which('ffmpeg') or 'ffmpeg'


def _decode(ffmpeg, job_id, path, channels, out_file, seconds=32):
    # File output, not pipe: helper.command truncates piped binary to the last
    # 1.6 MB (by design for <=50 s mono@8k production decodes; a 32 s stereo@48k
    # decode is 12 MB and would be tail-truncated — Phase 20 caught this).
    args = [ffmpeg, '-hide_banner', '-nostdin', '-y', '-i', str(path), '-map', '0:a:0', '-vn',
            '-ac', str(channels), '-ar', '48000', '-t', str(seconds), '-f', 'f32le', str(out_file)]
    rc, _output = _runner(job_id, args, 180, binary=True)
    if rc or not out_file.exists():
        return None
    data = out_file.read_bytes()
    n = len(data) // (4 * channels)
    flat = struct.unpack_from(f'<{n * channels}f', data)
    if channels == 1:
        return [list(flat)]
    return [list(flat[0::2]), list(flat[1::2])]


def _stats(samples):
    if not samples:
        return {'n': 0, 'rms': 0.0, 'peak': 0.0, 'sha256_f32': hashlib.sha256(b'').hexdigest()}
    blob = struct.pack(f'<{len(samples)}f', *samples)
    return {
        'n': len(samples),
        'rms': round(math.sqrt(sum(v * v for v in samples) / len(samples)), 8),
        'peak': round(max(abs(v) for v in samples), 8),
        'sha256_f32': hashlib.sha256(blob).hexdigest(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--ffmpeg', default=None)
    args = ap.parse_args(argv)
    ffmpeg = _find_ffmpeg(args.ffmpeg)
    RAW48.mkdir(parents=True, exist_ok=True)
    helper.open_store(str(TMPROOT / 'parity.db'))
    added0 = helper.STORE.enqueue([{'id': 'phase20exp'}], metadata=False, normalize=False)['added']
    job_id = added0[0] if added0 else helper.STORE.enqueue(
        [{'id': f'phase20exp{int(time.time())}'}], metadata=False, normalize=False)['added'][0]
    rc, version_out = _runner(job_id, [ffmpeg, '-version'], 30)
    version = version_out.decode('utf-8', 'replace').splitlines()[0] if isinstance(version_out, bytes) else str(version_out).splitlines()[0]
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    tracks = []
    for entry in sampling['entries'][:args.n]:
        tid = entry['track_id']
        src = AUDIO_DIR / f'{tid}.mp3'
        stereo = _decode(ffmpeg, job_id, src, 2, RAW48 / f'{tid}_stereo48.f32')
        mono = _decode(ffmpeg, job_id, src, 1, RAW48 / f'{tid}_mono48_raw.f32')
        if stereo is None or mono is None:
            tracks.append({'track_id': tid, 'error': 'ffmpeg_decode_failed'})
            continue
        for pi, ch in enumerate(stereo):
            (RAW48 / f'{tid}_ch{pi}.f32').write_bytes(struct.pack(f'<{len(ch)}f', *ch))
        (RAW48 / f'{tid}_mono48.f32').write_bytes(struct.pack(f'<{len(mono[0])}f', *mono[0]))
        tracks.append({
            'track_id': tid, 'genre': entry.get('genre'),
            'source_sha256': entry.get('audio_sha256'),
            'ffmpeg_stereo48': [_stats(stereo[0]), _stats(stereo[1])],
            'ffmpeg_mono48': _stats(mono[0]),
        })
        print(f"{tid}: stereo_n={len(stereo[0])} mono_n={len(mono[0])}")
    doc = {'generated_by': 'scripts/phase20_exports.py', 'ffmpeg_version': version,
           'sample_rate': 48000, 'n_tracks': len(tracks), 'tracks': tracks}
    (TMPROOT / 'exports.json').write_text(json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"exported {len(tracks)} tracks -> {TMPROOT}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
