"""Phase 19 WP1 (reference side): Python production decode stats for browser comparison.

For the first N sampling tracks: take the production-decoded first segment
(reusing the Phase 18 identical-input exports in %TEMP%/bmd-phase18-parity/
when present, else decoding fresh via the production path) and record sample
count, RMS, peak, SHA-256 of the float32le bytes, plus production/window BPM
results. The browser harness (evaluations/phase19/decode-harness.html) decodes
the same MP3s with Web Audio and compares against this reference — decoder
differences are measured, never assumed away.
Output: evaluations/phase19/browser_ref.json (small; raws stay in %TEMP%).
"""
import argparse
import hashlib
import json
import math
import os
import pathlib
import struct
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORT18 = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase18-parity'
os.environ.setdefault('BMD_DATA_DIR', str(EXPORT18 / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(EXPORT18 / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E402
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'


def _stats(samples):
    blob = struct.pack(f'<{len(samples)}f', *samples)
    rms = math.sqrt(sum(v * v for v in samples) / len(samples)) if samples else 0.0
    return {
        'n': len(samples),
        'rms': round(rms, 8),
        'peak': round(max((abs(v) for v in samples), default=0.0), 8),
        'sha256_f32': hashlib.sha256(blob).hexdigest(),
    }


def _find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    import shutil
    return shutil.which('ffmpeg') or 'ffmpeg'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--n', type=int, default=30)
    ap.add_argument('--ffmpeg', default=None)
    ap.add_argument('--out', default=str(ROOT / 'evaluations/phase19/browser_ref.json'))
    args = ap.parse_args(argv)
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    entries = sampling['entries'][:args.n]
    phase18 = {}
    p18_path = EXPORT18 / 'python_results.json'
    if p18_path.exists():
        doc18 = json.loads(p18_path.read_text(encoding='utf-8'))
        phase18 = {r['track_id']: r for r in doc18['rows']}
    need_decode = [e for e in entries if e['track_id'] not in phase18]
    if need_decode:
        EXPORT18.mkdir(parents=True, exist_ok=True)
        helper.open_store(str(EXPORT18 / 'parity.db'))
        added = helper.STORE.enqueue([{'id': 'phase19ref'}], metadata=False, normalize=False)['added']
        job_id = added[0] if added else helper.STORE.enqueue(
            [{'id': 'phase19refx'}], metadata=False, normalize=False)['added'][0]
        ffmpeg = _find_ffmpeg(args.ffmpeg)
        ffprobe = str(pathlib.Path(ffmpeg).with_name('ffprobe.exe'))
        for e in need_decode:
            segments = ac.decode_segments(_runner, job_id, AUDIO_DIR / f"{e['track_id']}.mp3",
                                          ffmpeg=ffmpeg, ffprobe=ffprobe)
            first = segments[0][1] if segments else []
            phase18[e['track_id']] = {
                'track_id': e['track_id'], 'segments': [
                    {'offset': o, 'samples': len(s)} for o, s in segments],
                'python_bpm': ac.bpm_from_segments(segments)['bpm'] if segments else None,
                'python_window_bpm': ac.detect_bpm(first) if segments else None,
                '_first_samples': list(first),
            }
    tracks = []
    for e in entries:
        tid = e['track_id']
        r18 = phase18[tid]
        raw_path = EXPORT18 / 'raw' / f'{tid}.f32'
        if raw_path.exists() and '_first_samples' not in r18:
            blob = raw_path.read_bytes()
            seg0 = r18['segments'][0]
            first_blob = blob[seg0['start'] * 4:(seg0['start'] + seg0['samples']) * 4]
            samples = list(struct.unpack(f"<{len(first_blob) // 4}f", first_blob))
        else:
            samples = r18.get('_first_samples') or []
        tracks.append({
            'track_id': tid,
            'genre': e.get('genre'),
            'source_file': f'{tid}.mp3',
            'source_sha256': e.get('audio_sha256'),
            'duration_s': e.get('duration_s'),
            'python_first_segment': _stats(samples),
            'python_production_bpm': r18.get('python_bpm'),
            'python_window_bpm': (r18.get('python_window_bpm') if r18.get('python_window_bpm') is not None
                                  else ac.detect_bpm(samples)),
            # Raw single-window reading on identical first-30s samples (pre-aggregation/E1):
            # this is the comparator for the JS window reading, not detect_bpm.
            'python_first30_window_bpm': (
                lambda w: None if w is None or w['gated'] else round(w['bpm']))(
                ac._detect_window(samples[:240000], 50, 300)),
            'segment_offsets': [s['offset'] for s in r18.get('segments', [])],
        })
    out = {'generated_by': 'scripts/phase19_browser_decode.py', 'sample_rate': ac.DECODE_RATE,
           'n_tracks': len(tracks), 'tracks': tracks}
    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"reference: {len(tracks)} tracks -> {out_path}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
