"""Phase 15 WP6 (Python side): score persistent real tracks, export first-segment PCM for JS.

For the first N sampling-manifest tracks: decode with the production
decode_segments (via helper.command, the production job runner), run the
production facade analyse_segments, also record the single-stretch
comparators the JS prototype implements (detect_bpm / detect_key on the
first segment), and export that first segment as raw float32le for the JS
runner. This measures Python↔JS agreement on REAL audio — it is not
accuracy vs human labels (none exist). Exports go to
%TEMP%/bmd-phase15-parity/ (interchange only, not campaign data).
"""
import argparse
import json
import os
import pathlib
import shutil
import struct
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORT_DIR = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase15-parity'
# Keep any helper import side-effectful paths inside %TEMP%.
os.environ.setdefault('BMD_DATA_DIR', str(EXPORT_DIR / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(EXPORT_DIR / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E402
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402  (production job runner)

EXPORT_DIR.mkdir(parents=True, exist_ok=True)
helper.open_store(str(EXPORT_DIR / 'parity.db'))  # command()'s cancellation checks read STORE
_added = helper.STORE.enqueue([{'id': 'phase15parity'}], metadata=False, normalize=False)['added']
JOB_ID = _added[0] if _added else helper.STORE.enqueue(
    [{'id': f'phase15parity{int(time.time())}'}], metadata=False, normalize=False)['added'][0]

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    return shutil.which('ffmpeg') or 'ffmpeg'


def score_tracks(track_ids, ffmpeg, ffprobe):
    rows = []
    raw_dir = EXPORT_DIR / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    for tid in track_ids:
        t0 = time.perf_counter()
        segments = ac.decode_segments(_runner, JOB_ID, AUDIO_DIR / f'{tid}.mp3',
                                      ffmpeg=ffmpeg, ffprobe=ffprobe)
        if not segments:
            rows.append({'track_id': tid, 'error': 'decode_failed'})
            continue
        result = ac.analyse_segments(segments)
        first = segments[0][1]
        raw_path = raw_dir / f'{tid}.f32'
        raw_path.write_bytes(struct.pack(f'<{len(first)}f', *first))
        rows.append({
            'track_id': tid,
            'genre': None,
            'python_production_bpm': result['tempo']['bpm'],
            'python_production_confidence': round(result['tempo']['confidence'], 4),
            'python_production_key': result['key'],
            'python_window_bpm': ac.detect_bpm(first),
            'python_first30_window_bpm': ac.detect_bpm(first[:240000]),
            'python_fallback_key': ac.detect_key(first),
            'n_segments': len(segments),
            'first_segment_samples': len(first),
            'first_segment_file': raw_path.name,
            'python_ms': round((time.perf_counter() - t0) * 1000, 1),
        })
        print(f"{tid}: prod_bpm={result['tempo']['bpm']} win_bpm={rows[-1]['python_window_bpm']} "
              f"prod_key={result['key']} fb_key={rows[-1]['python_fallback_key']}")
    return rows


def summarize(rows):
    ok = [r for r in rows if 'error' not in r]
    return {
        'n_tracks': len(rows),
        'n_scored': len(ok),
        'n_decode_failed': len(rows) - len(ok),
        'rows': rows,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--ffmpeg', default=None)
    ap.add_argument('--ffprobe', default=None)
    args = ap.parse_args(argv)
    ffmpeg = find_ffmpeg(args.ffmpeg)
    ffprobe = args.ffprobe or str(pathlib.Path(ffmpeg).with_name('ffprobe.exe'))
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    entries = sampling['entries'][:args.n]
    genre_by_id = {e['track_id']: e.get('genre') for e in entries}
    rows = score_tracks([e['track_id'] for e in entries], ffmpeg, ffprobe)
    for r in rows:
        r['genre'] = genre_by_id.get(r['track_id'])
    doc = summarize(rows)
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    (EXPORT_DIR / 'python_results.json').write_text(
        json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"scored={doc['n_scored']}/{doc['n_tracks']} failed={doc['n_decode_failed']} -> {EXPORT_DIR}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
