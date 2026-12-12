"""Phase 20: corrected Python reference (post binary-cap fix) for decode comparisons.

decode_segments now returns the documented opening stretch (the pre-fix
1.6 MB tail truncation silently delivered the last 50 s for short tracks).
Records per track: first-segment stats, production BPM (full pipeline),
raw first-30s window BPM, and segment offsets — the aligned comparators for
the Phase 19/20 browser measurements.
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
TMPROOT = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase20-ref'
os.environ.setdefault('BMD_DATA_DIR', str(TMPROOT / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(TMPROOT / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E402
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    return shutil.which('ffmpeg') or 'ffmpeg'


def _stats(samples):
    blob = struct.pack(f'<{len(samples)}f', *samples)
    return {
        'n': len(samples),
        'rms': round(math.sqrt(sum(v * v for v in samples) / len(samples)), 8) if samples else 0.0,
        'peak': round(max((abs(v) for v in samples), default=0.0), 8),
        'sha256_f32': hashlib.sha256(blob).hexdigest(),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--ffmpeg', default=None)
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase19/browser_ref.json'))
    args = ap.parse_args(argv)
    ffmpeg = find_ffmpeg(args.ffmpeg)
    ffprobe = str(pathlib.Path(ffmpeg).with_name('ffprobe.exe'))
    TMPROOT.mkdir(parents=True, exist_ok=True)
    helper.open_store(str(TMPROOT / 'parity.db'))
    added = helper.STORE.enqueue([{'id': 'phase20ref'}], metadata=False, normalize=False)['added']
    job_id = added[0] if added else helper.STORE.enqueue(
        [{'id': f'phase20ref{int(time.time())}'}], metadata=False, normalize=False)['added'][0]
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    tracks = []
    for entry in sampling['entries'][:args.n]:
        tid = entry['track_id']
        segments = ac.decode_segments(_runner, job_id, AUDIO_DIR / f'{tid}.mp3',
                                      ffmpeg=ffmpeg, ffprobe=ffprobe)
        if not segments:
            tracks.append({'track_id': tid, 'error': 'decode_failed'})
            continue
        first = segments[0][1]
        win = ac._detect_window(first[:240000], 50, 300)
        detail = ac.bpm_from_segments(segments)
        tracks.append({
            'track_id': tid, 'genre': entry.get('genre'),
            'source_file': f'{tid}.mp3', 'source_sha256': entry.get('audio_sha256'),
            'duration_s': entry.get('duration_s'),
            'python_first_segment': _stats(first),
            'python_production_bpm': detail['bpm'],
            'python_window_bpm': ac.detect_bpm(first),
            'python_first30_window_bpm': None if win is None or win['gated'] else round(win['bpm']),
            'segment_offsets': [o for o, _ in segments],
            'segment_lengths': [len(s) for _, s in segments],
        })
        print(f"{tid}: seg0_n={len(first)} win30={tracks[-1]['python_first30_window_bpm']} prod={detail['bpm']}")
    out = {'generated_by': 'scripts/phase20_reference.py (post-cap-fix production decode)',
           'sample_rate': ac.DECODE_RATE, 'n_tracks': len(tracks), 'tracks': tracks}
    out_path = pathlib.Path(args.out)
    out_path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"reference: {len(tracks)} tracks -> {out_path}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
