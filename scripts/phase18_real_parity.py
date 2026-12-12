"""Phase 18 WP4 (Python side): authoritative results + identical-input exports for JS.

Decodes all 200 persistent tracks via the production path (helper.command +
decode_segments), records production timings/results, refusal attribution
(reusing Phase 17's scoring replication), and exports every decoded segment
as concatenated float32le with an offsets manifest under
%TEMP%/bmd-phase18-parity/, so the JS runner analyses byte-identical input.
Interchange files in %TEMP% are not campaign data.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import struct
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
EXPORT_DIR = pathlib.Path(tempfile.gettempdir()) / 'bmd-phase18-parity'
os.environ.setdefault('BMD_DATA_DIR', str(EXPORT_DIR / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(EXPORT_DIR / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import audio_core as ac  # noqa: E402
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

AUDIO_DIR = ROOT.parent / 'annotation_campaign' / 'audio'
_spec = importlib.util.spec_from_file_location(
    'phase17_hpcp_experiment', ROOT / 'scripts' / 'phase17_hpcp_experiment.py')
P17 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P17)


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    return shutil.which('ffmpeg') or 'ffmpeg'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ffmpeg', default=None)
    ap.add_argument('--ffprobe', default=None)
    args = ap.parse_args(argv)
    ffmpeg = find_ffmpeg(args.ffmpeg)
    ffprobe = args.ffprobe or str(pathlib.Path(ffmpeg).with_name('ffprobe.exe'))
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    raw_dir = EXPORT_DIR / 'raw'
    raw_dir.mkdir(parents=True, exist_ok=True)
    helper.open_store(str(EXPORT_DIR / 'parity.db'))
    added = helper.STORE.enqueue([{'id': 'phase18parity'}], metadata=False, normalize=False)['added']
    job_id = added[0] if added else helper.STORE.enqueue(
        [{'id': f'phase18parity{int(time.time())}'}], metadata=False, normalize=False)['added'][0]
    sampling = json.loads((ROOT / 'evaluations/stage8-sampling-manifest.json').read_text(encoding='utf-8'))
    np = ac._numpy_or_none()
    rows = []
    for entry in sampling['entries']:
        tid = entry['track_id']
        t0 = time.perf_counter()
        segments = ac.decode_segments(_runner, job_id, AUDIO_DIR / f'{tid}.mp3',
                                      ffmpeg=ffmpeg, ffprobe=ffprobe)
        decode_ms = (time.perf_counter() - t0) * 1000
        if not segments:
            rows.append({'track_id': tid, 'genre': entry.get('genre'), 'error': 'decode_failed'})
            continue
        # identical-input export: concatenated f32le + offsets
        blob = b''.join(struct.pack(f'<{len(s)}f', *s) for _, s in segments)
        (raw_dir / f'{tid}.f32').write_bytes(blob)
        offsets = []
        pos = 0
        for off, s in segments:
            offsets.append({'offset': off, 'start': pos, 'samples': len(s)})
            pos += len(s)
        t1 = time.perf_counter()
        detail = ac.bpm_from_segments(segments)
        bpm_ms = (time.perf_counter() - t1) * 1000
        t2 = time.perf_counter()
        prod_key, prod_reason, prod_margins = None, 'no_numpy', {}
        if np is not None:
            try:
                chroma = ac._hpcp_chroma(segments, np)
            except Exception:
                chroma = None
            if chroma:
                prod_key, prod_reason, prod_margins = P17.score_with_reason(
                    [chroma], [1.0], ac._EDMA_MAJOR, ac._EDMA_MINOR)
            else:
                prod_reason = 'no_chroma'
        fb_key, fb_margins = None, {}
        if prod_key is None:
            chromas, weights = P17.fallback_chromas(segments)
            fb_key, _fb_reason, fb_margins = P17.score_with_reason(chromas, weights, ac._MAJOR, ac._MINOR)
        key_ms = (time.perf_counter() - t2) * 1000
        rows.append({
            'track_id': tid, 'genre': entry.get('genre'),
            'input_sha256': hashlib.sha256(blob).hexdigest(),
            'segments': offsets,
            'raw_file': f'{tid}.f32',
            'python_bpm': detail['bpm'],
            'python_bpm_confidence': round(detail['confidence'], 4),
            'python_alt_bpm': detail['alt_bpm'],
            'python_ambiguity': detail['ambiguity'],
            'python_e1_applied': bool(detail.get('e1_applied')),
            'python_sections': detail['sections'],
            'python_prod_key': prod_key, 'python_prod_reason': prod_reason,
            'python_prod_margins': prod_margins,
            'python_fb_key': fb_key, 'python_fb_margins': fb_margins,
            'python_decode_ms': round(decode_ms, 1),
            'python_bpm_ms': round(bpm_ms, 1),
            'python_key_ms': round(key_ms, 1),
        })
        print(f"{tid}: bpm={detail['bpm']} e1={detail.get('e1_applied')} prod_key={prod_key} ({prod_reason}) fb={fb_key}")
    doc = {'n_tracks': len(rows), 'rows': rows}
    (EXPORT_DIR / 'python_results.json').write_text(
        json.dumps(doc, indent=1, ensure_ascii=False), encoding='utf-8')
    ok = [r for r in rows if 'error' not in r]
    print(f"scored={len(ok)}/{len(rows)} failed={len(rows) - len(ok)} -> {EXPORT_DIR}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
