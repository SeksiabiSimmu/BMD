"""Brave Music Downloader 3.1.0: audio queue and processing engine (WAV / FLAC / MP3).

Runs inside the native-messaging host (stdlib only). There is no network server.
Use only with content you are authorized to save.

Reliability model
  * Downloads live in a per-job cache folder, so a crash, cancel-and-retry or
    power loss resumes (yt-dlp --continue) or replays the encode stage from the
    saved source instead of downloading again.
  * The output file is written to a hidden temp name, validated with ffprobe,
    flushed, then committed to its final name atomically and without overwriting.
  * Transient failures retry with back-off; permanent ones (private video,
    missing tool, full disk) fail immediately with a clear message.
"""
import json
import logging
import logging.handlers
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import urllib.error
import urllib.request

import bmdfs
import paths
from audio_core import (analyse_segments, audio_filters, camelot_key, decode_segments,
                         encode_command, probe_source, DECODE_RATE, DECODE_SECONDS, _metadata_args,
                         metadata_from_info, format_spec, SUPPORTED_FORMATS, embed_wav_metadata)  # noqa: F401  (native_host reads core.SUPPORTED_FORMATS)
from music_metadata import fetch_cover, match_track
from store import JOB_ID, Store

# Binary stdout cap for decode windows: a full decode_mono stretch is
# DECODE_SECONDS of 8 kHz f32le mono. (Phase 20 find: the previous fixed
# 1,600,000-byte cap assumed 50 s and tail-truncated 120 s decodes to their
# last 50 s, silently analysing the file tail instead of the opening stretch.)
_BINARY_TAIL_BYTES = DECODE_SECONDS * DECODE_RATE * 4

VERSION = '3.1.0'
OUTPUT = paths.OUTPUT
JOB_CACHE = paths.JOB_CACHE
MB_CACHE = paths.MB_CACHE
TOOLS_DIR = paths.TOOLS_DIR
MANIFEST_PATH = paths.MANIFEST_PATH

VIDEO_ID = re.compile(r'^[a-zA-Z0-9_-]{11}$')
PLAYLIST_ID = re.compile(r'^[a-zA-Z0-9_-]{8,128}$')
PERCENT = re.compile(r'\[download\]\s+(\d+(?:\.\d+)?)%')
LOUDNESS = re.compile(r'\{\s*"input_i"\s*:\s*".*?\}', re.DOTALL)
# Matches the finished files the app writes: legacy "Artist - Title [videoId].<ext>" and
# current clean names "Artist - Title.<ext>" / "Artist - Title (2).<ext>". The id group is
# legacy-only; clean names recover the id from the embedded Source comment (source_video_id).
AUDIO_NAME = re.compile(r'^.+?(?: \[([A-Za-z0-9_-]{11})\])?(?: \(\d+\))?\.(wav|flac|mp3)$', re.IGNORECASE)
MAX_ITEMS = 200
MAX_ATTEMPTS = 3
RETRY_DELAYS = (5, 15)          # seconds before attempt 2 and 3
PROGRESS_INTERVAL = 1.0         # at most 1 stored progress update per second (UI polls at 2s+); state changes are never throttled
_clock = time.monotonic
MIN_FREE_BYTES = 400 * 1024 * 1024
ERROR_CACHE_DAYS = 7
STALE_TEMP_SECONDS = 3600
PERMANENT_HINTS = (
    'video unavailable', 'private video', 'this video is not available', 'members-only',
    'sign in to confirm', 'age-restricted', 'copyright', 'has been removed', 'no longer available',
    'unsupported url', 'not enough disk space', 'is not a valid url', 'not found. reinstall',
    'http error 404',   # Phase 3: a 404 from the watch page is gone for good; fail fast
)

LOG = logging.getLogger('bmd')
LOG.addHandler(logging.NullHandler())
LOG_FILE = paths.LOG_FILE
STORE = None
ACTIVE = {}
ACTIVE_LOCK = threading.Lock()
# Per-job cancel signals (Stage 4): dispatch sets the event the moment a cancel
# lands, so the hot subprocess loops can poll memory instead of re-reading and
# re-parsing the job row from SQLite every iteration. Guarded by ACTIVE_LOCK.
# The database stays the authority: events are process-local, registered at
# process_job entry, and stage boundaries still check_canceled() against it.
CANCEL_EVENTS = {}
# Last hot-loop timestamp per job (monotonic), stamped by check_canceled_fast.
# The watchdog (Stage C) kills only a subprocess whose job has gone silent
# longer than any legitimate subprocess timeout (max 1200 s, encode).
HEARTBEATS = {}
_WATCHDOG_WARNED = {'job': None, 'at': 0.0}
WATCHDOG_STALE_SECONDS = 1250
WORKER_STATE = {'current': None}
WORKER_STOP = threading.Event()
WAKE = threading.Event()


class Canceled(Exception):
    pass


class PermanentError(RuntimeError):
    """A failure that retrying cannot fix."""


class MissingTool(PermanentError):
    pass


def configure(output=None, job_cache=None, mb_cache=None, tools_dir=None, manifest=None,
              allow_shims=False):
    """Redirect locations (tests, VMs). Call before the worker starts. allow_shims enables
    .bat fake tools in TOOLS_DIR and is for the test harness only (default off)."""
    global OUTPUT, JOB_CACHE, MB_CACHE, TOOLS_DIR, MANIFEST_PATH, ALLOW_TOOL_SHIMS
    OUTPUT = Path(output) if output else OUTPUT
    JOB_CACHE = Path(job_cache) if job_cache else JOB_CACHE
    MB_CACHE = Path(mb_cache) if mb_cache else MB_CACHE
    TOOLS_DIR = Path(tools_dir) if tools_dir else TOOLS_DIR
    MANIFEST_PATH = Path(manifest) if manifest else MANIFEST_PATH
    ALLOW_TOOL_SHIMS = bool(allow_shims)
    _SYSTEM_TOOL_WARNED.clear()
    _TOOL_HASH_CACHE.clear()


def setup_logging(folder=None):
    """Rotating log (3 x 512 KB) so problems can be diagnosed from a file. Safe to call twice."""
    global LOG_FILE
    folder = Path(folder) if folder else paths.LOG_DIR
    folder.mkdir(parents=True, exist_ok=True)
    LOG_FILE = folder / 'helper.log'
    for handler in list(LOG.handlers):
        if getattr(handler, '_bmd_file', False):
            LOG.removeHandler(handler)
            handler.close()
    handler = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=512 * 1024, backupCount=3, encoding='utf-8')
    handler._bmd_file = True
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    LOG.propagate = False
    return LOG_FILE


def open_store(path=None):
    global STORE
    paths.ensure_dirs() if path is None else None
    STORE = Store(path or paths.QUEUE_DB)
    return STORE


# ---------------------------------------------------------------- URLs ----
def valid_parts(raw):
    try:
        if not isinstance(raw, str) or not 0 < len(raw) <= 2048:
            return None
        p = urlsplit(raw)
        if p.scheme != 'https' or p.port not in (None, 443) or p.username or p.password:
            return None
        # A #fragment (a timestamp anchor, for example) is dropped: the canonical URL below is
        # built from the validated video id alone, never from the pasted text.
        if p.hostname not in {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'}:
            return None
        return p
    except (ValueError, TypeError):
        return None


def canonical_video(raw):
    p = valid_parts(raw)
    if not p:
        return None
    if p.hostname == 'youtu.be':
        vid = p.path.strip('/')
    elif p.path == '/watch':
        vid = parse_qs(p.query).get('v', [''])[0]
    elif re.fullmatch(r'/shorts/[A-Za-z0-9_-]{11}/?', p.path):
        vid = p.path.split('/')[2]
    else:
        return None
    return f'https://www.youtube.com/watch?v={vid}' if VIDEO_ID.fullmatch(vid) else None


def canonical_playlist(raw):
    p = valid_parts(raw)
    if not p or p.path not in ('/playlist', '/watch'):
        return None
    playlist_id = parse_qs(p.query).get('list', [''])[0]
    if not PLAYLIST_ID.fullmatch(playlist_id):
        return None
    return 'https://www.youtube.com/playlist?list=' + playlist_id


def safe_part(value, maxlen=76):
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', str(value or '')).strip(' .')
    value = re.sub(r'\s+', ' ', value)
    # Truncate by UTF-16 code units (Phase 3): Windows path limits count units, and an
    # astral character is two - char-count truncation could still overflow MAX_PATH.
    units, kept = 0, []
    for char in value:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > maxlen:
            break
        kept.append(char)
        units += width
    value = ''.join(kept).rstrip(' .') or 'Untitled'
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    return '_' + value if value.split('.')[0].strip().upper() in reserved else value


def clean_title(title, video_id):
    """Title for the user-facing filename: drop a trailing bracketed source identifier.

    Older builds appended `` [video_id]`` to every filename, and a source title may itself
    end with one. Only a positively identified identifier is removed: this video's own id,
    or an 11-character token mixing digits with letters (the YouTube id shape). Legitimate
    bracketed text ("[Official Video]", "[ExtendedMix]", "[Remix]") is preserved verbatim.
    The id stays in the job/library records; only the filename loses it.
    """
    text = str(title or '')
    match = re.search(r'\s*\[\s*([A-Za-z0-9_-]{11})\s*\]\s*$', text)
    if match and (match.group(1) == video_id or
                  (any(c.isdigit() for c in match.group(1)) and any(c.isalpha() for c in match.group(1)))):
        text = text[:match.start()].rstrip()
    return text or 'Untitled'


def unique_destination(outdir, filename):
    """First free variant of filename in outdir ('name.ext', 'name (2).ext', ...).

    Never overwrites: two different videos that share a clean title keep both files.
    """
    stem, dot, ext = filename.rpartition('.')
    candidate = outdir / filename
    counter = 1
    while candidate.exists():
        counter += 1
        candidate = outdir / (f'{stem} ({counter}).{ext}' if dot else f'{filename} ({counter})')
    return candidate


# --------------------------------------------------------------- tools ----
def exe_name(name):
    return name + '.exe' if os.name == 'nt' else name


_SYSTEM_TOOL_WARNED = set()
_TOOL_HASH_CACHE = {}


def _verify_recorded_hash(name, resolved):
    """Fail closed on a tampered app-managed tool (Phase 3): when the install manifest
    records a per-file hash for this path, the bytes must match before execution.
    Cached by (path, size, mtime) so repeat jobs do not re-hash ffmpeg every time;
    a tampered file changes size or mtime and is re-verified. No record (dev/test
    installs, legacy manifests) keeps the existence-only behavior."""
    summary = manifest_summary()
    if not summary['present']:
        return
    recorded = {}
    for comp in summary['components'].values():
        if isinstance(comp.get('file_sha256'), dict):
            recorded.update(comp['file_sha256'])
    try:
        rel = Path(resolved).relative_to(Path(TOOLS_DIR).parent).as_posix()
    except ValueError:
        return
    expected = recorded.get(rel)
    if not expected:
        return
    try:
        stat = Path(resolved).stat()
    except OSError:
        raise MissingTool(f'{name} failed its integrity check (stat failed). '
                          'Reinstall Brave Music Downloader (setup repairs missing tools).') from None
    # Cache key includes the expected hash and a timestamp: a same-size patch with a
    # restored mtime is re-verified once the entry ages past 30 s (review L1). The
    # residual window is a same-user tamperer racing the hash-then-exec gap - accepted.
    key = (str(resolved), stat.st_size, stat.st_mtime_ns, expected)
    cached_at = _TOOL_HASH_CACHE.get(key)
    if cached_at is not None and time.monotonic() - cached_at < 30:
        return
    if file_sha256(resolved) != expected:
        LOG.error('Tool %s failed its recorded integrity check; refusing to run it', name)
        raise MissingTool(f'{name} failed its integrity check (hash mismatch). '
                          'Reinstall Brave Music Downloader (setup repairs missing tools).')
    _TOOL_HASH_CACHE[key] = time.monotonic()
# Test doubles only: suites install .bat shims as fake tools. Production never sets
# this, so a stray .bat in TOOLS_DIR is ignored rather than executed via cmd.exe.
ALLOW_TOOL_SHIMS = False


def _recorded_system_path(name, recorded):
    """The manifest-recorded --reuse-system path for `name`, shape-validated, or None.
    Absolute local `<name>.exe` only: relative, UNC, wrong-basename or script paths in a
    tampered manifest resolve to nothing (MissingTool), never to execution."""
    if recorded.get('source') != 'system':
        return None
    raw = str(recorded.get('path') or '')
    candidate = Path(raw)
    if not candidate.is_absolute() or raw.startswith('\\\\'):
        return None
    if candidate.name.lower() != exe_name(name).lower():
        return None
    if os.name == 'nt' and candidate.suffix.lower() != '.exe':
        return None
    return candidate if candidate.is_file() else None


def tool(name):
    """Resolve a pinned tool fail-closed (Phase 2): the app-managed copy in TOOLS_DIR,
    or the exact system path the installer recorded for an explicit --reuse-system
    install. Never a bare PATH lookup: a missing pinned binary is a repairable error,
    not a silent downgrade to whatever PATH resolves."""
    candidates = [TOOLS_DIR / exe_name(name)]
    if os.name == 'nt' and ALLOW_TOOL_SHIMS:
        candidates.append(TOOLS_DIR / (name + '.bat'))
    for candidate in candidates:
        if candidate.is_file():
            _verify_recorded_hash(name, candidate)
            return str(candidate)
    recorded_path = _recorded_system_path(name, manifest_summary()['components'].get(name, {}))
    if recorded_path is not None:
        if name not in _SYSTEM_TOOL_WARNED:
            _SYSTEM_TOOL_WARNED.add(name)
            LOG.warning('%s is not app-managed: using the system binary recorded at install time (%s)',
                        name, recorded_path)
        return str(recorded_path)
    raise MissingTool(f'{name} not found. Reinstall Brave Music Downloader (setup repairs missing tools).')


def tool_env():
    # Scrub PYTHON* inheritance (Phase 3): a stray PYTHONPATH/PYTHONHOME in the browser's
    # environment must not shadow modules inside the embedded python or the tools.
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith('PYTHON')}
    env['PATH'] = str(TOOLS_DIR) + os.pathsep + env.get('PATH', '')
    env['PYTHONUTF8'] = '1'
    return env


def _flags():
    return subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0


# ------------------------------------------------------------- library ----
def _looks_like_audio(path):
    """Container magic check (Phase 3): a truncated/garbage file that merely shares a
    library path must not be accepted as the completed download."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(12)
    except OSError:
        return False
    suffix = path.suffix.lower()
    if suffix == '.wav':
        return head[:4] == b'RIFF' and head[8:12] == b'WAVE'
    if suffix == '.flac':
        return head[:4] == b'fLaC'
    if suffix == '.mp3':
        return head[:3] == b'ID3' or (len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    return len(head) >= 4


def find_existing(video_id):
    path = STORE.library_get(video_id)
    if path:
        p = Path(path)
        try:
            if p.is_file() and p.stat().st_size > 44:
                return p
        except OSError:
            pass
        STORE.library_forget(video_id)
    return None


LIBRARY_BATCH = 1000


def source_video_id(path):
    """Video id from the embedded ``Source: <url>`` comment BMD writes into every file.

    Clean filenames carry no id, so the library scan recovers it from the tags instead:
    the WAV/MP3 ID3 comment (UTF-16) or the FLAC Vorbis comment (UTF-8) — and, for WAV,
    FFmpeg's RIFF INFO comment. Bounded read; None when no source comment is present.
    """
    try:
        with open(path, 'rb') as fh:
            head = fh.read(1 << 18)
    except OSError:
        return None
    # Anchored to BMD's own "Source: <url>" comment (written into every format), so a
    # third-party file that merely mentions a watch URL in lyrics/a comment is not claimed.
    for decoded in (head.decode('utf-8', 'ignore'), head.decode('utf-16-le', 'ignore')):
        match = re.search(r'Source: https?://(www\.|music\.)?youtube\.com/watch\?v=([A-Za-z0-9_-]{11})', decoded)
        if match:
            return match.group(2)
    return None


def reconcile_library():
    """Index audio files already in the save folder and forget ones that were removed.

    Writes are batched (one transaction per LIBRARY_BATCH files, unchanged rows are not rewritten) and
    only video ids are kept in memory. Also deletes this app's own stale `.processing-*` temp files (and
    only those) left behind by a crash.
    """
    summary = {'indexed': 0, 'forgotten': 0, 'stale_temp_removed': 0, 'tracks_indexed': 0, 'tracks_forgotten': 0}
    if not OUTPUT.is_dir():
        return summary
    # Snapshot dedup paths BEFORE the scan upserts: the tracks-sync below uses
    # library-row-vs-scanned-path to tell deliberate removals (same path) from
    # crash-displaced files (path changed under the same video id).
    _library_paths_before = {}
    _page_after = ''
    while True:
        _rows = STORE.library_page(_page_after, limit=2000)
        if not _rows:
            break
        for _vid, _path in _rows:
            _library_paths_before[_vid] = _path
        _page_after = _rows[-1][0]
        if len(_rows) < 2000:
            break
    seen, batch = set(), []
    seen_files, seen_paths = [], set()
    now = time.time()
    for current, dirs, files in os.walk(OUTPUT, followlinks=False):
        dirs[:] = [d for d in dirs if not bmdfs.is_link(os.path.join(current, d))]
        for name in files:
            full = Path(current) / name
            if name.startswith('.processing-'):
                try:
                    if now - full.stat().st_mtime > STALE_TEMP_SECONDS:
                        bmdfs.safe_unlink(full, OUTPUT)
                        summary['stale_temp_removed'] += 1
                except OSError:
                    pass
                continue
            if name.endswith('.wav.id3tmp'):
                # Interrupted WAV metadata embeds (crash/power loss) leave these beside the
                # temp output; sweep stale ones like the .processing- temps above.
                try:
                    if now - full.stat().st_mtime > STALE_TEMP_SECONDS:
                        bmdfs.safe_unlink(full, OUTPUT)
                        summary['stale_temp_removed'] += 1
                except OSError:
                    pass
                continue
            match = AUDIO_NAME.match(name)
            if match:
                try:
                    stat = full.stat()
                    size = stat.st_size
                except OSError:
                    continue
                if size > 44:
                    vid = match.group(1) or source_video_id(full)
                    if not vid:
                        continue          # not one of ours (no embedded source), leave it unindexed
                    seen.add(vid)
                    seen_paths.add(str(full))
                    seen_files.append((vid, str(full), size, stat.st_mtime, full.suffix.lower().lstrip('.')))
                    batch.append((vid, str(full), size, now))
                    if len(batch) >= LIBRARY_BATCH:
                        summary['indexed'] += STORE.library_upsert_many(batch)
                        batch.clear()
    if batch:
        summary['indexed'] += STORE.library_upsert_many(batch)
    # An indexed id that the scan just saw points at a file that exists; only the others need a check.
    after = ''
    while True:
        rows = STORE.library_page(after)
        if not rows:
            break
        gone = [vid for vid, stored in rows if vid not in seen and not os.path.isfile(stored)]
        if gone:
            STORE.library_forget_many(gone)
            summary['forgotten'] += len(gone)
        after = rows[-1][0]
    # BMD 3.0 tracks index: insert minimal rows for indexed files that have none
    # (tag-rich rows written at commit time are preserved untouched), and forget
    # rows whose files vanished. Never deletes files.
    existing_tracks = STORE.track_paths()
    # A file whose video_id is in the dedup index but has no tracks row was
    # deliberately removed from the library (library.remove keeps the dedup
    # row) — do not resurrect it tag-stripped. DB-loss rebuild has no library
    # rows either, so it still re-indexes everything.
    inserts = [{'video_id': vid, 'path': path, 'size': size, 'title': Path(path).stem,
                'format': ext or None, 'file_mtime': mtime}
               for vid, path, size, mtime, ext in seen_files
               if path not in existing_tracks and _library_paths_before.get(vid) != path]
    if inserts:
        STORE.tracks_put_many(inserts)
        summary['tracks_indexed'] = len(inserts)
    gone_paths = [p for p in existing_tracks if p not in seen_paths and not os.path.isfile(p)]
    if gone_paths:
        STORE.tracks_forget_paths(gone_paths)
        summary['tracks_forgotten'] = len(gone_paths)
    return summary


# ------------------------------------------------- player caches (3.0) ----
def _media_cache_dir(name):
    folder = JOB_CACHE.parent / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _cache_key(track):
    return f"{track['id']}-{track['size']}-{int(track.get('file_mtime') or 0)}"


def _iter_pcm16_samples(path, deadline_seconds=300):
    """Yield int16 mono samples at 8 kHz from ffmpeg stdout (streaming, bounded memory).

    Reads are timed via a reader thread + queue: a bare proc.stdout.read()
    would block forever on a stalled ffmpeg. Deadline expiry kills the
    process and raises TimeoutError instead of wedging the caller."""
    import array
    proc = subprocess.Popen([tool('ffmpeg'), '-v', 'error', '-nostdin', '-i', str(path),
                             '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '8000',
                             '-f', 's16le', '-'],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=_flags(), env=tool_env())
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
    rc = None
    timed_out = False
    completed = False
    try:
        while True:
            timeout = None if deadline is None else max(0.0, deadline - time.monotonic())
            try:
                chunk = chunks.get(timeout=timeout)
            except queue.Empty:
                timed_out = True
                raise TimeoutError('ffmpeg decode exceeded its time budget') from None
            if chunk is None:
                completed = True
                break
            samples = array.array('h')
            samples.frombytes(chunk[:len(chunk) - (len(chunk) % 2)])
            if sys.byteorder == 'big':
                samples.byteswap()
            yield from samples
    finally:
        # Kill first (a stalled process must not delay cleanup by a wait
        # timeout), and only report a decode failure on the completed path:
        # an abandoned generator (GeneratorExit) or a consumer exception in
        # flight must propagate as itself, not as 'ffmpeg decode failed'.
        stop.set()
        if proc.poll() is None:
            proc.kill()
            try:
                rc = proc.wait(timeout=5)
            except Exception:
                rc = -1
        else:
            try:
                rc = proc.wait(timeout=10)
            except Exception:
                rc = -1
        if proc.stdout:
            proc.stdout.close()
        if completed and rc and not timed_out:
            raise RuntimeError('ffmpeg decode failed')


PEAK_BUCKETS = 240


def compute_peaks(track, buckets=PEAK_BUCKETS):
    """Waveform peaks for a tracks row, cached on disk by (id, size, mtime):
    an unchanged file is never re-decoded. Returns {peaks:[0..1], duration_sec}.
    Raises ValueError for an unusable/missing file or missing ffmpeg."""
    if not re.fullmatch(r'[0-9a-f]{32}', str(track.get('id') or '')):
        raise ValueError('Invalid track ID')
    path = Path(track['path'])
    if not path.is_file() or bmdfs.is_link(str(path)) or not bmdfs.is_within(path, OUTPUT):
        raise ValueError('Track file is unavailable')
    cache = _media_cache_dir('waveforms') / (_cache_key(track) + '.json')
    if cache.is_file():
        try:
            cached = json.loads(cache.read_text(encoding='utf-8'))
            if isinstance(cached.get('peaks'), list) and cached['peaks']:
                return cached
        except (OSError, ValueError):
            pass
    peaks = [0.0] * buckets
    total = 0
    # Duration first (for the bucket width); fall back to the indexed duration.
    duration = track.get('duration_sec')
    for sample in _iter_pcm16_samples(path):
        if duration:
            index = int(total / (duration * 8000) * buckets) if duration > 0 else 0
        else:
            index = total * 8000 // max(1, total)  # placeholder replaced below once total known
        if duration:
            if index >= buckets:
                index = buckets - 1
            value = abs(sample) / 32768.0
            if value > peaks[index]:
                peaks[index] = round(value, 4)
        total += 1
    if not duration:
        # No indexed duration: re-bucket is impossible in one pass without storing
        # samples, so fall back to sequential buckets by count (8000 samples/sec
        # gives the bucket width from the decoded length we just measured).
        duration = total / 8000.0
        peaks = [0.0] * buckets
        # Second cheap pass only when the first produced nothing usable is avoided:
        # sequential-fill happened implicitly? No samples were retained, so decode
        # again with the now-known duration (bounded, cached afterwards forever).
        if total:
            span = max(1, total // buckets)
            index = 0
            for pos, sample in enumerate(_iter_pcm16_samples(path)):
                index = min(buckets - 1, pos // span)
                value = abs(sample) / 32768.0
                if value > peaks[index]:
                    peaks[index] = round(value, 4)
    result = {'peaks': peaks, 'duration_sec': duration}
    try:
        bmdfs.write_json_atomic(cache, result)
    except OSError:
        pass   # cache is an optimisation; the peaks are still returned
    return result


def extract_artwork(track):
    """Embedded-cover JPEG bytes for a tracks row, cached by (id, size, mtime).
    Returns None when the file has no usable embedded picture (best-effort)."""
    if not re.fullmatch(r'[0-9a-f]{32}', str(track.get('id') or '')):
        return None
    path = Path(track['path'])
    if not path.is_file() or bmdfs.is_link(str(path)) or not bmdfs.is_within(path, OUTPUT):
        return None
    cache = _media_cache_dir('artwork') / (_cache_key(track) + '.jpg')
    if cache.is_file() and 100 < cache.stat().st_size <= 6_000_000:
        return cache.read_bytes()
    import tempfile
    fd, tmp_name = tempfile.mkstemp(prefix='.artwork-', suffix='.jpg', dir=str(cache.parent))
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        run = subprocess.run([tool('ffmpeg'), '-v', 'error', '-nostdin', '-y', '-i', str(path),
                              '-map', '0:v:0', '-frames:v', '1', '-q:v', '3', str(tmp)],
                             capture_output=True, timeout=30, creationflags=_flags(), env=tool_env())
        if run.returncode or not tmp.is_file() or tmp.stat().st_size <= 100:
            return None
        tmp.replace(cache)
        return cache.read_bytes()
    except (OSError, subprocess.TimeoutExpired, MissingTool):
        tmp.unlink(missing_ok=True)
        return None


# --------------------------------------------------------------- cache ----
def job_cache_dir(job_id):
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise ValueError('Invalid job ID')
    return JOB_CACHE / job_id


def purge_cache(job_id):
    try:
        return bmdfs.safe_rmtree(job_cache_dir(job_id), JOB_CACHE)
    except (OSError, ValueError, bmdfs.BoundaryError):
        return 0


def sweep_cache(now=None):
    """Remove cache for finished/unknown jobs and week-old failed jobs.

    Unknown folders (no DB row) also need a day's grace by mtime: after a DB
    restore every cache looks unknown, and deleting fresh caches would destroy
    resumable downloads (Stage C age-grace)."""
    now = now or time.time()
    removed = []
    if not JOB_CACHE.is_dir():
        return removed
    candidates = [p for p in JOB_CACHE.iterdir() if JOB_ID.fullmatch(p.name)]
    states = STORE.states([p.name for p in candidates])
    for folder in candidates:
        state = states.get(folder.name)
        if state is None:
            try:
                drop = now - folder.stat().st_mtime > 86400
            except OSError:
                drop = False
        else:
            drop = (state[0] == 'done'
                    or (state[0] in ('error', 'canceled') and now - state[1] > ERROR_CACHE_DAYS * 86400))
        if drop and WORKER_STATE['current'] != folder.name:
            if purge_cache(folder.name):
                removed.append(folder.name)
    return removed


def sweep_stale_temps(now=None):
    """Remove crashed runs' .processing-*/.wav.id3tmp leftovers from OUTPUT.

    Decoupled from reconcile_library (Stage C): runs on every maintenance pass
    even when the full walk is throttled, and never touches the current job's
    in-flight temp output. Age guard unchanged (>1 h)."""
    removed = 0
    if not OUTPUT.is_dir():
        return removed
    now = now or time.time()
    current = WORKER_STATE.get('current')
    for folder, dirs, files in os.walk(OUTPUT, followlinks=False):
        dirs[:] = [d for d in dirs if not bmdfs.is_link(os.path.join(folder, d))]
        for name in files:
            if not (name.startswith('.processing-') or name.endswith('.wav.id3tmp')):
                continue
            if name.startswith('.processing-') and name[len('.processing-'):].split('.')[0] == current:
                continue
            full = Path(folder) / name
            try:
                if now - full.stat().st_mtime > STALE_TEMP_SECONDS:
                    bmdfs.safe_unlink(full, OUTPUT)
                    removed += 1
            except OSError:
                pass
    return removed


# Helper starts follow every service-worker restart, so a full library walk per
# start is repeated work: downloads already maintain the index incrementally
# (library_put at commit), and the walk chiefly re-indexes files copied in
# externally. Throttle it to once an hour (documented trade-off: an externally
# added file can surface up to an hour later; the commit-time duplicate check
# is unaffected). The timestamp sits beside the queue DB, which is also where
# tests point the store, so suites never touch the real data directory.
RECONCILE_MIN_INTERVAL = 3600


def sweep_mb_cache(now=None):
    """Remove MusicBrainz cache entries older than their 30-day reuse window
    (they were previously only overwritten on same-key reuse, never swept)."""
    removed = 0
    if not MB_CACHE.is_dir():
        return removed
    now = now or time.time()
    for path in MB_CACHE.glob('*.json'):
        try:
            if now - path.stat().st_mtime > 30 * 86400 and bmdfs.safe_unlink(path, MB_CACHE):
                removed += 1
        except OSError:
            pass
    return removed


def sweep_atomic_temps(now=None):
    """Remove orphaned atomic-write temp files (.<name>.<rand>.tmp) older than a
    day from the directories bmdfs.write_json_atomic writes into (queue DB dir
    and the MusicBrainz cache). Crash leftovers only; live writers finish in
    milliseconds and reuse unique mkstemp names."""
    removed = 0
    now = now or time.time()
    folders = {MB_CACHE}
    if STORE is not None and getattr(STORE, 'path', None):
        folders.add(Path(STORE.path).parent)
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.glob('.*.tmp'):
            try:
                if now - path.stat().st_mtime > 86400 and bmdfs.safe_unlink(path, folder):
                    removed += 1
            except OSError:
                pass
    return removed


def shutdown_store():
    """Passive WAL checkpoint at host shutdown (Stage E). No close(): the worker
    may still flush its final state during exit, and process death closes the
    WAL cleanly on next open either way."""
    if STORE is None:
        return
    try:
        STORE.checkpoint()
    except Exception:  # sqlite3.Error and friends: shutdown must not hang on it
        LOG.exception('WAL checkpoint at shutdown failed')


def startup_maintenance():
    result = {}
    try:
        result['stale_temps_removed'] = sweep_stale_temps()
        result['mb_cache_removed'] = sweep_mb_cache()
        result['atomic_temps_removed'] = sweep_atomic_temps()
        state_path = Path(STORE.path).with_name('reconcile-state.json') if STORE is not None else None
        state = bmdfs.read_json(state_path, {}) if state_path else {}
        last = state.get('finished_at') if isinstance(state, dict) else None
        if isinstance(last, (int, float)) and time.time() - last < RECONCILE_MIN_INTERVAL:
            result['library'] = {'indexed': 0, 'forgotten': 0, 'stale_temp_removed': 0, 'throttled': True}
        else:
            result['library'] = reconcile_library()
            if state_path is not None:
                bmdfs.write_json_atomic(state_path, {'finished_at': time.time()})
        result['cache_removed'] = len(sweep_cache())
        LOG.info('Startup maintenance: %s', result)
    except Exception:  # maintenance must never stop the host
        LOG.exception('Startup maintenance failed')
    return result


def maintenance_loop():
    """Hourly in-process maintenance (Stage C): startup_maintenance includes the
    throttled reconcile and the always-on cache/temp sweeps, so a helper that
    stays up for days still enforces cache ages and temp cleanup."""
    while not WORKER_STOP.is_set():
        startup_maintenance()
        WORKER_STOP.wait(3600)


# ------------------------------------------------------------ processes ----
def check_canceled(job_id):
    job = STORE.get(job_id)
    if job is None or job['state'] == 'canceled':
        raise Canceled()


def request_cancel(job_id):
    """Signal cancellation in-memory (called by dispatch alongside STORE.cancel).
    An entry created here for a job that never reaches process_job stays in the
    map until that job next runs or is retried (bounded by the number of
    queued-then-canceled jobs; same-user local state only); process_job entry
    and clear_cancel() drop such stale signals (Phase 3)."""
    with ACTIVE_LOCK:
        CANCEL_EVENTS.setdefault(job_id, threading.Event()).set()


def check_canceled_fast(job_id):
    """Hot-loop cancel check: the in-memory event when one is registered for this
    job (the normal process_job path), otherwise the authoritative DB check.
    On the registered-event branch it also stamps the job's watchdog heartbeat:
    the stamp records that the worker thread itself is alive and looping (one
    stamp per poll), not that the subprocess produced output. Subprocess
    silence is bounded by the
    per-command timeouts in command()/streamed_download (900-1200 s), which
    sit below the watchdog threshold; the watchdog is the backstop for a wedged
    worker thread, not the primary hang protection."""
    with ACTIVE_LOCK:
        event = CANCEL_EVENTS.get(job_id)
        if event is not None:
            HEARTBEATS[job_id] = time.monotonic()
    if event is not None:
        if event.is_set():
            raise Canceled()
    else:
        check_canceled(job_id)


def watchdog_tick():
    """Kill the current job's subprocess iff its heartbeat has gone silent for
    longer than the longest legitimate subprocess timeout. Returns True when a
    process was killed. Never touches DB state: the command loop surfaces the
    kill as a failure and the normal retry path takes over."""
    current = WORKER_STATE.get('current')
    if not current:
        _WATCHDOG_WARNED.update(job=None, at=0.0)
        return False
    with ACTIVE_LOCK:
        last = HEARTBEATS.get(current)
        proc = ACTIVE.get(current)
    if last is None or time.monotonic() - last <= WATCHDOG_STALE_SECONDS:
        return False
    if proc is None:
        # No live subprocess to kill: the worker thread itself is wedged in a
        # pure-Python stage (analysis/embed stamp no heartbeat). Threads cannot be
        # killed safely, so surface it loudly once per stuck stretch (Phase 3);
        # the cure is a helper restart, which recovery then resumes from.
        if _WATCHDOG_WARNED.get('job') != current or _WATCHDOG_WARNED.get('at') != last:
            _WATCHDOG_WARNED.update(job=current, at=last)
            LOG.error('Watchdog: job %s appears stuck (silent for over %ss with no live '
                      'subprocess); restart the helper if it stays wedged', current, WATCHDOG_STALE_SECONDS)
        return False
    LOG.error('Watchdog: job %s silent for over %ss with a live subprocess; killing it', current, WATCHDOG_STALE_SECONDS)
    kill_process(proc)
    return True


def watchdog_loop():
    """Periodic watchdog (Stage C): a hung subprocess must not pin the single
    worker thread forever. Checks every minute; the kill threshold is above
    every per-command timeout, so healthy long stages never trip it."""
    while not WORKER_STOP.wait(60):
        try:
            watchdog_tick()
        except Exception:  # the watchdog must never stop the host
            LOG.exception('Watchdog tick failed')


def _taskkill_path():
    """taskkill.exe by absolute path, so PATH cannot redirect it (mirrors the
    installer's powershell_path() discipline). The literal C:\\Windows candidate is
    tried first; environment roots are only fallbacks, and only when the binary
    actually exists there - a poisoned SystemRoot cannot redirect execution."""
    candidates = []
    for root in (r'C:\Windows', os.environ.get('SystemRoot'), os.environ.get('WINDIR')):
        if root:
            candidate = Path(root) / 'System32' / 'taskkill.exe'
            if candidate not in candidates:
                candidates.append(candidate)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return str(candidates[0])


def kill_process(proc):
    if proc.poll() is None:
        try:
            if os.name == 'nt':
                subprocess.run([_taskkill_path(), '/PID', str(proc.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8)
            else:
                proc.kill()
        except (OSError, subprocess.TimeoutExpired):
            try:
                proc.kill()
            except OSError:
                pass


def start_process(job_id, args, binary=False, **kwargs):
    check_canceled(job_id)
    if binary:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 text=False, creationflags=_flags(), env=tool_env(), **kwargs)
    else:
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding='utf-8', errors='replace', bufsize=1, creationflags=_flags(),
                                env=tool_env(), **kwargs)
    with ACTIVE_LOCK:
        ACTIVE[job_id] = proc
    if STORE.get(job_id)['state'] == 'canceled':
        kill_process(proc)
    return proc


def end_process(job_id, proc):
    with ACTIVE_LOCK:
        if ACTIVE.get(job_id) is proc:
            ACTIVE.pop(job_id, None)
    if proc.stdout:
        proc.stdout.close()


def command(job_id, args, timeout=900, binary=False):
    proc = start_process(job_id, args, binary=binary)
    started = time.monotonic()
    try:
        while True:
            check_canceled_fast(job_id)
            if time.monotonic() - started > timeout:
                raise TimeoutError('Processing exceeded time limit')
            try:
                output, _ = proc.communicate(timeout=.35)
                if binary:
                    # Full decode_mono stretch (DECODE_SECONDS @ 8 kHz f32le); keep 4-byte alignment.
                    tail = output[-_BINARY_TAIL_BYTES:]
                    rem = len(tail) % 4
                    return proc.returncode, tail[rem:] if rem else tail
                return proc.returncode, output[-12000:]
            except subprocess.TimeoutExpired:
                continue
    finally:
        kill_process(proc)
        end_process(job_id, proc)


# ------------------------------------------------------------- download ----
def _rate_args(rate_limit):
    """yt-dlp argv for a validated rate limit (''/None = unlimited, no flag).
    Validation lives at the native-host boundary; this stays a pure mapping."""
    return ['--limit-rate', rate_limit] if rate_limit else []


def streamed_download(job_id, url, workdir, artwork=True, rate_limit=''):
    args = [tool('yt-dlp'), '--ignore-config', '--no-playlist', '--no-overwrites', '--continue',
            '--newline', '--progress', '--retries', '3', '--fragment-retries', '3',
            '--socket-timeout', '30', '--ffmpeg-location', str(TOOLS_DIR), '-f', 'bestaudio/best',
            '--write-info-json', '-o', str(workdir / 'source.%(ext)s')] + _rate_args(rate_limit)
    if artwork:
        args.append('--write-thumbnail')
    args += ['--', url]
    proc = start_process(job_id, args)
    lines = queue.Queue(maxsize=128)
    logs = deque(maxlen=18)

    def reader():
        try:
            for line in proc.stdout:
                try:
                    lines.put_nowait(line)
                except queue.Full:
                    pass
        finally:
            lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    started = time.monotonic()
    ended = False
    last_sent, pending = None, None
    try:
        while not ended:
            check_canceled_fast(job_id)
            if time.monotonic() - started > 1200:
                raise TimeoutError('Download timed out after 20 minutes')
            try:
                line = lines.get(timeout=.25)
            except queue.Empty:
                continue
            if line is None:
                ended = True
                continue
            line = line.strip()
            if line:
                logs.append(line)
            match = PERCENT.search(line)
            if match:
                pct = min(100, float(match.group(1)))
                pending = (round(5 + .68 * pct), f'Downloading… {pct:.1f}%')
                now = _clock()
                if last_sent is None or now - last_sent >= PROGRESS_INTERVAL:
                    STORE.update(job_id, stage='downloading', percent=pending[0], message=pending[1])
                    last_sent, pending = now, None
        proc.wait(timeout=10)
        check_canceled(job_id)
        if pending:                      # the last tick was held back by the throttle; never lose it
            STORE.update(job_id, stage='downloading', percent=pending[0], message=pending[1])
        if proc.returncode:
            raise RuntimeError('yt-dlp failed: ' + _strip_url_queries(' | '.join(logs))[-700:])
    finally:
        kill_process(proc)
        end_process(job_id, proc)


SOURCE_SKIP = ('.json', '.jpg', '.jpeg', '.png', '.webp', '.avif', '.part', '.ytdl')


def _source_files(folder):
    return [p for p in folder.iterdir() if p.is_file() and p.name.startswith('source.')
            and p.suffix.lower() not in SOURCE_SKIP]


def _unlink_in_workdir(workdir, name):
    path = workdir / name
    try:
        if path.exists() or path.is_symlink():
            bmdfs.safe_unlink(path, workdir)
    except (OSError, bmdfs.BoundaryError):
        LOG.warning('Could not remove stale cache file %s', path)


def finalize_download(workdir):
    info_path = workdir / 'source.info.json'
    if not info_path.is_file():
        raise RuntimeError('yt-dlp did not produce track metadata')
    inputs = _source_files(workdir)
    if len(inputs) > 1:
        # A format change between attempts can leave two sources; the marker names
        # the finished one. Prefer it and drop the stale sibling(s) (job-owned cache).
        marker = bmdfs.read_json(workdir / 'download.json')
        named = [p for p in inputs if isinstance(marker, dict) and p.name == Path(str(marker.get('source', ''))).name]
        if len(named) == 1:
            for stale in inputs:
                if stale != named[0]:
                    _unlink_in_workdir(workdir, stale.name)
            inputs = named
        else:
            # Ambiguous sources with no trusted marker (crash between yt-dlp writing a
            # renamed source and the marker): every retry would re-raise the same error
            # forever. Purge the job-owned cache sources and fail transiently so the
            # retry loop re-downloads cleanly instead of wedging (Phase 3).
            for stale in inputs:
                _unlink_in_workdir(workdir, stale.name)
            _unlink_in_workdir(workdir, 'download.json')
            raise RuntimeError('Ambiguous cached download sources were cleared; retrying re-downloads the track')
    if len(inputs) != 1:
        raise RuntimeError('Expected one downloaded audio source')
    source = inputs[0]
    bmdfs.write_json_atomic(workdir / 'download.json',
                            {'source': source.name, 'size': source.stat().st_size,
                             'sha256': file_sha256(source), 'info': info_path.name})
    try:
        return source, json.loads(info_path.read_text(encoding='utf-8'))
    except (ValueError, UnicodeDecodeError, RecursionError):
        # Corrupt metadata must not pin the job in a permanent-error loop: clear the
        # marker + info so the retry re-downloads fresh instead.
        _unlink_in_workdir(workdir, 'download.json')
        _unlink_in_workdir(workdir, 'source.info.json')
        raise RuntimeError('yt-dlp produced unreadable track metadata (cleared the cached download; retrying re-downloads it)')


def cached_download(workdir):
    """Return (source, info) when a previous attempt finished downloading.

    The marker's SHA-256 must match the cached bytes (Phase 3): size-only trust let
    same-size corruption replay deterministically until the 7-day sweep. A legacy
    marker without a hash is a miss (one clean re-download rebuilds it)."""
    marker = bmdfs.read_json(workdir / 'download.json')
    if not isinstance(marker, dict):
        return None, None
    # Marker names are basenames only: a tampered marker must not escape the job dir.
    source = workdir / Path(str(marker.get('source', ''))).name
    info_path = workdir / Path(str(marker.get('info', ''))).name
    expected = marker.get('sha256')
    try:
        if source.is_file() and info_path.is_file() and isinstance(expected, str) and expected \
                and source.stat().st_size == marker.get('size') \
                and file_sha256(source) == expected:
            return source, json.loads(info_path.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        pass
    return None, None


# ----------------------------------------------------------- processing ----
def trim_leading_silence(job_id, source, output):
    args = [tool('ffmpeg'), '-hide_banner', '-nostdin', '-y', '-i', str(source),
            '-map', '0:a:0', '-vn', '-map_metadata', '-1',
            '-af', audio_filters(False, None, True), '-c:a', 'pcm_f32le', '-f', 'wav', str(output)]
    rc, text = command(job_id, args, 1200)
    if rc or not output.exists() or output.stat().st_size < 44:
        raise RuntimeError('FFmpeg leading silence trim failed: ' + _strip_url_queries(text)[-650:])
    return output


def measure_loudness(job_id, source, trim_start=False):
    args = [tool('ffmpeg'), '-hide_banner', '-nostdin', '-i', str(source), '-map', '0:a:0', '-vn',
            '-af', audio_filters(True, None, trim_start) + ':print_format=json', '-f', 'null', '-']
    rc, output = command(job_id, args, 900)
    if rc:
        raise RuntimeError('FFmpeg loudness analysis failed: ' + _strip_url_queries(output)[-650:])
    matches = LOUDNESS.findall(output)
    if not matches:
        raise RuntimeError('FFmpeg did not provide loudness measurements')
    measurements = json.loads(matches[-1])
    pairs = {'measured_I': 'input_i', 'measured_TP': 'input_tp', 'measured_LRA': 'input_lra',
             'measured_thresh': 'input_thresh', 'offset': 'target_offset'}
    try:
        result = {dst: float(measurements[src]) for dst, src in pairs.items()}
        return result if all(math.isfinite(x) for x in result.values()) else None
    except (KeyError, ValueError, TypeError):
        return None


def probe_source_info(job_id, source):
    """(sample_rate, duration) from one ffprobe call (audio_core.probe_source).

    The rate fallback is exactly the historical source_sample_rate behaviour
    (48000 when unknown/out of range); duration None keeps the opening-stretch
    decode fallback inside decode_segments."""
    duration, rate = probe_source(command, job_id, source, ffprobe=tool('ffprobe'))
    return (rate if rate is not None else 48000), duration


def validate_wav(job_id, path, expected_seconds=None):
    """Prove the temp output is a complete, valid file of the requested format before commit.

    For WAV the check is strict (24-bit PCM, as before). For FLAC/MP3 ffprobe reports the
    actual codec name, so we assert it matches what we asked for and that the file is non-empty.
    """
    rc, output = command(job_id, [tool('ffprobe'), '-v', 'error', '-select_streams', 'a:0',
                                  '-show_entries', 'stream=codec_name,sample_rate:format=duration',
                                  '-of', 'json', str(path)], 60)
    try:
        data = json.loads(output)
        codec = data['streams'][0]['codec_name']
        seconds = float(data['format']['duration'])
    except (ValueError, KeyError, IndexError, TypeError):
        raise RuntimeError('FFprobe could not read the new file: ' + _strip_url_queries(output)[-300:]) from None
    expected_codec = {'wav': 'pcm_s24le', 'flac': 'flac', 'mp3': 'mp3'}
    if rc or codec != expected_codec.get(path.suffix.lower().lstrip('.'), codec):
        raise RuntimeError(f'Unexpected encoding: {codec}')
    if seconds < 0.5:
        raise RuntimeError('New file is empty')
    if expected_seconds and seconds < expected_seconds * 0.9 - 2:
        raise RuntimeError(f'New file looks truncated ({seconds:.0f}s of {expected_seconds:.0f}s)')
    return seconds


def fallback_thumbnail(job_id, folder, destination):
    thumbs = [p for p in folder.iterdir() if p.is_file() and p.name.startswith('source.')
              and p.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.avif')]
    if not thumbs:
        return False
    rc, _ = command(job_id, [tool('ffmpeg'), '-v', 'error', '-nostdin', '-y', '-i', str(thumbs[0]),
                             '-frames:v', '1', '-q:v', '3', str(destination)], 90)
    return rc == 0 and destination.exists() and destination.stat().st_size > 100


def choose_output(tags, video_id, organize, fmt='wav'):
    spec = format_spec(fmt)
    artist = safe_part(tags.get('artist') or 'Unknown artist', 55)
    album = safe_part(tags.get('album') or 'Singles', 65)
    title = clean_title(tags.get('title') or 'Untitled', video_id)
    # A title that already ends with this format's extension would double it ("Song.wav.wav").
    title = title.strip().rstrip('.')
    while re.search(r'\.' + re.escape(spec['ext']) + r'$', title, flags=re.IGNORECASE):
        title = re.sub(r'\.' + re.escape(spec['ext']) + r'$', '', title, flags=re.IGNORECASE).rstrip(' .')
    name = safe_part(title, 90) + f'.{spec["ext"]}'
    directory = OUTPUT / artist / album if organize else OUTPUT
    return directory, name


def _encode_message(fmt, normalize):
    label = {'wav': '24-bit WAV', 'flac': 'FLAC (lossless)', 'mp3': 'MP3 (320 kbps)'}[fmt]
    suffix = ' (normalized, pass 2/2)' if normalize else ''
    return f'Writing {label}{suffix}…'


def _done_message(fmt, metadata, match, bpm, key=None, alt_bpm=None, contested=False):
    label = {'wav': 'WAV', 'flac': 'FLAC', 'mp3': 'MP3'}[fmt]
    parts = [f'{label} saved successfully.']
    if metadata:
        parts.append(' Metadata: ' + match['status'] + '.')
    if bpm:
        # A contested reading still writes its dominant tempo tag, but the message says so
        # and names the rival interpretation instead of presenting one number as certain.
        if contested and alt_bpm:
            parts.append(f' BPM: {bpm} (alternative {alt_bpm}, contested).')
        else:
            parts.append(f' BPM: {bpm}.')
    if key:
        parts.append(f' Key: {key}.')
    return ''.join(parts)


def check_free_space(folder):
    probe = folder if folder.exists() else folder.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if shutil.disk_usage(probe).free < MIN_FREE_BYTES:
        raise PermanentError('Not enough disk space (400 MB free needed).')


def _probe_valid_audio(path):
    """ffprobe authority for 'is this a playable audio file' (magic + positive duration)."""
    if not _looks_like_audio(path):
        return False
    try:
        run = subprocess.run([tool('ffprobe'), '-v', 'error', '-show_entries', 'format=duration',
                              '-of', 'json', str(path)], capture_output=True, text=True,
                             timeout=60, creationflags=_flags())
        return run.returncode == 0 and float(json.loads(run.stdout)['format']['duration']) > 0
    except Exception:
        return False


def _mark_done_existing(ident, existing):
    """Declare the job done from an already-downloaded file, validating it first
    (Phase 3): a truncated/garbage library file must not turn new jobs into instant
    successes. ffprobe duration is the authority; any doubt → forget the index
    entry and let the caller download for real (the garbage file is never touched).
    Returns True when the job was finished here."""
    valid = _probe_valid_audio(existing)
    if not valid:
        job = STORE.get(ident)
        if job is not None:
            STORE.library_forget(job['video_id'])
        return False
    STORE.update(ident, state='done', stage='done', percent=100, filename=existing.name,
                 folder=str(existing.parent), message='Already downloaded; existing file preserved.')
    # BMD 3.0 tracks index: ensure a row exists for the preserved file (minimal
    # fields — tag-rich backfill happens via reconcile/metadata reads, never guessed).
    try:
        job = STORE.get(ident) or {}
        STORE.track_put({'video_id': job.get('video_id'), 'path': str(existing),
                         'size': existing.stat().st_size, 'title': job.get('title') or existing.stem,
                         'artist': job.get('artist') or None, 'album': job.get('album') or None,
                         'format': existing.suffix.lower().lstrip('.') or None,
                         'file_mtime': existing.stat().st_mtime})
    except Exception:
        LOG.warning('Job %s: tracks index update for existing file failed (job still done)', ident)
    return True


def _finish_recovered_commit(ident, job, video_id):
    """A previous attempt made it past the file commit but crashed/disk-failed before
    commit_done wrote the index (Phase 3). The committed path was recorded right after
    the atomic file commit; if that exact file is still there, finish the bookkeeping
    instead of re-encoding into a `(2)` duplicate. Shape-checked: inside OUTPUT,
    recorded size, audio magic. Returns True when the job was finished here."""
    raw = job.get('committed_path')
    if not raw:
        return False
    destination = Path(str(raw))
    try:
        if not destination.is_file() or destination.stat().st_size != job.get('committed_size'):
            return False
    except OSError:
        return False
    if not bmdfs.is_within(destination, OUTPUT) or not _probe_valid_audio(destination):
        return False
    size = destination.stat().st_size
    STORE.commit_done(ident,
                      dict(state='done', stage='done', percent=100,
                           message='Download completed; recovered after an interruption',
                           filename=destination.name, folder=str(destination.parent),
                           artist=job.get('artist') or 'Unknown artist',
                           album=job.get('album') or 'Singles',
                           metadata_match=job.get('metadata_match') or 'disabled',
                           artwork_source=job.get('artwork_source') or 'none',
                           size_bytes=size),
                      library=(video_id, destination, size),
                      track={'video_id': video_id, 'path': str(destination), 'size': size,
                             'title': job.get('title') or destination.stem,
                             'artist': job.get('artist') or None, 'album': job.get('album') or None,
                             'source_url': job.get('url'), 'format': job.get('format'),
                             'artwork_source': job.get('artwork_source') or None,
                             'file_mtime': destination.stat().st_mtime})
    return True


def run_download(job):
    ident, url, video_id = job['id'], job['url'], job['video_id']
    if _finish_recovered_commit(ident, job, video_id):
        return
    STORE.update(ident, stage='preparing', percent=1, message='Checking tools…')
    for name in ('yt-dlp', 'ffmpeg', 'ffprobe'):
        tool(name)
    existing = find_existing(video_id)
    if existing and _mark_done_existing(ident, existing):
        return
    check_free_space(OUTPUT)
    work = job_cache_dir(ident)
    work.mkdir(parents=True, exist_ok=True)
    source, info = cached_download(work)
    if source is None:
        streamed_download(ident, url, work, artwork=job.get('artwork', True),
                          rate_limit=job.get('rate_limit') or '')
        check_canceled(ident)
        source, info = finalize_download(work)
    else:
        STORE.update(ident, stage='preparing', percent=73, message='Using the saved download…')
    check_canceled(ident)
    trim = bool(job.get('trim_start', False))
    if trim:
        # 73, not 72: the cached-download step already reported 73, and progress must never
        # visibly move backwards between stages.
        STORE.update(ident, stage='trimming', percent=73, message='Trimming leading silence (lossless pre-pass)…')
        source = trim_leading_silence(ident, source, work / 'trimmed.wav')
        check_canceled(ident)
    tags = metadata_from_info(info, url)
    tags['video_id'] = video_id
    tags['normalization']['enabled'] = job['normalize']
    tags['trim_leading_silence'] = trim
    match = {'status': 'disabled', 'confidence': 0, 'recording_id': '', 'release_id': '',
             'reason': 'Metadata matching off'}
    if job['metadata'] and job.get('musicbrainz', False):
        STORE.update(ident, stage='matching', percent=73, message='Checking MusicBrainz for accurate tags…')
        tags, match = match_track(tags, MB_CACHE)
    STORE.update(ident, metadata_match=match['status'], artist=tags.get('artist') or 'Unknown artist', album=tags.get('album', ''))
    check_canceled(ident)
    fmt = (job.get('format') or 'wav').lower()
    fmt = fmt if fmt in ('wav', 'flac', 'mp3') else 'wav'
    outdir, filename = choose_output(tags, video_id, job.get('organize', True), fmt)
    destination = outdir / filename
    measured = None
    if job['normalize']:
        STORE.update(ident, stage='analyzing', percent=77, message='Analyzing loudness (pass 1/2)…')
        measured = measure_loudness(ident, source)
    rate, duration = probe_source_info(ident, source)
    check_canceled(ident)
    # Tempo and key are measured from one decoded stretch of the audio; MusicBrainz holds neither.
    bpm, key, bpm_alt, bpm_contested = None, None, None, False
    camelot, bpm_detail = None, {}
    analysis_error = None
    if job['metadata']:
        STORE.update(ident, stage='beatdetect', percent=82, message='Detecting tempo and key…')
        try:
            segments = decode_segments(command, ident, source, ffmpeg=tool('ffmpeg'),
                                       ffprobe=tool('ffprobe'), known_duration=duration)
            if segments:
                # A reading only soft, sub-gate windows support is reported as rescued by
                # the detailed API and deliberately not written as a tempo tag.
                # analyse_segments is the shared Audio Core facade (Phase 14):
                # same detectors, same order, one call.
                analysis = analyse_segments(segments)
                detail = analysis['tempo']
                bpm_detail = detail
                camelot = analysis.get('camelot')
                bpm = None if detail['rescued'] else detail['bpm']
                if bpm and detail.get('contested'):
                    bpm_alt = detail.get('alt_bpm')
                    bpm_contested = bool(bpm_alt)
                key = analysis['key']
        except Canceled:
            raise
        except Exception as exc:        # tempo/key are best-effort; never let them stop a download
            LOG.exception('Tempo/key analysis failed; continuing without BPM/key tags')
            # Recorded on the job (Phase 3): "no tempo found" and "analysis broke" must
            # be distinguishable without reading the helper log.
            analysis_error = ('Tempo/key analysis failed: ' + _strip_url_queries(str(exc)).strip())[:300]
            bpm, key, bpm_alt, bpm_contested = None, None, None, False
        if bpm:
            tags['bpm'] = bpm
        if key:
            tags['key'] = key
    STORE.update(ident, stage='encoding', percent=88,
                 message=_encode_message(fmt, job['normalize']))
    outdir.mkdir(parents=True, exist_ok=True)
    spec = format_spec(fmt)
    tempout = outdir / ('.processing-' + ident + '.' + spec['ext'])
    tempcover = outdir / ('.processing-' + ident + '.cover.jpg')
    # Claim both temp paths exclusively before ffmpeg/write_bytes touch them (Phase 3):
    # a pre-planted symlink at the predictable name (job ids are visible in the queue UI)
    # must fail closed, never be followed. Our own crashed attempt's regular-file
    # leftover is unlinked first and recreated - retries keep working.
    for temp in (tempout, tempcover):
        if temp.exists() or temp.is_symlink():
            if bmdfs.is_link(temp):
                raise RuntimeError(f'Refusing to use a pre-existing link as a temporary file: {temp.name}')
            bmdfs.safe_unlink(temp, OUTPUT)
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    try:
        # Fetch the cover BEFORE encoding so it can be embedded into every format; the temporary
        # JPEG is deleted after the cover is inside the audio file. No sidecar is ever written.
        artwork_source = 'none'
        have_cover = False
        if job.get('artwork', True):
            STORE.update(ident, stage='artwork', percent=92, message='Preparing artwork…')
            release_id = match.get('release_id')
            cover_bytes = fetch_cover(release_id, None) if release_id else None
            if cover_bytes:
                # The encoder reads the cover from tempcover for FLAC/MP3; the MusicBrainz
                # path must write the fetched bytes there (previously it never did, so
                # FLAC/MP3 encodes with a MusicBrainz cover failed on a missing input).
                try:
                    tempcover.write_bytes(cover_bytes)
                except OSError as exc:
                    LOG.warning('Job %s: cover artwork could not be staged (%s); saving without it', ident, _strip_url_queries(str(exc)))
                    cover_bytes = None
                else:
                    artwork_source = 'MusicBrainz Cover Art Archive'
                    have_cover = True
            if not have_cover:
                # MusicBrainz had no (usable) front cover: fall back to the YouTube thumbnail.
                if fallback_thumbnail(ident, work, tempcover):
                    artwork_source = 'YouTube thumbnail (fallback)'
                    have_cover = True
                    cover_bytes = tempcover.read_bytes()
            if have_cover:
                # A cover the decoder cannot read must never fail the encode (or poison the
                # WAV APIC): probe it once and drop it if unusable, keeping the audio.
                # command() raises on timeout/cancel instead of returning rc, so failures
                # (other than an explicit cancel) also drop the cover rather than the job.
                try:
                    rc, _ = command(ident, [tool('ffmpeg'), '-v', 'error', '-nostdin', '-y', '-i',
                                            str(tempcover), '-frames:v', '1', '-f', 'null', '-'], 30)
                except Canceled:
                    raise
                except Exception:
                    rc = 1
                if rc:
                    LOG.warning('Job %s: cover artwork could not be decoded; saving without it', ident)
                    have_cover = False
                    cover_bytes = None
                    artwork_source = 'none (unusable cover dropped)'
        check_canceled(ident)
        # Every format gets the cover inside the file: FLAC/MP3 via the encoder, WAV through the
        # ID3 chunk injected after encoding. Leading silence was already trimmed into `trimmed.wav`
        # above; pass trim_start=False so silenceremove is never applied a second time.
        args = encode_command(source, tempout, tags if job['metadata'] else {}, fmt,
                              job['normalize'], rate, measured, False, ffmpeg=tool('ffmpeg'),
                              cover=tempcover if (have_cover and spec['embeds_art']) else None)
        rc, text = command(ident, args, 1200)
        if rc:
            raise RuntimeError(f'FFmpeg {fmt.upper()} conversion failed: ' + _strip_url_queries(text)[-700:])
        duration = None if trim else info.get('duration')
        validate_wav(ident, tempout, duration if isinstance(duration, (int, float)) else None)
        bmdfs.fsync_file(tempout)
        metadata_error = None
        if spec['container'] == 'wav' and (job['metadata'] or have_cover):
            try:
                id3_tags = tags if job['metadata'] else {}
                if not embed_wav_metadata(tempout, id3_tags, cover_bytes if have_cover else None):
                    metadata_error = 'WAV metadata could not be embedded'
                    LOG.warning('Job %s: WAV metadata could not be embedded (audio saved without it)', ident)
            except Exception as exc:  # never let metadata embedding kill a download
                metadata_error = f'WAV metadata embedding failed: {_strip_url_queries(str(exc))}'
                LOG.warning('Job %s: WAV metadata embedding failed: %s (audio saved)', ident, _strip_url_queries(str(exc)))
        check_canceled(ident)
        with STORE.lock:
            check_canceled(ident)
            existing = find_existing(video_id)
            if existing and _mark_done_existing(ident, existing):
                return
            if destination.exists():
                # A different video already owns this clean filename: keep both files.
                destination = unique_destination(outdir, destination.name)
            for _attempt in range(100):
                try:
                    bmdfs.commit_new_file(tempout, destination)      # the one atomic step
                    break
                except FileExistsError:
                    # Taken between the check and the commit (external writer): take the next free name.
                    destination = unique_destination(outdir, destination.name)
            else:
                raise RuntimeError('Could not allocate a free destination filename')
            size = destination.stat().st_size
            # Record the commit immediately (still under STORE.lock): if the process
            # dies or commit_done fails next, _finish_recovered_commit completes the
            # bookkeeping on retry instead of producing a `(2)` duplicate (Phase 3).
            # The residual window is the milliseconds before this write.
            STORE.update(ident, committed_path=str(destination), committed_size=size)
            message = _done_message(fmt, job['metadata'], match, bpm, key,
                                    alt_bpm=bpm_alt if bpm_contested else None,
                                    contested=bpm_contested)
            # Index + done-state in one transaction: a crash in between can no
            # longer leave a committed file whose job never recorded done.
            def _int_or_none(value):
                try:
                    return int(value) if value not in (None, '') else None
                except (TypeError, ValueError):
                    return None

            track_row = {
                'video_id': video_id, 'path': str(destination), 'size': size,
                'title': tags.get('title') or destination.stem,
                'artist': tags.get('artist') or None, 'album': tags.get('album') or None,
                'album_artist': tags.get('album_artist') or None, 'genre': tags.get('genre') or None,
                'year': _int_or_none(str(tags.get('date') or '')[:4]),
                'track_no': _int_or_none(tags.get('track_number')), 'disc_no': _int_or_none(tags.get('disc_number')),
                'composer': tags.get('composer') or None, 'publisher': tags.get('publisher') or None,
                'isrc': tags.get('isrc') or None,
                'bpm': bpm, 'bpm_alt': bpm_alt, 'bpm_ambiguity': bpm_detail.get('ambiguity'),
                'bpm_confidence': bpm_detail.get('confidence') if bpm_detail else None,
                'key_sig': key, 'camelot': camelot,
                'source_url': tags.get('source_url') or url, 'artwork_source': artwork_source,
                'format': fmt, 'duration_sec': duration if isinstance(duration, (int, float)) else None,
                'sample_rate': rate, 'channels': None,
                'codec': {'wav': 'pcm_s24le', 'flac': 'flac', 'mp3': 'libmp3lame'}[fmt],
                'bit_rate_kbps': 320 if fmt == 'mp3' else None,
                'loudness_lufs': measured.get('measured_I') if isinstance(measured, dict) else None,
                'true_peak_dbtp': measured.get('measured_TP') if isinstance(measured, dict) else None,
                'file_mtime': destination.stat().st_mtime,
            }
            STORE.commit_done(ident,
                              dict(state='done', stage='done', percent=100, message=message,
                                   filename=destination.name, folder=str(destination.parent),
                                   artist=tags.get('artist') or 'Unknown artist',
                                   album=tags.get('album') or 'Singles', metadata_match=match['status'],
                                   artwork_source=artwork_source, size_bytes=size,
                                   **({'metadata_error': metadata_error} if metadata_error else {}),
                                   **({'analysis_error': analysis_error} if analysis_error else {})),
                              library=(video_id, destination, size), track=track_row)
    finally:
        for temp in (tempout, tempcover):
            try:
                bmdfs.safe_unlink(temp, OUTPUT)
            except (OSError, bmdfs.BoundaryError):
                pass


# --------------------------------------------------------------- studios ----
# Metadata Studio + Audio Studio (BMD 3.0 Prompt 8): side jobs (retag/process/
# rename) sharing the one worker/queue/cancel machinery with downloads. Every
# file mutation goes temp -> validate -> bmdfs.replace_with_backup (or
# commit_new_file for conversions) and is recorded on the job payload.

METADATA_FIELDS = ('title', 'artist', 'album', 'album_artist', 'genre', 'date',
                   'track_number', 'disc_number', 'composer', 'publisher', 'isrc',
                   'bpm', 'key')
_KEY_RE = re.compile(r'^[A-G](#|b)?m?$')
_CAMELOT_RE = re.compile(r'^\d{1,2}[AB]$')


def validate_metadata_fields(fields):
    """Validate+normalise a metadata edit dict (host boundary for studios).
    Returns a clean dict; None clears a field. Raises ValueError otherwise."""
    if not isinstance(fields, dict):
        raise ValueError('Invalid metadata fields')
    fields = {('date' if k == 'year' else k): v for k, v in fields.items()}
    unknown = set(fields) - set(METADATA_FIELDS)
    if unknown:
        raise ValueError('Unknown metadata fields: ' + ', '.join(sorted(unknown)))
    clean = {}
    for name, value in fields.items():
        if value is None or value == '':
            clean[name] = None
            continue
        if name in ('title', 'artist', 'album', 'album_artist', 'genre', 'composer', 'publisher', 'isrc'):
            if not isinstance(value, str) or len(value) > 240 \
                    or any(ord(c) < 32 and c != '\t' for c in value):
                raise ValueError(f'Invalid {name}')
            clean[name] = value.strip() or None
        elif name == 'date':
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise ValueError('Invalid year')
            text = str(value).strip()
            if not re.fullmatch(r'\d{4}(-\d{2}(-\d{2})?)?', text) or not 1000 <= int(text[:4]) <= 2999:
                raise ValueError('Invalid year')
            clean[name] = text
        elif name in ('track_number', 'disc_number'):
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 999:
                raise ValueError(f'Invalid {name}')
            clean[name] = value
        elif name == 'bpm':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not 30 <= float(value) <= 300:
                raise ValueError('Invalid bpm')
            clean[name] = int(round(float(value)))
        elif name == 'key':
            if not isinstance(value, str) or not _KEY_RE.fullmatch(value.strip()):
                raise ValueError('Invalid key')
            clean[name] = value.strip()
    return clean


def tags_from_track(track):
    return {'title': track.get('title') or '', 'artist': track.get('artist') or '',
            'album': track.get('album') or '', 'album_artist': track.get('album_artist') or '',
            'genre': track.get('genre') or '',
            'date': str(track['year']) if track.get('year') else '',
            'track_number': str(track['track_no']) if track.get('track_no') else '',
            'disc_number': str(track['disc_no']) if track.get('disc_no') else '',
            'composer': track.get('composer') or '', 'publisher': track.get('publisher') or '',
            'isrc': track.get('isrc') or '', 'source_url': track.get('source_url') or '',
            'bpm': track.get('bpm'), 'key': track.get('key_sig') or ''}


def _public_tags(tags):
    return {k: tags.get(k) for k in METADATA_FIELDS}


def _track_patch_from_tags(track, tags, size=None, mtime=None):
    patch = dict(track)
    mapping = {'title': 'title', 'artist': 'artist', 'album': 'album', 'album_artist': 'album_artist',
               'genre': 'genre', 'composer': 'composer', 'publisher': 'publisher', 'isrc': 'isrc',
               'key': 'key_sig'}
    for tag_name, col in mapping.items():
        if tag_name in tags:
            patch[col] = tags[tag_name] or None
    if 'date' in tags:
        m = re.match(r'(\d{4})', str(tags['date'] or ''))
        patch['year'] = int(m.group(1)) if m else None
    if 'track_number' in tags:
        patch['track_no'] = int(tags['track_number']) if str(tags['track_number'] or '').isdigit() else None
    if 'disc_number' in tags:
        patch['disc_no'] = int(tags['disc_number']) if str(tags['disc_number'] or '').isdigit() else None
    if 'bpm' in tags:
        patch['bpm'] = tags['bpm']
    patch['camelot'] = camelot_key(patch.get('key_sig')) if patch.get('key_sig') else None
    if size is not None:
        patch['size'] = size
    if mtime is not None:
        patch['file_mtime'] = mtime
    return patch


def _fetch_artwork_url(url):
    import ipaddress
    import socket
    import music_metadata
    if not isinstance(url, str) or not url.lower().startswith('https://'):
        raise ValueError('Artwork URL must be https')
    host = urlsplit(url).hostname or ''
    try:
        ip = ipaddress.ip_address(host)
        addresses = [ip]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(info[4][0]) for info in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)]
        except (OSError, ValueError) as exc:
            raise ValueError('Artwork host cannot be resolved') from exc
    if any(a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast for a in addresses):
        raise ValueError('Artwork URL must not point at a private or local address')
    req = urllib.request.Request(url, headers={'User-Agent': music_metadata._user_agent()})
    try:
        with urllib.request.build_opener(music_metadata._HttpsOnly()).open(req, timeout=15) as reply:
            data = reply.read(music_metadata.MAX_COVER + 1)
    except (OSError, ValueError) as exc:
        raise ValueError('Artwork download failed') from exc
    if not data or len(data) > music_metadata.MAX_COVER or not data.startswith(b'\xff\xd8\xff'):
        raise ValueError('Artwork is not a usable JPEG')
    return data


def _studio_track(job):
    track = STORE.track_get(job.get('track_id') or '')
    if track is None:
        raise PermanentError('Track is no longer in the library')
    path = Path(track['path'])
    if not path.is_file() or bmdfs.is_link(str(path)) or not bmdfs.is_within(path, OUTPUT):
        raise PermanentError('Track file is missing')
    return track, path


def _claim_temp(outdir, ident, ext):
    temp = outdir / ('.processing-' + ident + '.' + ext)
    if temp.exists() or temp.is_symlink():
        if bmdfs.is_link(str(temp)):
            raise RuntimeError(f'Refusing to use a pre-existing link as a temporary file: {temp.name}')
        bmdfs.safe_unlink(temp, OUTPUT)
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    return temp


def _studio_encode_args(source, destination, tags, fmt, rate, afilter=None, cover=None,
                      bitrate_kbps=None, stream_copy=False):
    spec = format_spec(fmt)
    cmd = [tool('ffmpeg'), '-hide_banner', '-nostdin', '-y', '-i', str(source)]
    have_cover = bool(cover and spec['embeds_art'])
    if have_cover:
        cmd += ['-i', str(cover)]
    cmd += ['-map', '0:a:0']
    if have_cover:
        cmd += ['-map', '1:v', '-c:v', 'copy', '-disposition:v', 'attached_pic']
    if stream_copy:
        cmd += ['-c:a', 'copy']
    elif afilter:
        cmd += ['-af', afilter]
    if not have_cover and not stream_copy:
        cmd += ['-vn']
    cmd += ['-map_metadata', '-1']
    cmd += _metadata_args(tags, spec['container'])
    if stream_copy:
        cmd += ['-f', spec['container'], str(destination)]
    elif spec['container'] == 'wav':
        cmd += ['-ar', str(rate), '-c:a', spec['codec'], '-rf64', 'auto', '-f', 'wav', str(destination)]
    elif spec['container'] == 'flac':
        cmd += ['-ar', str(rate), '-c:a', spec['codec'], '-compression_level',
                str(spec.get('compression', 5)), '-f', 'flac', str(destination)]
    else:
        cmd += ['-ar', str(rate), '-c:a', spec['codec'], '-b:a',
                f'{int(bitrate_kbps)}k' if bitrate_kbps else spec['bitrate'], '-f', 'mp3', str(destination)]
    return cmd


def _resolve_artwork(job, track, tags):
    """Returns (cover_bytes|None, cover_path|None, artwork_source label)."""
    spec_action = job.get('artwork') or {}
    action = spec_action.get('action', 'keep') if isinstance(spec_action, dict) else 'keep'
    if action == 'remove':
        return None, 'removed by user'
    if action == 'url':
        return _fetch_artwork_url(spec_action.get('url')), 'user artwork URL'
    if action == 'musicbrainz':
        matched, match = match_track(tags, MB_CACHE)
        cover = fetch_cover(match.get('release_id'), None) if match.get('release_id') else None
        if cover:
            return cover, 'MusicBrainz Cover Art Archive'
        return extract_artwork_bytes(track), 'existing artwork (MusicBrainz had no usable cover)'
    return extract_artwork_bytes(track), track.get('artwork_source') or 'existing artwork'


def extract_artwork_bytes(track):
    return extract_artwork(track)


def _stream_codec(ident, path):
    rc, output = command(ident, [tool('ffprobe'), '-v', 'error', '-select_streams', 'a:0',
                                 '-show_entries', 'stream=codec_name', '-of', 'json', str(path)], 60)
    try:
        return json.loads(output)['streams'][0]['codec_name']
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def _validate_same_codec(ident, source, produced):
    expected = _stream_codec(ident, source)
    actual = _stream_codec(ident, produced)
    if not expected or actual != expected:
        raise RuntimeError(f'Retagged output codec mismatch ({actual} != {expected})')


def run_retag(job):
    ident = job['id']
    track, source = _studio_track(job)
    check_canceled(ident)
    STORE.update(ident, stage='retagging', percent=20, message='Preparing tags…')
    tags_before = tags_from_track(track)
    tags = dict(tags_before)
    # Re-validate at the worker: persisted payloads are not trusted blindly.
    for key, value in validate_metadata_fields(job.get('fields') or {}).items():
        tags[key] = '' if value is None else value
    cover_bytes, artwork_source = _resolve_artwork(job, track, tags)
    if (job.get('artwork') or {}).get('action') == 'musicbrainz':
        matched, match = match_track(tags, MB_CACHE)
        if match.get('status') not in ('unavailable', 'error'):
            tags = {**matched, **{k: v for k, v in (job.get('fields') or {}).items() if v is not None}}
    fmt = (track.get('format') or source.suffix.lower().lstrip('.') or 'wav').lower()
    if fmt not in ('wav', 'flac', 'mp3'):
        fmt = 'wav'
    spec = format_spec(fmt)
    outdir = source.parent
    tempout = _claim_temp(outdir, ident, spec['ext'])
    tempcover = None
    try:
        STORE.update(ident, stage='retagging', percent=55, message='Writing tags…')
        if spec['container'] == 'wav':
            shutil.copyfile(source, tempout)
            if not embed_wav_metadata(tempout, tags, cover_bytes):
                raise RuntimeError('WAV metadata could not be embedded')
        else:
            cover_path = None
            if cover_bytes:
                tempcover = _claim_temp(outdir, ident, 'cover.jpg')
                tempcover.write_bytes(cover_bytes)
                cover_path = tempcover
            args = _studio_encode_args(source, tempout, tags, fmt, 48000, cover=cover_path,
                                       stream_copy=True)
            rc, text = command(ident, args, 600)
            if rc:
                raise RuntimeError('FFmpeg tag write failed: ' + _strip_url_queries(text)[-500:])
        _validate_same_codec(ident, source, tempout)
        bmdfs.fsync_file(tempout)
        check_canceled(ident)
        backup = outdir / (source.name + '.bmd-backup')
        bmdfs.replace_with_backup(tempout, source, backup, OUTPUT)
        stat = source.stat()
        patch = _track_patch_from_tags(track, tags, size=stat.st_size, mtime=stat.st_mtime)
        patch['artwork_source'] = artwork_source
        STORE.complete_side_job(
            ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                    'message': 'Tags updated.', 'size_bytes': stat.st_size,
                    'artwork_source': artwork_source},
            track_patch=patch,
            history={'track_id': track['id'], 'batch_id': job.get('batch_id'),
                     'before': _public_tags(tags_before), 'after': _public_tags(tags)})
    finally:
        for temp in (tempout, tempcover):
            if temp is not None:
                try:
                    bmdfs.safe_unlink(temp, OUTPUT)
                except (OSError, bmdfs.BoundaryError):
                    pass


def _process_filter(op, params):
    if op == 'trim':
        chain = []
        if params.get('leading', True):
            chain.append('silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.03')
        if params.get('trailing', True):
            chain.append('areverse,silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.03,areverse')
        return ','.join(chain) or None
    if op == 'limit':
        tp = params.get('true_peak_dbtp', -1.5)
        return f'loudnorm=I=-16:TP={float(tp)}:LRA=11:linear=false'
    if op == 'cleanup':
        return 'highpass=f=80,dynaudnorm=f=250:g=71,silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.03'
    return None


def run_process(job):
    ident = job['id']
    track, source = _studio_track(job)
    op = job.get('op') or ''
    params = job.get('params') or {}
    check_canceled(ident)
    before = {'format': track.get('format'), 'size_bytes': track.get('size'),
              'loudness_lufs': track.get('loudness_lufs'), 'true_peak_dbtp': track.get('true_peak_dbtp')}
    if op == 'restore_backup':
        backup = source.parent / (source.name + '.bmd-backup')
        if not backup.is_file() or bmdfs.is_link(str(backup)) or not bmdfs.is_within(backup, OUTPUT):
            raise PermanentError('No backup exists for this track')
        # True swap: current -> backup slot, backup -> current. Copy-based so a
        # crash mid-swap can never leave the backup slot holding the wrong bytes
        # under a trusted name (worst case both names hold complete files).
        swap_tmp = _claim_temp(source.parent, ident, 'swap')
        restore_tmp = _claim_temp(source.parent, ident, source.suffix.lower().lstrip('.') or 'wav')
        try:
            shutil.copyfile(source, swap_tmp)
            shutil.copyfile(backup, restore_tmp)
            bmdfs.fsync_file(swap_tmp)
            bmdfs.fsync_file(restore_tmp)
            check_canceled(ident)
            os.replace(restore_tmp, source)   # source now holds the backed-up bytes
            os.replace(swap_tmp, backup)      # backup slot now holds the displaced file (toggleable)
        finally:
            for temp in (swap_tmp, restore_tmp):
                try:
                    bmdfs.safe_unlink(temp, OUTPUT)
                except (OSError, bmdfs.BoundaryError):
                    pass
        stat = source.stat()
        STORE.complete_side_job(ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                                        'message': 'Backup restored.',
                                        'result': {'op': op, 'before': before,
                                                   'after': {'size_bytes': stat.st_size}}},
                                track_patch={**track, 'size': stat.st_size, 'file_mtime': stat.st_mtime})
        return
    STORE.update(ident, stage='processing', percent=25, message=f'Processing ({op})…')
    tags = tags_from_track(track)
    fmt = (job.get('format') or track.get('format') or 'wav').lower()
    if fmt not in ('wav', 'flac', 'mp3'):
        raise PermanentError('Unsupported target format')
    spec = format_spec(fmt)
    rate, _duration = probe_source_info(ident, source)
    outdir = source.parent
    tempout = _claim_temp(outdir, ident, spec['ext'])
    tempcover = None
    try:
        cover_bytes = extract_artwork_bytes(track)
        cover_path = None
        if cover_bytes and spec['embeds_art']:
            tempcover = _claim_temp(outdir, ident, 'cover.jpg')
            tempcover.write_bytes(cover_bytes)
            cover_path = tempcover
        if op == 'normalize':
            measured = measure_loudness(ident, source)
            args = encode_command(source, tempout, tags, fmt, True, rate, measured, False,
                                  ffmpeg=tool('ffmpeg'), cover=cover_path)
        else:
            args = _studio_encode_args(source, tempout, tags, fmt, rate,
                                       afilter=_process_filter(op, params), cover=cover_path,
                                       bitrate_kbps=params.get('bitrate_kbps') if fmt == 'mp3' else None)
        rc, text = command(ident, args, 1200)
        if rc:
            raise RuntimeError(f'FFmpeg {op} failed: ' + _strip_url_queries(text)[-500:])
        validate_wav(ident, tempout, None)
        bmdfs.fsync_file(tempout)
        check_canceled(ident)
        after_loud = None
        if op in ('normalize', 'limit', 'cleanup'):
            try:
                measured_after = measure_loudness(ident, tempout)
                if isinstance(measured_after, dict):
                    after_loud = {'loudness_lufs': measured_after.get('measured_I'),
                                  'true_peak_dbtp': measured_after.get('measured_TP')}
            except Exception:
                pass
        if op == 'convert':
            dest_dir, filename = choose_output(tags, track.get('video_id') or ('local' + ident[:6]), True, fmt)
            dest_dir.mkdir(parents=True, exist_ok=True)
            destination = unique_destination(dest_dir, filename)
            bmdfs.commit_new_file(tempout, destination)
            stat = destination.stat()
            new_track = _track_patch_from_tags(track, tags, size=stat.st_size, mtime=stat.st_mtime)
            new_track.pop('id', None)
            new_track.update({'path': str(destination), 'format': fmt,
                              'added': time.time(), 'video_id': track.get('video_id'),
                              'analysed_at': None, 'analysis_version': None, 'fingerprint': None,
                              'spectral_centroid_hz': None, 'spectral_rolloff_hz': None,
                              'hf_energy_ratio': None, 'silence_ratio': None,
                              'leading_silence_sec': None, 'trailing_silence_sec': None,
                              'dynamic_range_db': None,
                              'loudness_lufs': (after_loud or {}).get('loudness_lufs'),
                              'true_peak_dbtp': (after_loud or {}).get('true_peak_dbtp')})
            if after_loud:
                new_track.update(after_loud)
            STORE.complete_side_job(
                ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                        'message': f'Converted to {fmt.upper()}: {destination.name}',
                        'filename': destination.name, 'folder': str(dest_dir),
                        'result': {'op': op, 'before': before,
                                   'after': {'format': fmt, 'size_bytes': stat.st_size,
                                             'path': str(destination), **(after_loud or {})}}},
                track_patch=new_track)
        else:
            backup = outdir / (source.name + '.bmd-backup')
            bmdfs.replace_with_backup(tempout, source, backup, OUTPUT)
            stat = source.stat()
            patch = {**track, 'size': stat.st_size, 'file_mtime': stat.st_mtime}
            if after_loud:
                patch.update(after_loud)
            STORE.complete_side_job(
                ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                        'message': f'{op.capitalize()} applied.',
                        'size_bytes': stat.st_size,
                        'result': {'op': op, 'before': before,
                                   'after': {'format': fmt, 'size_bytes': stat.st_size,
                                             **(after_loud or {})}}},
                track_patch=patch)
    finally:
        for temp in (tempout, tempcover):
            if temp is not None:
                try:
                    bmdfs.safe_unlink(temp, OUTPUT)
                except (OSError, bmdfs.BoundaryError):
                    pass


_FILENAME_TOKENS = ('artist', 'album', 'album_artist', 'title', 'genre', 'year',
                    'track', 'track_no', 'disc_no', 'bpm', 'key', 'camelot', 'format')


def render_filename_template(template, values):
    """Render a rename template to a safe relative path (no trusting input ever
    escapes OUTPUT: every segment is safe_part-sanitised, depth capped)."""
    if not isinstance(template, str) or not template.strip() or len(template) > 240:
        raise ValueError('Invalid filename template')
    segments = [s for s in template.replace('\\', '/').split('/')]
    if len(segments) > 3:
        raise ValueError('Filename template is too deep')
    rendered = []
    for segment in segments:
        def _sub(match):
            name = match.group(1)
            if name not in _FILENAME_TOKENS:
                raise ValueError(f'Unknown template token {{{name}}}')
            return str(values.get(name) or '')
        text = re.sub(r'\{(\w+)\}', _sub, segment)
        text = text.strip(' .')
        if text in ('', '.', '..'):
            continue
        rendered.append(safe_part(text, 90))
    if not rendered:
        raise ValueError('Filename template renders empty')
    return '/'.join(rendered)


def parse_filename(filename, pattern):
    """Filename-to-metadata: extract fields using a {token} pattern (pure)."""
    if not isinstance(pattern, str) or '{' not in pattern or len(pattern) > 500             or not isinstance(filename, str) or len(filename) > 500:
        raise ValueError('Pattern needs at least one {token} and sane lengths')
    tokens = re.findall(r'\{(\w+)\}', pattern)
    if len(set(tokens)) != len(tokens):
        raise ValueError('Duplicate token in filename pattern')
    unknown = [t for t in tokens if t not in _FILENAME_TOKENS]
    if unknown:
        raise ValueError('Unknown pattern token: ' + ', '.join(unknown))
    regex = ''
    pos = 0
    for match in re.finditer(r'\{(\w+)\}', pattern):
        regex += re.escape(pattern[pos:match.start()])
        name = match.group(1)
        regex += r'(?P<%s>\d+)' % name if name in ('track', 'track_no', 'disc_no', 'year') else r'(?P<%s>.+?)' % name
        pos = match.end()
    regex += re.escape(pattern[pos:]) + r'$'
    m = re.match(regex, filename or '')
    if not m:
        raise ValueError('Filename does not match the pattern')
    return m.groupdict()


def _rename_values(track, source):
    return {'artist': track.get('artist') or 'Unknown artist', 'album': track.get('album') or 'Singles',
            'album_artist': track.get('album_artist') or track.get('artist') or 'Unknown artist',
            'title': track.get('title') or source.stem, 'genre': track.get('genre') or '',
            'year': track.get('year') or '', 'track': track.get('track_no') or '',
            'track_no': track.get('track_no') or '', 'disc_no': track.get('disc_no') or '',
            'bpm': int(track['bpm']) if track.get('bpm') else '', 'key': track.get('key_sig') or '',
            'camelot': track.get('camelot') or '', 'format': track.get('format') or source.suffix.lower().lstrip('.')}


def run_rename(job):
    ident = job['id']
    track, source = _studio_track(job)
    check_canceled(ident)
    template = job.get('template') or ''
    values = _rename_values(track, source)
    rendered = render_filename_template(template, values)
    ext = source.suffix.lower().lstrip('.')
    rel = rendered
    if ext and rel.lower().endswith('.' + ext):
        rel = rel[:-(len(ext) + 1)]
    destination = OUTPUT.joinpath(*rel.split('/'))
    destination = destination.with_name(destination.name + '.' + ext) if ext else destination
    if _norm_path(destination) == _norm_path(source):
        STORE.complete_side_job(ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                                        'message': 'Filename already matches the template.',
                                        'result': {'old_path': str(source), 'new_path': str(source)}})
        return
    if not bmdfs.is_within(destination, OUTPUT):
        raise PermanentError('Template escapes the music folder')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination = unique_destination(destination.parent, destination.name)
    os.rename(source, destination)
    stat = destination.stat()
    STORE.rename_track_path(track['id'], destination, stat.st_size, stat.st_mtime)
    STORE.complete_side_job(ident, {'state': 'done', 'stage': 'done', 'percent': 100,
                                    'message': f'Renamed to {destination.name}',
                                    'filename': destination.name, 'folder': str(destination.parent),
                                    'result': {'old_path': str(source), 'new_path': str(destination)}})


def _norm_path(path):
    return os.path.normcase(os.path.realpath(str(path)))


def _run_job(job):
    kind = job.get('kind') or 'download'
    if kind == 'retag':
        return run_retag(job)
    if kind == 'process':
        return run_process(job)
    if kind == 'rename':
        return run_rename(job)
    return run_download(job)


# --------------------------------------------------------------- worker ----
# URL sanitising lives in bmdfs (shared with the installer); the alias keeps the
# name native_host and the call sites above already use.
_strip_url_queries = bmdfs.strip_url_queries


def is_permanent(exc):
    if isinstance(exc, (PermanentError, ValueError)):
        return True
    text = str(exc).lower()
    return any(hint in text for hint in PERMANENT_HINTS)


def _sleep_unless_canceled(ident, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            check_canceled_fast(ident)
        except Canceled:
            return
        time.sleep(min(.25, max(0, deadline - time.monotonic())))


def clear_cancel(job_id):
    """Drop any in-memory cancel signal/heartbeat for a job (used on retry)."""
    with ACTIVE_LOCK:
        CANCEL_EVENTS.pop(job_id, None)
        HEARTBEATS.pop(job_id, None)


def process_job(ident):
    """Run one job to a final state, retrying transient failures."""
    entry_job = STORE.get(ident)
    with ACTIVE_LOCK:
        # Register this run's cancel signal. A pre-existing SET event whose DB state is
        # not 'canceled' is stale: cancel-while-queued left it set (that run never
        # happened, so the finally never popped it), and a later retry reset the DB to
        # queued - the DB is authoritative, so the stale signal must not wedge the
        # retried run in 'running' (Phase 3 HIGH). A set event with DB state 'canceled'
        # is a live cancel and is preserved; the loop below breaks on it immediately.
        event = CANCEL_EVENTS.get(ident)
        if event is not None and event.is_set() and (entry_job is None or entry_job['state'] != 'canceled'):
            CANCEL_EVENTS.pop(ident, None)
            event = None
        if event is None:
            CANCEL_EVENTS[ident] = threading.Event()
        HEARTBEATS[ident] = time.monotonic()
    try:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if STORE.get(ident)['state'] == 'canceled':
                break
            STORE.update(ident, state='running', attempts=attempt,
                         message=f'Attempt {attempt}/{MAX_ATTEMPTS}…')
            LOG.info('Job %s (video %s): attempt %d/%d', ident, STORE.get(ident)['video_id'], attempt, MAX_ATTEMPTS)
            try:
                _run_job(STORE.get(ident))
                LOG.info('Job %s: %s', ident, STORE.get(ident)['message'])
                break
            except Canceled:
                break
            except Exception as exc:
                if STORE.get(ident)['state'] == 'canceled':
                    break
                message = _strip_url_queries(str(exc).strip())[:750] or 'Unexpected processing error'
                LOG.warning('Job %s attempt %d failed (%s): %s', ident, attempt,
                            'permanent' if is_permanent(exc) else 'transient', message)
                if attempt == MAX_ATTEMPTS or is_permanent(exc):
                    STORE.update(ident, state='error', stage='error', percent=None, message=message,
                                 last_error=message)
                    break
                STORE.update(ident, stage='retrying', percent=0, last_error=message,
                             message=f'Retrying in {RETRY_DELAYS[attempt - 1]}s after error: {message}')
                _sleep_unless_canceled(ident, RETRY_DELAYS[attempt - 1])
    finally:
        with ACTIVE_LOCK:
            CANCEL_EVENTS.pop(ident, None)
            HEARTBEATS.pop(ident, None)
        state = (STORE.get(ident) or {}).get('state')
        if state == 'running':
            # No terminal state was reached (Canceled break): requeue instead of
            # wedging in 'running' inside a live process (Phase 3).
            STORE.update(ident, state='queued', stage='queued', percent=0,
                         message='Interrupted; queued to run again')
            WAKE.set()
            state = 'queued'
        if state == 'done':
            purge_cache(ident)           # canceled/error jobs keep their cache so Retry resumes


def worker_loop():
    while not WORKER_STOP.is_set():
        # Clear WAKE before dequeuing so an enqueue/retry during next_queued() is never lost.
        WAKE.clear()
        try:
            with ACTIVE_LOCK:
                job = STORE.next_queued()
                if job:
                    WORKER_STATE['current'] = job['id']
        except Exception:               # a locked or briefly unreadable store must not kill the worker
            LOG.exception('Worker could not read the next job')
            if WORKER_STOP.wait(2):
                break
            continue
        if not job:
            WAKE.wait(1)
            continue
        try:
            process_job(job['id'])
        except Exception:
            LOG.exception('Worker error on job %s', job['id'])
        finally:
            with ACTIVE_LOCK:
                WORKER_STATE['current'] = None


# ------------------------------------------------------------- playlist ----
def preview_playlist(url):
    canonical = canonical_playlist(url)
    if not canonical:
        raise ValueError('Provide a valid YouTube playlist URL')
    try:
        ytdlp = tool('yt-dlp')
    except MissingTool as exc:
        raise ValueError(str(exc)) from None
    args = [ytdlp, '--ignore-config', '--flat-playlist', '--dump-single-json', '--playlist-end',
            str(MAX_ITEMS), '--no-warnings', '--', canonical]
    try:
        result = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace',
                                timeout=120, creationflags=_flags(), env=tool_env())
    except subprocess.TimeoutExpired:
        raise ValueError('Playlist preview timed out; try a smaller playlist') from None
    if result.returncode:
        raise ValueError('Playlist import failed: ' + _strip_url_queries(result.stderr or '')[-550:])
    try:
        info = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ValueError('Playlist response was not valid JSON') from None
    items, seen = [], set()
    for entry in info.get('entries') or []:
        if not isinstance(entry, dict):
            continue
        vid = entry.get('id')
        if not isinstance(vid, str) or not VIDEO_ID.fullmatch(vid) or vid in seen:
            continue
        seen.add(vid)
        items.append({'id': vid, 'title': str(entry.get('title') or 'Unknown track')[:240],
                      'artist': str(entry.get('uploader') or entry.get('channel') or '')[:140],
                      'duration': entry.get('duration') if isinstance(entry.get('duration'), (int, float)) else None})
    return {'title': str(info.get('title') or 'YouTube playlist')[:220], 'items': items,
            'count': len(items), 'limit': MAX_ITEMS, 'truncated': len(items) >= MAX_ITEMS}


# ---------------------------------------------------------- diagnostics ----
# FFmpeg and FFprobe use a single dash; the other tools use two. Passing the wrong form makes
# them exit non-zero (FFmpeg even reports a bogus status), so the dashboard called healthy tools
# broken. Keep the flag per tool instead of assuming every program speaks the same dialect.
_VERSION_FLAGS = {'ffmpeg': '-version', 'ffprobe': '-version'}


def _tool_version(path, name=''):
    flag = _VERSION_FLAGS.get((name or Path(path).stem).lower(), '--version')
    for attempt in range(2):
        try:
            run = subprocess.run([path, flag], capture_output=True, text=True, timeout=8,
                                 errors='replace', creationflags=_flags(), env=tool_env())
            line = (run.stdout or run.stderr).splitlines()
            return run.returncode == 0, (line[0] if line else '')[:140]
        except subprocess.TimeoutExpired:
            if attempt == 0:
                continue  # cold PyInstaller extraction (yt-dlp/deno) can exceed 8s under load; retry warm
            return False, 'Execution failed'
        except OSError:
            return False, 'Execution failed'


# Shared with the installer via bmdfs (single streaming implementation).
file_sha256 = bmdfs.file_sha256


def manifest_summary():
    manifest = bmdfs.read_json(MANIFEST_PATH)
    if not isinstance(manifest, dict):
        return {'present': False, 'components': {}}
    comps = {c.get('name'): c for c in manifest.get('components', []) if isinstance(c, dict)}
    return {'present': True, 'version': manifest.get('version'), 'components': comps}


def diagnostics(deep=False):
    summary = manifest_summary()
    # Per-file hashes recorded at install time, keyed by app-relative path
    # ('tools/ffmpeg.exe', ...). The manifest stores a dict per component since
    # the Stage 5 reuse re-verification; ffprobe's hash lives in ffmpeg's entry.
    recorded_by_rel = {}
    for comp in summary['components'].values():
        if isinstance(comp.get('file_sha256'), dict):
            recorded_by_rel.update(comp['file_sha256'])
    tools, issues = {}, []
    for name in ('yt-dlp', 'ffmpeg', 'ffprobe', 'deno'):
        try:
            path = tool(name)
        except MissingTool as exc:
            if 'integrity check' in str(exc):
                # Present but tampered/corrupt: tool() refused it fail-closed (Phase 3).
                # Surface it as an integrity failure, not a plain missing binary.
                entry = summary['components'].get(name, {})
                tools[name] = {'installed': False, 'version': '', 'path': '', 'source': 'app',
                               'owned': bool(entry.get('owned')), 'verified_by': entry.get('verified_by', ''),
                               'hash_matches_install': False}
                issues.append(f'{name} failed its integrity check (hash mismatch); '
                              'run Repair to restore the pinned tool')
            else:
                tools[name] = {'installed': False, 'version': '', 'path': '', 'source': 'missing', 'owned': False}
                # Deno is degraded-tier (YouTube JS challenge solver only), not a hard requirement.
                issues.append(f'{name} is missing (optional: YouTube challenge solver)' if name == 'deno'
                              else f'{name} is missing')
            continue
        ok, version = _tool_version(path, name)
        entry = summary['components'].get(name, {})
        info = {'installed': ok, 'version': version, 'path': path,
                'source': 'app' if bmdfs.is_within(path, TOOLS_DIR) else 'system',
                'owned': bool(entry.get('owned')), 'verified_by': entry.get('verified_by', '')}
        if deep and info['source'] == 'app':
            # Compare with the hash of the installed FILE (recorded at install time), never with the archive's hash.
            try:
                rel = Path(path).relative_to(Path(TOOLS_DIR).parent).as_posix()
            except ValueError:
                rel = None
            recorded = recorded_by_rel.get(rel) if rel else None
            info['hash_matches_install'] = (file_sha256(path) == recorded) if recorded else None   # None = unknown
            if info['hash_matches_install'] is False:
                issues.append(f'{name} failed its integrity check (hash mismatch); run Repair to restore the pinned tool')
        if not ok:
            issues.append(f'{name} could not run')
        if info['source'] == 'system':
            issues.append(f'{name} is a system binary recorded at install time (--reuse-system), '
                          'not app-managed or hash-verified')
        tools[name] = info
    free = None
    try:
        probe = OUTPUT if OUTPUT.exists() else OUTPUT.parent
        free = shutil.disk_usage(probe).free
    except OSError:
        pass
    if free is not None and free < MIN_FREE_BYTES:
        issues.append('Less than 400 MB free in the save folder')
    cache_bytes = bmdfs.dir_size(JOB_CACHE) if JOB_CACHE.is_dir() else 0
    database = STORE.info() if STORE else None
    if database and database.get('integrity') != 'ok':
        issues.append(f"queue database integrity check reported {database.get('integrity')!r} — "
                      'your history and downloads are untouched; run Repair to rebuild the index data')
        requirements_ok = False
    elif any(t.get('hash_matches_install') is False for t in tools.values()):
        requirements_ok = False   # a tampered/corrupt tool must not read as "all required detected"
    else:
        requirements_ok = all(t['installed'] for n, t in tools.items() if n != 'deno')
    return {'app_version': VERSION, 'python': sys.version.split()[0], 'tools': tools,
            'requirements_ok': requirements_ok,
            'issues': issues, 'output': str(OUTPUT), 'log_file': str(LOG_FILE), 'free_bytes': free, 'cache_bytes': cache_bytes,
            'database': database,
            'install': {'manifest_present': summary['present'], 'installed_version': summary.get('version')},
            'hint': 'YouTube needs a current yt-dlp with its JavaScript challenge solver and the Deno runtime.'}


# ------------------------------------------------------------- update check ----
# Notify-only online update check (Phase 4 Stage F): when the user enables it in the
# dashboard, ask the GitHub Releases API for the latest BMD release and compare
# versions. Nothing is downloaded or installed by BMD itself — the dashboard links
# to the release page, where the published SHA256SUMS.txt lets the user verify the
# setup file before running it. Installers are unsigned, so this deliberately stops
# at notification until a signing trust anchor exists.
RELEASES_LATEST_URL = 'https://api.github.com/repos/SeksiabiSimmu/BMD/releases/latest'
UPDATE_CHECK_INTERVAL = 86400
_UPDATE_CACHE = {'at': 0.0, 'value': None}


class _GithubOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects may only stay on the GitHub API host over HTTPS."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.hostname != 'api.github.com' or url.scheme != 'https' or url.port not in (None, 443) \
                or url.username or url.password:
            raise ValueError('Unexpected HTTP redirect target')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_latest_release():
    request = urllib.request.Request(
        RELEASES_LATEST_URL,
        headers={'User-Agent': f'BraveMusicDownloader/{VERSION}', 'Accept': 'application/vnd.github+json'})
    with urllib.request.build_opener(_GithubOnlyRedirect()).open(request, timeout=10) as reply:
        if reply.status != 200:
            raise ValueError('Release check returned a non-200 status')
        data = reply.read(1_000_001)
        if len(data) > 1_000_000:
            raise ValueError('Release check response too large')
        return json.loads(data)


def version_key(text):
    """'2.10.0' -> ((2, 10, 0), ''); '2.5.0-beta.1' -> ((2, 5, 0), 'beta.1'); unparsable -> ((), text).

    Kept identical to installer_core.version_key: the update check here and the
    installer's downgrade guard must never disagree about which version is newer
    (pinned by an agreement test over both implementations)."""
    text = str(text or '').strip()
    match = re.match(r'^v?(\d+(?:\.\d+)*)(?:[-+._\s](.*))?$', text, re.I)
    if not match:
        return (), text.lower()
    numbers = tuple(int(part) for part in match.group(1).split('.'))
    return numbers, (match.group(2) or '').strip().lower()


def compare_versions(a, b):
    """-1, 0 or 1. Numeric part first (2.10 > 2.9); with equal numbers a release sorts after its
    pre-releases (2.5.0 > 2.5.0-beta); an unparsable version never counts as newer.
    Kept identical to installer_core.compare_versions (see version_key)."""
    a_numbers, a_suffix = version_key(a)
    b_numbers, b_suffix = version_key(b)
    width = max(len(a_numbers), len(b_numbers))
    a_padded = a_numbers + (0,) * (width - len(a_numbers))
    b_padded = b_numbers + (0,) * (width - len(b_numbers))
    if not a_padded or not b_padded:
        return 0 if str(a).strip() == str(b).strip() else (1 if not b_padded else -1)
    if a_padded != b_padded:
        return 1 if a_padded > b_padded else -1
    if a_suffix == b_suffix:
        return 0
    if not a_suffix or not b_suffix:
        return 1 if not a_suffix else -1
    return 1 if a_suffix > b_suffix else -1


def _version_newer(latest, current):
    return compare_versions(latest, current) > 0


def _release_page_url(html_url, latest):
    """The release-page URL to show the user, or None.

    Phase 7: html_url comes from the API response and is displayed as the place to
    download from, so only the exact tag page of this repository over HTTPS is
    accepted (443/absent port, no userinfo, no query/fragment). Anything else
    degrades to no link instead of a lookalike download location."""
    url = urlsplit(str(html_url or ''))
    if url.scheme != 'https' or url.hostname != 'github.com' or url.port not in (None, 443) \
            or url.username or url.password or url.query or url.fragment:
        return None
    if url.path != f'/SeksiabiSimmu/BMD/releases/tag/v{latest}':
        return None
    return url.geturl()


def check_for_update(enabled, fetch=None):
    """Notify-only update state: disabled (default) / current / available / error.

    Cached for a day (including errors, so a failing network is not hammered);
    failures degrade to state='error' and never raise into diagnostics."""
    if not enabled:
        return {'enabled': False, 'state': 'disabled', 'latest': None, 'url': None, 'current': VERSION}
    now = time.monotonic()
    if _UPDATE_CACHE['value'] is not None and now - _UPDATE_CACHE['at'] < UPDATE_CHECK_INTERVAL:
        return _UPDATE_CACHE['value']
    try:
        release = (fetch or _fetch_latest_release)()
        latest = str(release.get('tag_name', '')).lstrip('v')
        result = {'enabled': True,
                  'state': 'available' if latest and _version_newer(latest, VERSION) else 'current',
                  'latest': latest or None,
                  'url': _release_page_url(release.get('html_url', ''), latest) if latest else None,
                  'current': VERSION}
    except Exception as exc:
        # Exception type only (Phase 3): the fetch error text can carry URLs/paths and
        # has no diagnostic value beyond what state='error' already says.
        LOG.warning('Update check failed (%s); reporting state=error', type(exc).__name__)
        result = {'enabled': True, 'state': 'error', 'latest': None, 'url': None, 'current': VERSION}
    _UPDATE_CACHE.update(at=now, value=result)
    return result
