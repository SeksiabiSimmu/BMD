"""Shared fixtures: a fake yt-dlp that really produces audio via the real ffmpeg.

The fake has to be launchable the way the helper launches tools: on POSIX a shebang script named
`yt-dlp`; on Windows a `yt-dlp.bat` shim next to a plain `yt-dlp.py` (CreateProcess runs batch
files through cmd.exe). Since Phase 2 `helper.tool()` is fail-closed and never searches PATH for
pinned tools, the fakes live in the tools folder itself, which is also where `make_tools` links
the real ffmpeg/ffprobe the pipeline stages need.
"""
import contextlib
import hashlib
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'app' / 'helper'
sys.path.insert(0, str(HELPER))
sys.path.insert(0, str(ROOT / 'app' / 'installer'))
# The suites serve fake tools from a loopback HTTP server; production setup
# never sets this, and installer_core.check_url refuses loopback HTTP without it.
os.environ.setdefault('BMD_ALLOW_LOOPBACK_HTTP', '1')

# Containment (Phase 5.1 review F-2): pin APPDATA to a throwaway root for the whole
# suite process. Layout derives its Start Menu folder from APPDATA at construction;
# with the ambient (real) APPDATA, any future Layout+uninstall test could delete the
# developer's real shortcuts. Per-class pins remain as defense in depth; this makes
# the safe state the default. (Models the ambient Start Menu sentinel-verified in
# Phases 4-5: real profile byte-identical across full-discover runs.)
_APPDATA_ROOT = Path(tempfile.mkdtemp(prefix='bmd-test-appdata-')) / 'Roaming'
_APPDATA_ROOT.mkdir(parents=True, exist_ok=True)
os.environ['APPDATA'] = str(_APPDATA_ROOT)

ON_WINDOWS = os.name == 'nt'


def make_link(target, link):
    """Create a link to `target` at `link`.

    On Windows a directory junction is used, because creating a symlink needs Developer
    Mode; on POSIX a symlink is created. `target` must be a directory on Windows.
    """
    if ON_WINDOWS:
        import _winapi
        _winapi.CreateJunction(os.fspath(target), os.fspath(link))
    else:
        os.symlink(os.fspath(target), os.fspath(link))

FAKE_YTDLP_CODE = r'''
import json, os, subprocess, sys, time
from pathlib import Path
args = sys.argv[1:]
state = Path(os.environ['FAKE_STATE']); state.mkdir(parents=True, exist_ok=True)
mode = (state / 'mode').read_text().strip() if (state / 'mode').exists() else 'ok'
template = Path(args[args.index('-o') + 1])
work = template.parent
vid = args[-1].split('v=')[-1]
with open(state / 'calls.log', 'a') as log:
    log.write(json.dumps({'part_existed': any(work.glob('*.part')), 'continue': '--continue' in args}) + '\n')
if mode == 'unavailable':
    print('ERROR: [youtube] %s: Video unavailable' % vid); sys.exit(1)
if mode.startswith('http_'):
    # Phase 3 failure injection: http_403 / http_404 / http_429 / http_500.
    print('ERROR: unable to download video data: HTTP Error %s' % mode[5:]); sys.exit(1)
if mode == 'disconnect':
    # Server drops mid-transfer every attempt: a .part is left, never a complete source.
    (work / 'source.m4a.part').write_bytes(b'x' * 4096)
    print('[download]  40.0% of 3.00MiB', flush=True)
    print('ERROR: Connection reset by peer'); sys.exit(1)
if mode == 'sleep':
    for i in range(300):
        print('[download]  %d.0%% of 3.00MiB' % (i % 90), flush=True); time.sleep(.1)
    sys.exit(0)
final = work / 'source.m4a'
part = work / 'source.m4a.part'
if mode == 'part_then_ok' and not part.exists():
    part.write_bytes(b'x' * 4096)
    print('[download]  40.0% of 3.00MiB', flush=True)
    print('ERROR: unable to download video data: HTTP Error 503'); sys.exit(1)
if part.exists():
    part.unlink()
print('[download]  50.0% of 3.00MiB', flush=True)
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3',
                '-c:a', 'aac', str(final)], check=True)
print('[download] 100% of 3.00MiB', flush=True)
(work / 'source.info.json').write_text(json.dumps(
    {'id': vid, 'title': 'Test Song', 'uploader': 'Test Artist', 'duration': 3.0,
     'upload_date': '20240101', 'acodec': 'aac'}))
if '--write-thumbnail' in args:
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=red:s=64x64',
                    '-frames:v', '1', str(work / 'source.jpg')], check=True)
'''


def tool_data_file(folder, name):
    """The file `helper.tool(name)` picks up directly in tools_dir ('<name>.exe' on Windows,
    '<name>' elsewhere). For fakes that are only hashed or reported, never launched."""
    return Path(folder) / (name + '.exe' if ON_WINDOWS else name)


def fake_tool_file(folder, name='yt-dlp'):
    """Where make_launchable_tool puts the *launchable* fake for `name`."""
    return Path(folder) / (name + '.bat' if ON_WINDOWS else name)


def make_launchable_tool(folder, body, name='yt-dlp'):
    """Write `body` (python code, no shebang) as a tool the helper can launch.

    POSIX: a shebang script named `<name>` (helper.tool() finds it in tools_dir). Windows:
    `<name>.py` plus a `<name>.bat` shim inside the tools folder — helper.tool() accepts the
    .bat form there, and CreateProcess runs batch files through cmd.exe, which passes the exit
    code of the interpreter on.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if ON_WINDOWS:
        (folder / (name + '.py')).write_text(body, encoding='utf-8')
        shim = ('@echo off\r\n@"' + sys.executable + '" "%~dp0' + name + '.py" %*\r\n'
                '@exit /b %ERRORLEVEL%\r\n')
        fake_tool_file(folder, name).write_text(shim, encoding='utf-8')
    else:
        script = folder / name
        script.write_text('#!' + sys.executable + '\n' + body, encoding='utf-8')
        script.chmod(script.stat().st_mode | stat.S_IEXEC)


def make_tools(folder, mode='ok'):
    folder = Path(folder)
    state = folder.parent / 'fake-state'
    state.mkdir(exist_ok=True)
    (state / 'mode').write_text(mode)
    os.environ['FAKE_STATE'] = str(state)
    make_launchable_tool(folder, FAKE_YTDLP_CODE)
    # helper.tool() no longer falls back to PATH (Phase 2 fail-closed), so the real
    # ffmpeg/ffprobe the pipeline stages call must live in the tools folder too.
    # A copy, never a hardlink: some suites overwrite the folder's ffmpeg.exe in place
    # with stand-in bytes, and a link would corrupt the shared binary for every suite.
    media_tools_on_path()
    for tool_name in ('ffmpeg', 'ffprobe'):
        found = shutil.which(tool_name)
        dest = folder / (tool_name + '.exe' if ON_WINDOWS else tool_name)
        if found and not dest.exists():
            shutil.copy2(found, dest)
    return state


def set_mode(state, mode):
    (Path(state) / 'mode').write_text(mode)


def calls(state):
    import json
    path = Path(state) / 'calls.log'
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def ffprobe_json(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                          'stream=codec_name,sample_rate:format=duration:format_tags',
                          '-of', 'json', str(path)], capture_output=True, text=True, check=True).stdout
    import json
    return json.loads(out)


def sha(data):
    """SHA-256 hexdigest of bytes (single implementation for all suites)."""
    return hashlib.sha256(data).hexdigest()


def load_script(name):
    """Load scripts/<name>.py as a module (evidence harnesses under test)."""
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def media_tools_on_path():
    """Make ffmpeg/ffprobe reachable for pipeline tests without a manual PATH edit.

    Order: PATH, then `BMD_TEST_TOOLS`, then the installed product's `tools` folder on
    Windows. When none exists the dependent tests skip; availability is never faked.
    """
    if shutil.which('ffmpeg') and shutil.which('ffprobe'):
        return
    folders = [os.environ.get('BMD_TEST_TOOLS')] if os.environ.get('BMD_TEST_TOOLS') else []
    if os.name == 'nt' and os.environ.get('LOCALAPPDATA'):
        folders.append(str(Path(os.environ['LOCALAPPDATA']) / 'BraveMusicDownloader' / 'app' / 'tools'))
    exe = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    for folder in folders:
        if (Path(folder) / exe).is_file():
            os.environ['PATH'] = folder + os.pathsep + os.environ.get('PATH', '')
            return


def strict_mode():
    """BMD_TEST_STRICT=1: environment guards fail instead of skipping (set in CI)."""
    return os.environ.get('BMD_TEST_STRICT') == '1'


def tmpdir():
    return Path(tempfile.mkdtemp(prefix='bmd-test-'))


_ABSENT = object()


def annotation_record(by_id, track_id, annotator='ann-A', bpm=128.0, tonic='C', mode='major',
                      status='completed', store=_ABSENT, guideline_version=_ABSENT,
                      annotated_at='2026-12-10T00:00:00Z', require_entry=False,
                      bpm_over=None, **over):
    """One synthetic annotation record for the stage8/9/10 suites (tooling fixtures
    only, never human annotations). The per-stage wrappers preserve each suite's
    exact historical shape: Stage 8 has no store/guideline keys and a status
    parameter; Stage 9 requires the entry and routes **kwargs into rec['bpm'];
    Stage 10 adds guideline_version and top-level overrides. `store` and
    `guideline_version` are omitted entirely when left at the _ABSENT sentinel."""
    entry = by_id[track_id] if require_entry else by_id.get(track_id, {'sha256': '0' * 64, 'partition': 'dev'})
    bpm_record = {'primary_bpm': bpm, 'alternative_bpm': None}
    if store is not _ABSENT:
        bpm_record['store_convention_bpm'] = store
    bpm_record.update({'alternative_relation': None, 'stability': 'stable', 'tempo_changes': False,
                       'confidence': 4, 'ambiguity_flag': False})
    rec = {
        'schema_version': 'stage8-annotation-v1', 'track_id': track_id,
        'audio_sha256': entry['sha256'], 'annotator_id': annotator,
        'session_id': annotator + '-s1', 'annotated_at': annotated_at,
        'original_partition': entry['partition'],
        'prior_knowledge': {'knew_track': False, 'saw_reference_labels': False,
                            'saw_detector_predictions': False},
        'listening_completed': True, 'status': status,
        'bpm': bpm_record,
        'key': {'tonic': tonic, 'mode': mode, 'alternative': None, 'genuinely_ambiguous': False,
                'modulating': False, 'stability': 'stable', 'confidence': 4},
        'flags': [],
    }
    if guideline_version is not _ABSENT:
        rec['guideline_version'] = guideline_version
    if bpm_over:
        rec['bpm'].update(bpm_over)
    rec.update(over)
    return rec


@contextlib.contextmanager
def managed_tmpdir():
    """tmpdir() with guaranteed cleanup; prefer where a suite does not need the
    folder to outlive the test body."""
    with tempfile.TemporaryDirectory(prefix='bmd-test-') as folder:
        yield Path(folder)
