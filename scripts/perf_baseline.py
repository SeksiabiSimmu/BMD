#!/usr/bin/env python3
"""Repeatable performance baseline for BMD (Phase 6 regression prevention).

Measures, on this machine: native-host import/startup and spawn-to-health
latency, idle CPU of the host process, SQLite queue operations at 500 jobs,
ffmpeg pipeline shapes on a 180 s synthetic song (when the pinned ffmpeg is
available in .release-cache), and installer diagnose/hostcheck timing on a
scratch layout. Prints one line per measurement and a JSON block; exits
non-zero only when a gross-regression threshold is crossed (set generously
above the Phase 6 baselines so ordinary machine variance never flakes):

    spawn->health      > 2000 ms   (baseline ~100 ms)
    store.page(50)     >   50 ms   (baseline ~0.3 ms at 500 jobs)
    store.update       >   25 ms   (baseline ~0.9 ms incl. WAL commit)

Everything runs against scratch directories and the pinned tool cache; the
user's real profile, queue and library are never touched. Run from the repo
root:  python scripts/perf_baseline.py [--json-out PATH]
"""
import argparse
import contextlib
import ctypes
import io
import json
import os
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HELPER = ROOT / 'app' / 'helper'
INSTALLER = ROOT / 'app' / 'installer'
sys.path.insert(0, str(HELPER))
sys.path.insert(0, str(INSTALLER))

THRESHOLDS = {'host_spawn_health_ms': 2000, 'store_page_ms': 50, 'store_update_ms': 25}


def frame(obj):
    raw = json.dumps(obj).encode()
    return struct.pack('<I', len(raw)) + raw


def read_frame(stream):
    (size,) = struct.unpack('<I', stream.read(4))
    return json.loads(stream.read(size))


def host_cpu_seconds(pid):
    kernel32 = ctypes.windll.kernel32

    class FT(ctypes.Structure):
        _fields_ = [('lo', ctypes.c_ulong), ('hi', ctypes.c_ulong)]

    handle = kernel32.OpenProcess(0x1000, False, pid)
    try:
        create, exit_, kern, user = FT(), FT(), FT(), FT()
        kernel32.GetProcessTimes(handle, ctypes.byref(create), ctypes.byref(exit_),
                                 ctypes.byref(kern), ctypes.byref(user))
        return ((kern.hi << 32 | kern.lo) + (user.hi << 32 | user.lo)) / 1e7
    finally:
        kernel32.CloseHandle(handle)


def spawn_host(scratch):
    scratch.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, BMD_DATA_DIR=str(scratch / 'data'),
               BMD_INSTALL_ROOT=str(scratch / 'install'),
               BMD_APP_ROOT=str(scratch / 'install' / 'app'),
               BMD_OUTPUT=str(scratch / 'music'),
               PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(HELPER))
    logf = open(scratch / 'stderr.txt', 'wb')
    # Bootstrap via runpy so the spawn also works under embeddable/isolated Python
    # builds (which ignore PYTHONPATH and do not add the script directory).
    boot = ("import sys, runpy; sys.path.insert(0, %r); "
            "runpy.run_path(%r, run_name='__main__')") % (str(HELPER), str(HELPER / 'native_host.py'))
    proc = subprocess.Popen([sys.executable, '-c', boot],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=logf, env=env)
    return proc, logf


def median_ms(fn, runs=3):
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json-out', default=None, help='also write the JSON results here')
    args = parser.parse_args()
    results = {}

    scratch = Path(tempfile.mkdtemp(prefix='bmd-perf-'))
    try:
        # Host spawn -> first health answer (interpreter + imports + store open).
        times = []
        for i in range(3):
            proc, logf = spawn_host(scratch / f'host{i}')
            try:
                start = time.perf_counter()
                proc.stdin.write(frame({'id': 1, 'method': 'health', 'params': {}}))
                proc.stdin.flush()
                assert read_frame(proc.stdout).get('ok')
                times.append((time.perf_counter() - start) * 1000)
            finally:
                proc.kill()
                proc.wait(timeout=10)
                logf.close()
        results['host_spawn_health_ms'] = round(statistics.median(times))

        # Idle CPU over 5 s with the request stream open.
        proc, logf = spawn_host(scratch / 'hostidle')
        try:
            proc.stdin.write(frame({'id': 1, 'method': 'health', 'params': {}}))
            proc.stdin.flush()
            read_frame(proc.stdout)
            time.sleep(1)
            cpu0 = host_cpu_seconds(proc.pid)
            time.sleep(5)
            results['host_idle_cpu_pct_of_one_core'] = round((host_cpu_seconds(proc.pid) - cpu0) / 5 * 100, 3)
        finally:
            proc.kill()
            proc.wait(timeout=10)
            logf.close()

        # SQLite queue operations at a realistic history size.
        import store as store_mod
        st = store_mod.Store(scratch / 'q.sqlite3')
        for i in range(500):
            st.enqueue([{'id': f'{i:011d}'[-11:], 'title': f'Track {i}'}], True, False, format='wav')
        with st.lock:
            st.conn.execute("UPDATE jobs SET state='done' WHERE rowid % 5 != 0")
            st.conn.commit()
        results['store_page_ms'] = round(median_ms(lambda: st.page(limit=50), runs=9), 2)
        results['store_counts_ms'] = round(median_ms(st.counts, runs=9), 3)
        first = st.page(limit=50)[0][0]
        results['store_update_ms'] = round(
            median_ms(lambda: st.update(first['id'], message='bench tick'), runs=7), 2)
        st.close()

        # ffmpeg pipeline shapes on a 180 s song, when the pinned tools are cached.
        cache = ROOT / '.release-cache' / 'ffmpeg-b9bbbb3acece000c.bin'
        if cache.is_file():
            tools = scratch / 'ffmpeg'
            with zipfile.ZipFile(cache) as zipped:
                zipped.extractall(tools)
            ffmpeg = tools / 'ffmpeg-9.1-essentials_build' / 'bin' / 'ffmpeg.exe'
            song = scratch / 'song180.wav'
            subprocess.run([str(ffmpeg), '-v', 'error', '-y', '-f', 'lavfi', '-i',
                            'sine=frequency=440:duration=180', '-ac', '2', '-ar', '48000',
                            str(song)], check=True, capture_output=True)
            results['ffmpeg_loudnorm_measure_ms'] = round(median_ms(
                lambda: subprocess.run([str(ffmpeg), '-v', 'error', '-i', str(song), '-af',
                                        'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json',
                                        '-f', 'null', '-'], capture_output=True, check=True)))
            results['ffmpeg_flac_encode_ms'] = round(median_ms(
                lambda: subprocess.run([str(ffmpeg), '-v', 'error', '-y', '-i', str(song),
                                        '-c:a', 'flac', str(scratch / 'o.flac')],
                                       capture_output=True, check=True)))
        else:
            print('ffmpeg shapes skipped: pinned tool cache not present')

        # Installer checks on a scratch (not-installed) layout: deterministic, no spawn.
        import installer_core as ic
        layout = ic.Layout(scratch / 'inst', scratch / 'inst-data', scratch / 'inst-music')
        def quiet(fn):
            with contextlib.redirect_stdout(io.StringIO()):
                return fn()
        results['installer_diagnose_scratch_ms'] = round(
            median_ms(lambda: quiet(lambda: ic.diagnose(layout, ic.FakeRegistry()))))
        results['installer_hostcheck_scratch_ms'] = round(
            median_ms(lambda: quiet(lambda: ic.hostcheck(layout, ic.FakeRegistry()))))
    finally:
        import shutil
        shutil.rmtree(scratch, ignore_errors=True)

    for key, value in results.items():
        print(f'{key}: {value}')
    print(json.dumps(results, indent=2, sort_keys=True))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, indent=2, sort_keys=True), encoding='utf-8')

    failures = [f'{key}={value} > {limit}' for key, limit in THRESHOLDS.items()
                if key in results and results[key] > limit]
    if failures:
        print('GROSS REGRESSION: ' + '; '.join(failures))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
