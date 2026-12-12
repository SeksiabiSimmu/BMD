"""Phase 20 WP1/WP2: measure ffmpeg libswresample 48000->8000 impulse responses.

For each input phase p in 0..5 (impulse at sample 48000+p of a 3 s mono48
float stream), resample with the production ffmpeg defaults to 8000 Hz and
record the output kernel around index 8000. The kernels are written to
tests/js/ffmpeg_resample_kernel.js as data (regenerate explicitly; review diffs).
This is system identification of a resampler filter — not detector tuning:
no labels, no thresholds, no track fitting involved.
"""
import json
import os
import pathlib
import struct
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
TMPROOT = ROOT.parent / 'bmd-phase20-tmp'
os.environ.setdefault('BMD_DATA_DIR', str(TMPROOT / 'bmd-data'))
os.environ.setdefault('BMD_OUTPUT', str(TMPROOT / 'bmd-output'))
sys.path.insert(0, str(ROOT / 'app' / 'helper'))
import helper  # noqa: E402
from helper import command as _runner  # noqa: E402

WORK = TMPROOT / 'swr-measure'
HALF = 48  # output taps each side of the centre


def find_ffmpeg():
    candidate = pathlib.Path(tempfile.gettempdir()) / 'bmd-tools' / 'ffmpeg.exe'
    if candidate.exists():
        return str(candidate)
    import shutil
    return shutil.which('ffmpeg') or 'ffmpeg'


def measure(ffmpeg, job_id):
    WORK.mkdir(parents=True, exist_ok=True)
    kernels = {}
    for phase in range(6):
        n_in = 48000 * 3
        buf = bytearray(n_in * 4)
        struct.pack_into('<f', buf, (48000 + phase) * 4, 1.0)
        in_path = WORK / f'imp{phase}.f32'
        out_path = WORK / f'imp{phase}_8k.f32'
        in_path.write_bytes(bytes(buf))
        args = [ffmpeg, '-hide_banner', '-nostdin', '-y',
                '-f', 'f32le', '-ar', '48000', '-ac', '1', '-i', str(in_path),
                '-ar', '8000', '-f', 'f32le', str(out_path)]
        rc, _ = _runner(job_id, args, 60, binary=True)
        if rc or not out_path.exists():
            raise RuntimeError(f'impulse measure failed phase={phase} rc={rc}')
        data = out_path.read_bytes()
        out = struct.unpack(f'<{len(data) // 4}f', data)
        centre = 8000  # floor((48000+phase)/6)
        kernels[str(phase)] = [round(out[centre + t], 8) for t in range(-HALF, HALF)]
        print(f"phase {phase}: out_n={len(out)} kernel_sum={sum(kernels[str(phase)]):.6f} "
              f"max={max(kernels[str(phase)]):.4f}")
    return kernels


def main():
    ffmpeg = find_ffmpeg()
    rc, version_out = _runner('p20ver', [ffmpeg, '-version'], 30) if False else (None, None)
    WORK.mkdir(parents=True, exist_ok=True)
    helper.open_store(str(TMPROOT / 'parity.db'))
    added = helper.STORE.enqueue([{'id': 'phase20swr'}], metadata=False, normalize=False)['added']
    import time
    job_id = added[0] if added else helper.STORE.enqueue(
        [{'id': f'phase20swr{int(time.time())}'}], metadata=False, normalize=False)['added'][0]
    rc, version_out = _runner(job_id, [ffmpeg, '-version'], 30)
    version = version_out.decode('utf-8', 'replace').splitlines()[0] if isinstance(version_out, bytes) else str(version_out).splitlines()[0]
    kernels = measure(ffmpeg, job_id)
    js = (
        "'use strict';\n"
        "/**\n"
        " * ffmpeg libswresample 48000->8000 polyphase kernels measured by\n"
        " * scripts/phase20_measure_swr.py (impulse responses, phases 0..5,\n"
        " * taps -48..47 around the centre output). Regenerate explicitly and\n"
        " * review diffs; do not hand-edit. Generated data, no detector logic.\n"
        " */\n"
        f"const FFMPEG_VERSION = {json.dumps(version)};\n"
        f"const SWR_KERNELS_48K_8K = {json.dumps(kernels)};\n"
        "if (typeof module !== 'undefined' && module.exports) {\n"
        "  module.exports = { FFMPEG_VERSION, SWR_KERNELS_48K_8K };\n"
        "}\n"
        "if (typeof globalThis !== 'undefined') {\n"
        "  globalThis.SWR_KERNELS_48K_8K = SWR_KERNELS_48K_8K;\n"
        "}\n"
    )
    out = ROOT / 'tests' / 'js' / 'ffmpeg_resample_kernel.js'
    out.write_text(js, encoding='utf-8', newline='\n')  # payload gate: LF only
    print(f"wrote {out} (ffmpeg: {version})")
    return kernels


if __name__ == '__main__':
    main()
