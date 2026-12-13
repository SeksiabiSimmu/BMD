"""Brave Music Downloader 3.0.1: native-messaging stdio host.

Launched by the Windows native launcher. Stdout carries ONLY little-endian
length-prefixed JSON messages; everything else goes to stderr.
"""
import copy
import hashlib
import json
import os
import re
import struct
import sys
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import contextmanager

import bmdfs
import helper as core
import ai_service
import intelligence
import library_service
import media_server as media_mod
import paths
from store import JOB_OPTION_DEFAULTS

VERSION = core.VERSION
MAX_MESSAGE = 1024 * 1024
HOST = 'com.bravemusic.downloader'
BOOT_ID = uuid.uuid4().hex
# The browser may dial a new helper while the previous one is still shutting down (the MV3
# service worker restarts often). The wait must outlast that shutdown; OS file locks die with
# their process, so a stale holder never blocks here. 14 s still fits the browser's 20 s
# request timeout with room for the request itself.
LOCK_WAIT_SECONDS = 14
LOCK_POLL_SECONDS = 0.05      # how often a starting helper retries the lock while the old one exits
METHODS = {'health', 'diagnostics', 'jobs', 'status', 'preview', 'enqueue', 'cancel', 'retry', 'clear', 'updatecheck',
           'priority',
           'library.search', 'library.get', 'library.facets', 'library.stats',
           'library.duplicates', 'library.consistency', 'library.remove',
           'playlists.list', 'playlists.get', 'playlists.create', 'playlists.delete',
           'playlists.add', 'playlists.remove',
           'media.session', 'media.peaks',
           'intelligence.analyse', 'intelligence.report',
           'metadata.update', 'metadata.batch', 'metadata.undo', 'metadata.undo_batch',
           'metadata.artwork', 'metadata.parse_filename', 'metadata.validate',
           'tracks.rename', 'audio.convert', 'audio.process', 'audio.restore_backup',
           'assistant.status', 'assistant.configure', 'assistant.chat', 'assistant.suggest',
           'assistant.conversations', 'assistant.conversation', 'assistant.delete_conversation',
           'dj.recommend', 'dj.playlist', 'stats.overview'}
JOB_ID = re.compile(r'^[0-9a-f]{32}$')
# Protocol v2 (additive over v1 framing): negotiated in `health`, structured error
# codes on failure answers, client-supplied request_id idempotency for mutating
# methods, and a threaded lane for the slow methods (see run()). A client that
# sends no protocol range is answered exactly as v1, so old extensions keep
# working against this host and vice versa.
PROTOCOL_MIN = 1
PROTOCOL_MAX = 2
MUTATING_METHODS = {'enqueue', 'cancel', 'retry', 'clear', 'priority', 'library.remove',
                    'playlists.create', 'playlists.delete', 'playlists.add', 'playlists.remove',
                    'intelligence.analyse',
                    'metadata.update', 'metadata.batch', 'metadata.undo', 'metadata.undo_batch',
                    'metadata.artwork', 'tracks.rename', 'audio.convert', 'audio.process',
                    'audio.restore_backup', 'assistant.configure', 'assistant.chat',
                    'assistant.delete_conversation'}
THREADED_METHODS = {'preview', 'diagnostics', 'updatecheck', 'library.duplicates', 'library.consistency', 'media.peaks',
                    'intelligence.analyse', 'assistant.chat', 'dj.recommend', 'dj.playlist'}
REQUEST_ID = re.compile(r'^[A-Za-z0-9_-]{16,64}$')
_IDEMPOTENT_CACHE_MAX = 256
_idempotent_cache = OrderedDict()   # (method, request_id) -> (fingerprint, data)
_idempotent_lock = threading.Lock()
_idempotent_inflight = {}           # (method, request_id) -> threading.Event (singleflight)
_THREADED_SEMAPHORE = threading.Semaphore(4)   # bound concurrent slow-lane subprocess work


class ProtocolIncompatible(ValueError):
    """The client's protocol range does not overlap this host's (carries its error code)."""
    code = 'protocol_incompatible'


class ProtocolError(Exception):
    """Framing is broken; the stream cannot be trusted any more."""


class BadMessage(Exception):
    """A complete frame that was not valid JSON; the stream is still in sync."""


def read_exact(stream, count):
    chunks = []
    while count:
        try:
            chunk = stream.read(count)
        except OSError:
            return None   # pipe reset mid-frame reads as EOF (Phase 3): clean disconnect
        if not chunk:
            return None
        chunks.append(chunk)
        count -= len(chunk)
    return b''.join(chunks)


def read_packet(stream):
    header = read_exact(stream, 4)
    if header is None:
        return None
    size = struct.unpack('<I', header)[0]
    if size == 0 or size > MAX_MESSAGE:
        raise ProtocolError('Native message exceeds 1 MiB or is empty')
    data = read_exact(stream, size)
    if data is None:
        raise ProtocolError('Truncated native message')
    try:
        return json.loads(data.decode('utf-8'))
    except (UnicodeDecodeError, ValueError, RecursionError):
        # RecursionError: a deeply nested frame (e.g. 10^5 '[') must be a bad message,
        # not a dead host (security review L1, Phase 3).
        raise BadMessage('Malformed JSON') from None


def write_packet(stream, value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(encoded) > MAX_MESSAGE:
        raise ValueError('Native response exceeds 1 MiB')
    stream.write(struct.pack('<I', len(encoded)))
    stream.write(encoded)
    stream.flush()


DIAG_CACHE = {'at': 0.0, 'value': None, 'deep': False}


def diagnostics(deep=False):
    # A cached deep result can answer a shallow request (it is a superset); a
    # cached shallow result can never answer a deep one.
    fresh = DIAG_CACHE['value'] is not None and time.monotonic() - DIAG_CACHE['at'] <= 30
    if not fresh or (deep and not DIAG_CACHE['deep']):
        DIAG_CACHE.update(value=core.diagnostics(deep=deep), at=time.monotonic(), deep=deep)
    return DIAG_CACHE['value']


def _job_id(params):
    job_id = params.get('id')
    if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
        raise ValueError('Invalid job ID')
    return job_id


def _jobs(params):
    limit, cursor, state = params.get('limit', 50), params.get('cursor'), params.get('state')
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError('limit must be 1-200')
    if cursor is not None and not isinstance(cursor, str):
        raise ValueError('Invalid page cursor')
    if state is not None and not isinstance(state, str):
        raise ValueError('Invalid state filter')
    jobs, next_cursor = core.STORE.page(limit, cursor, state)
    return {'jobs': jobs, 'counts': core.STORE.counts(), 'next_cursor': next_cursor}


def _negotiate_protocol(params):
    """Negotiate the wire protocol from the client's optional range.

    No range offered means v1 (the pre-v2 answer existing tests and old
    extensions expect). A range that cannot overlap [PROTOCOL_MIN, PROTOCOL_MAX]
    is a contract error the client can branch on via its error code, never a
    silent downgrade.

    Compatibility agreement with the extension (common.js hostAcceptable is
    the mirror): this host is compatible with the BMD 3.0 extension because
    its VERSION is 3.0+ and protocols_supported includes 2 -- capability, not
    the protocol negotiated on a boot where the caller offered no range. The
    extension therefore accepts a protocol-1 answer from this host (stale
    service worker after an upgrade) and rejects pre-3.0 hosts outright.
    tests/test_protocol_v2.py drives real _health replies through the real
    hostAcceptable so the two halves cannot drift apart again.
    """
    lo, hi = params.get('protocol_min', PROTOCOL_MIN), params.get('protocol_max', PROTOCOL_MIN)
    if isinstance(lo, bool) or isinstance(hi, bool) or not isinstance(lo, int) or not isinstance(hi, int) \
            or lo < 1 or hi < lo:
        raise ValueError('Invalid protocol range')
    if hi < PROTOCOL_MIN or lo > PROTOCOL_MAX:
        raise ProtocolIncompatible('Protocol negotiation failed: no common protocol version')
    return min(hi, PROTOCOL_MAX)


def _health(params):
    negotiated = _negotiate_protocol(params)
    features = ['queue', 'playlist', 'musicbrainz', 'artwork', 'organize', 'trim_start',
                'page_actions', 'diagnostics', 'resume', 'atomic_wav', 'pagination',
                'multi_format', 'embedded_artwork', 'bpm']
    if negotiated >= 2:
        features += ['protocol_negotiation', 'idempotent_requests', 'structured_errors',
                     'concurrent_dispatch', 'library', 'playlists', 'queue_priority', 'rate_limit',
                     'media_server', 'waveforms', 'audio_intelligence', 'studios', 'assistant', 'dj', 'analytics']
    return {'ok': True, 'version': VERSION, 'protocol': negotiated,
            'protocols_supported': list(range(PROTOCOL_MIN, PROTOCOL_MAX + 1)),
            'transport': 'nativeMessaging', 'boot_id': BOOT_ID,
            'format': 'WAV/FLAC/MP3', 'output': str(core.OUTPUT),
            'formats': list(core.SUPPORTED_FORMATS), 'features': features,
            'client_version': params.get('client_version') if isinstance(params.get('client_version'), str) else None}


def _diagnostics(params):
    return diagnostics(deep=params.get('deep') is True)


def _updatecheck(params):
    return core.check_for_update(params.get('enabled') is True)


def _status(params):
    result = core.STORE.get(_job_id(params))
    if result is None:
        raise ValueError('Unknown job')
    return result

def _preview(params):
    return core.preview_playlist(params.get('url'))


def _enqueue(params):
    raw_format = params.get('format') or 'wav'
    # A non-string format used to crash on .lower() and surface as a generic internal
    # error; it is a validation problem, so say so like the other enqueue checks.
    if not isinstance(raw_format, str) or raw_format.lower() not in core.SUPPORTED_FORMATS:
        raise ValueError('Unsupported format; choose wav, flac or mp3')
    fmt = raw_format.lower()
    meta, norm = params.get('metadata'), params.get('normalize')
    if not isinstance(meta, bool) or not isinstance(norm, bool):
        raise ValueError('Invalid metadata/normalization options')
    other = {name: params.get(name, default) for name, default in JOB_OPTION_DEFAULTS.items()}
    if not all(isinstance(value, bool) for value in other.values()):
        raise ValueError('Invalid optional settings')
    if 'url' in params:
        url = core.canonical_video(params.get('url'))
        if not url:
            raise ValueError('Provide a valid YouTube track URL')
        title = params.get('title') or 'YouTube track'
        if not isinstance(title, str):
            raise ValueError('Invalid track title')
        items = [{'id': url.split('v=')[1], 'title': title[:240]}]
    else:
        items = params.get('items')
        if not isinstance(items, list) or not 1 <= len(items) <= core.MAX_ITEMS:
            raise ValueError('Select 1-200 tracks')
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) \
                    or not core.VIDEO_ID.fullmatch(item['id']):
                raise ValueError('Invalid playlist track ID')
            if not isinstance(item.get('title', ''), str) or len(item.get('title', '')) > 240:
                raise ValueError('Invalid playlist title')
    priority = params.get('priority', 1)
    if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 2:
        raise ValueError('Invalid priority')
    rate_limit = _validate_rate_limit(params.get('rate_limit', ''))
    outcome = core.STORE.enqueue(items, meta, norm, find_existing=core.find_existing, format=fmt,
                                 priority=priority, rate_limit=rate_limit, **other)
    if outcome['added']:
        core.WAKE.set()
    return outcome

def _cancel_retry(method, params):
    job_id = _job_id(params)
    if method == 'cancel':
        job = core.STORE.cancel(job_id)
        core.request_cancel(job_id)   # wakes the hot loops immediately; DB stays authoritative
        with core.ACTIVE_LOCK:
            proc = core.ACTIVE.get(job_id)
        if proc:
            core.kill_process(proc)
    else:
        with core.ACTIVE_LOCK:
            if core.WORKER_STATE['current'] == job_id:
                raise ValueError('Download still stopping; retry afterward')
            job = core.STORE.retry(job_id, find_existing=core.find_existing)
        core.clear_cancel(job_id)   # a pre-retry cancel signal must not wedge this run
        core.WAKE.set()
    return {'job': job}

def _cancel(params):
    return _cancel_retry('cancel', params)


def _retry(params):
    return _cancel_retry('retry', params)


def _clear_completed(params):
    removed = core.STORE.clear_finished()
    core.sweep_cache()
    return {'removed': removed}


def _validate_rate_limit(value):
    """Normalise a yt-dlp --limit-rate value ('500K', '1.5M', plain bytes/s int).
    Empty/'0' means unlimited. Anything else is a validation error, never argv injection:
    the returned string is rebuilt from regex parts, not echoed."""
    if value is None or value == '':
        return ''
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError('Invalid rate limit')
    match = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([KMGT]?B?)?\s*', str(value), flags=re.IGNORECASE)
    if not match:
        raise ValueError('Invalid rate limit')
    number, unit = match.group(1), (match.group(2) or '')
    if float(number) == 0:
        return ''
    return number + unit.upper()


def _priority(params):
    priority = params.get('priority')
    if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 2:
        raise ValueError('Invalid priority')
    return {'job': core.STORE.set_priority(_job_id(params), priority)}


def _track_ref(params, key='id'):
    value = params.get(key)
    if not isinstance(value, str) or not JOB_ID.fullmatch(value):
        raise ValueError('Invalid track ID')
    return value


def _library_search(params):
    limit = params.get('limit', 50)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise ValueError('limit must be 1-200')
    query = params.get('q') or ''
    if not isinstance(query, str):
        raise ValueError('Invalid search query')
    filters = params.get('filters') or {}
    if not isinstance(filters, dict):
        raise ValueError('Invalid filters')
    allowed = {'artist', 'album', 'format', 'key', 'camelot', 'bpm_min', 'bpm_max'}
    filters = {k: v for k, v in filters.items() if k in allowed}
    return library_service.search_tracks(core.STORE, query=query, filters=filters,
                                         sort=params.get('sort') or 'added',
                                         limit=limit, cursor=params.get('cursor'))


def _library_get(params):
    track = library_service.get_track(core.STORE, _track_ref(params))
    if track is None:
        raise ValueError('Unknown track')
    return track


def _library_facets(params):
    return library_service.facets(core.STORE)


def _library_stats(params):
    return library_service.library_stats(core.STORE)


def _library_duplicates(params):
    return library_service.find_duplicates(core.STORE)


def _library_consistency(params):
    return library_service.consistency_report(core.STORE)


def _library_remove(params):
    if not core.STORE.track_delete(_track_ref(params)):
        raise ValueError('Unknown track')
    return {'removed': True}


def _playlists_list(params):
    return {'playlists': core.STORE.playlists_list()}


def _playlists_get(params):
    row = core.STORE.get_playlist(_track_ref(params, 'id'))
    if row is None:
        raise ValueError('Unknown playlist')
    if row['kind'] == 'smart':
        query = json.loads(row['query_json'] or '{}')
        result = _library_search({**query, 'limit': 200})
        row = {**row, 'tracks': result['tracks'], 'truncated': result['next_cursor'] is not None}
    return row


def _playlists_create(params):
    name = params.get('name')
    if not isinstance(name, str) or not name.strip() or len(name) > 120:
        raise ValueError('Invalid playlist name')
    kind = params.get('kind') or 'manual'
    if kind not in ('manual', 'smart'):
        raise ValueError('Invalid playlist kind')
    query_json = None
    if kind == 'smart':
        query = params.get('query') or {}
        if not isinstance(query, dict):
            raise ValueError('Invalid smart collection query')
        allowed = {'q', 'filters', 'sort', 'limit'}
        query = {k: v for k, v in query.items() if k in allowed}
        # Validate now (a bad saved search must not be creatable): run the shape checks
        # _library_search applies, via a dry parse of its validated fields.
        if query.get('filters') is not None and not isinstance(query['filters'], dict):
            raise ValueError('Invalid filters')
        if query.get('q') is not None and (not isinstance(query['q'], str) or len(query['q']) > 240):
            raise ValueError('Invalid smart collection query')
        if query.get('sort') is not None and query['sort'] not in ('added', 'title', 'bpm', 'duration'):
            raise ValueError('Invalid smart collection sort')
        if query.get('limit') is not None and (isinstance(query['limit'], bool)
                                                or not isinstance(query['limit'], int)
                                                or not 1 <= query['limit'] <= 200):
            raise ValueError('Invalid smart collection limit')
        query_json = json.dumps(query, ensure_ascii=False)
    return core.STORE.playlist_create(name.strip(), kind=kind, query_json=query_json)


def _playlists_delete(params):
    return {'deleted': core.STORE.playlist_delete(_track_ref(params, 'id'))}


def _playlists_add(params):
    return core.STORE.playlist_add(_track_ref(params, 'id'), _track_ref(params, 'track_id'))


def _playlists_remove(params):
    return core.STORE.playlist_remove_track(_track_ref(params, 'id'), _track_ref(params, 'track_id'))


# -- player media (Prompt 6): loopback streaming, lazily started --------------
# The pinned extension origin (manifest `key` derivation, extension_id.txt) is
# the only Origin the media server answers CORS for; the per-boot token gates
# every route regardless. No other caller can use this surface.
EXTENSION_ORIGIN = 'chrome-extension://lliokngbogdlnnjffdfgdjabpmjpobab'
_media_server = None
_media_lock = threading.Lock()


def _artwork_for(track_id):
    row = core.STORE.track_get(track_id)
    return core.extract_artwork(row) if row else None


def _ensure_media_server():
    global _media_server
    with _media_lock:
        if _media_server is None:
            server = media_mod.MediaServer(store_getter=lambda: core.STORE,
                                           output_getter=lambda: core.OUTPUT,
                                           extension_origin=EXTENSION_ORIGIN,
                                           artwork_provider=_artwork_for)
            _media_server = server
        _media_server.start()
        return _media_server


def _stop_media_server():
    global _media_server
    with _media_lock:
        if _media_server is not None:
            _media_server.stop()
            _media_server = None


def _media_session(params):
    server = _ensure_media_server()
    if params.get('rotate') is True:
        server.rotate_token()
    return {'base_url': server.base_url, 'token': server.token, 'boot_id': BOOT_ID}


def _intelligence_analyse(params):
    track = core.STORE.track_get(_track_ref(params))
    if track is None:
        raise ValueError('Unknown track')
    return intelligence.analyse_track(track, force=params.get('force') is True)


def _intelligence_report(params):
    track_id = _track_ref(params)
    if core.STORE.track_get(track_id) is None:
        raise ValueError('Unknown track')
    report = core.STORE.latest_analysis_report(track_id)
    if report is None:
        raise ValueError('No intelligence report yet; run deep analysis first')
    return report


def _media_peaks(params):
    track = core.STORE.track_get(_track_ref(params))
    if track is None:
        raise ValueError('Unknown track')
    try:
        return core.compute_peaks(track)
    except core.MissingTool as exc:
        raise ValueError(str(exc)) from None



def _studio_track(params, key='id'):
    track = core.STORE.track_get(_track_ref(params, key))
    if track is None:
        raise ValueError('Unknown track')
    return track


def _artwork_spec(params):
    spec = params.get('artwork') or {}
    if not isinstance(spec, dict):
        raise ValueError('Invalid artwork request')
    action = spec.get('action', 'keep')
    if action not in ('keep', 'remove', 'url', 'musicbrainz'):
        raise ValueError('Invalid artwork action')
    if action == 'url' and not (isinstance(spec.get('url'), str) and spec['url'].lower().startswith('https://')):
        raise ValueError('Artwork URL must be https')
    return {'action': action, **({'url': spec['url']} if action == 'url' else {})}


def _metadata_update(params):
    track = _studio_track(params)
    raw_fields = dict(params.get('fields') or {})
    # user_tags are library-only (never embedded in files): applied immediately.
    user_tags_present = 'user_tags' in raw_fields
    user_tags = raw_fields.pop('user_tags', None)
    if user_tags_present and user_tags is not None \
            and (not isinstance(user_tags, str) or len(user_tags) > 240):
        raise ValueError('Invalid user tags')
    fields = core.validate_metadata_fields(raw_fields)
    artwork = _artwork_spec(params)
    if not fields and artwork['action'] == 'keep' and not user_tags_present:
        raise ValueError('Nothing to update')
    if user_tags_present:
        cleaned = user_tags.strip() if isinstance(user_tags, str) else None
        core.STORE.track_put({**track, 'user_tags': cleaned or None})
    if not fields and artwork['action'] == 'keep':
        return {'job': None, 'user_tags_only': True}
    job = core.STORE.enqueue_side_job('retag', track, {'fields': fields, 'artwork': artwork})
    core.WAKE.set()
    return {'job': job}


def _metadata_batch(params):
    ids = params.get('ids')
    if not isinstance(ids, list) or not 1 <= len(ids) <= 100 \
            or not all(isinstance(i, str) and JOB_ID.fullmatch(i) for i in ids):
        raise ValueError('Invalid track list')
    fields = core.validate_metadata_fields(params.get('fields') or {})
    artwork = _artwork_spec(params)
    if not fields and artwork['action'] == 'keep':
        raise ValueError('Nothing to update')
    tracks = []
    for tid in ids:
        track = core.STORE.track_get(tid)
        if track is None:
            raise ValueError('Unknown track')
        tracks.append(track)
    batch_id = uuid.uuid4().hex
    jobs = [core.STORE.enqueue_side_job('retag', track,
                                        {'fields': fields, 'artwork': artwork, 'batch_id': batch_id})
            for track in tracks]
    core.WAKE.set()
    return {'batch_id': batch_id, 'jobs': jobs}


def _undo_fields(history_row):
    return {k: v for k, v in (history_row.get('before') or {}).items() if k in core.METADATA_FIELDS}


def _metadata_undo(params):
    track = _studio_track(params)
    history = core.STORE.latest_metadata_history(track['id'])
    if history is None:
        raise ValueError('No metadata change to undo')
    job = core.STORE.enqueue_side_job('retag', track, {'fields': _undo_fields(history),
                                                      'artwork': {'action': 'keep'}})
    core.WAKE.set()
    return {'job': job}


def _metadata_undo_batch(params):
    batch_id = params.get('batch_id')
    if not isinstance(batch_id, str) or not JOB_ID.fullmatch(batch_id):
        raise ValueError('Invalid batch ID')
    rows = core.STORE.metadata_history_for_batch(batch_id)
    if not rows:
        raise ValueError('Unknown batch')
    jobs = []
    for row in rows:
        track = core.STORE.track_get(row['track_id'])
        if track is None:
            continue
        jobs.append(core.STORE.enqueue_side_job('retag', track,
                                                {'fields': _undo_fields(row), 'artwork': {'action': 'keep'}}))
    if jobs:
        core.WAKE.set()
    return {'jobs': jobs}


def _metadata_artwork(params):
    track = _studio_track(params)
    job = core.STORE.enqueue_side_job('retag', track, {'fields': {}, 'artwork': _artwork_spec(params)})
    core.WAKE.set()
    return {'job': job}


def _metadata_parse_filename(params):
    filename, pattern = params.get('filename'), params.get('pattern')
    if not isinstance(filename, str) or not isinstance(pattern, str):
        raise ValueError('Invalid filename or pattern')
    return {'fields': core.parse_filename(filename, pattern)}


def _metadata_validate(params):
    track = _studio_track(params)
    issues = []
    if not track.get('title'):
        issues.append('Missing title')
    if not track.get('artist'):
        issues.append('Missing artist')
    if not track.get('album'):
        issues.append('Missing album')
    if track.get('year') is not None and not 1000 <= int(track['year']) <= 2999:
        issues.append('Year out of range')
    if track.get('bpm') is not None and not 30 <= float(track['bpm']) <= 300:
        issues.append('BPM out of range')
    if track.get('key_sig') and not core._KEY_RE.fullmatch(str(track['key_sig'])):
        issues.append('Malformed key signature')
    if track.get('key_sig') and track.get('camelot') and core.camelot_key(track['key_sig']) != track['camelot']:
        issues.append('Camelot code does not match key signature')
    if track.get('isrc') and not re.fullmatch(r'[A-Z]{2}[A-Z0-9]{3}\d{7}', str(track['isrc']).upper()):
        issues.append('ISRC format looks wrong')
    return {'track_id': track['id'], 'valid': not issues, 'issues': issues}


def _tracks_rename(params):
    track = _studio_track(params)
    template = params.get('template')
    if not isinstance(template, str):
        raise ValueError('Invalid filename template')
    core.render_filename_template(template, core._rename_values(track, core.Path(track['path'])))
    job = core.STORE.enqueue_side_job('rename', track, {'template': template})
    core.WAKE.set()
    return {'job': job}


def _audio_convert(params):
    track = _studio_track(params)
    fmt = params.get('format')
    if fmt not in ('wav', 'flac', 'mp3'):
        raise ValueError('Unsupported format; choose wav, flac or mp3')
    bitrate = params.get('bitrate_kbps')
    if bitrate is not None and (isinstance(bitrate, bool) or bitrate not in (128, 192, 256, 320)):
        raise ValueError('Invalid bitrate')
    job = core.STORE.enqueue_side_job('process', track,
                                      {'op': 'convert', 'format': fmt,
                                       'params': {'bitrate_kbps': bitrate} if bitrate else {}})
    core.WAKE.set()
    return {'job': job}


def _audio_process(params):
    track = _studio_track(params)
    op = params.get('op')
    if op not in ('normalize', 'limit', 'trim', 'cleanup'):
        raise ValueError('Unknown audio operation')
    raw = params.get('params') or {}
    if not isinstance(raw, dict):
        raise ValueError('Invalid processing parameters')
    clean = {}
    if op == 'limit':
        tp = raw.get('true_peak_dbtp', -1.5)
        if isinstance(tp, bool) or not isinstance(tp, (int, float)) or not -6.0 <= float(tp) <= 0.0:
            raise ValueError('Invalid true-peak ceiling')
        clean['true_peak_dbtp'] = float(tp)
    if op == 'trim':
        for key in ('leading', 'trailing'):
            if key in raw:
                if not isinstance(raw[key], bool):
                    raise ValueError('Invalid trim options')
                clean[key] = raw[key]
    job = core.STORE.enqueue_side_job('process', track, {'op': op, 'params': clean})
    core.WAKE.set()
    return {'job': job}


def _audio_restore_backup(params):
    track = _studio_track(params)
    job = core.STORE.enqueue_side_job('process', track, {'op': 'restore_backup', 'params': {}})
    core.WAKE.set()
    return {'job': job}



def _assistant_status(params):
    return ai_service.status()


def _assistant_configure(params):
    allowed = {'enabled', 'provider', 'endpoint', 'model', 'api_key'}
    return ai_service.configure({k: v for k, v in params.items() if k in allowed})


def _assistant_chat(params):
    return ai_service.chat(core.STORE, params.get('messages'), params.get('context'),
                           params.get('conversation_id'))


def _assistant_suggest(params):
    return ai_service.suggest(core.STORE, params.get('id'))


def _assistant_conversations(params):
    return {'conversations': core.STORE.assistant_conversations()}


def _assistant_conversation(params):
    cid = params.get('id')
    if not isinstance(cid, str) or not JOB_ID.fullmatch(cid):
        raise ValueError('Invalid conversation ID')
    row = core.STORE.assistant_conversation(cid)
    if row is None:
        raise ValueError('Unknown conversation')
    return row


def _assistant_delete_conversation(params):
    cid = params.get('id')
    if not isinstance(cid, str) or not JOB_ID.fullmatch(cid):
        raise ValueError('Invalid conversation ID')
    return {'deleted': core.STORE.assistant_conversation_delete(cid)}


def _dj_recommend(params):
    limit = params.get('limit', 10)
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError('Invalid limit')
    return library_service.dj_recommend(core.STORE, _track_ref(params), limit=limit)


def _dj_playlist(params):
    length = params.get('length', 12)
    if isinstance(length, bool) or not isinstance(length, int):
        raise ValueError('Invalid length')
    return library_service.dj_playlist(core.STORE, _track_ref(params), length=length)


def _stats_overview(params):
    days = params.get('days', 30)
    if isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 3650:
        raise ValueError('Invalid days range')
    return library_service.stats_overview(core.STORE, days=days)


# Service boundary registry: method -> handler(params) -> data. METHOD set parity
# with the extension whitelist is asserted at import and test-pinned end to end.
HANDLERS = {
    'health': _health,
    'diagnostics': _diagnostics,
    'jobs': _jobs,
    'status': _status,
    'preview': _preview,
    'enqueue': _enqueue,
    'cancel': _cancel,
    'retry': _retry,
    'clear': _clear_completed,
    'updatecheck': _updatecheck,
    'priority': _priority,
    'library.search': _library_search,
    'library.get': _library_get,
    'library.facets': _library_facets,
    'library.stats': _library_stats,
    'library.duplicates': _library_duplicates,
    'library.consistency': _library_consistency,
    'library.remove': _library_remove,
    'playlists.list': _playlists_list,
    'playlists.get': _playlists_get,
    'playlists.create': _playlists_create,
    'playlists.delete': _playlists_delete,
    'playlists.add': _playlists_add,
    'playlists.remove': _playlists_remove,
    'media.session': _media_session,
    'media.peaks': _media_peaks,
    'intelligence.analyse': _intelligence_analyse,
    'intelligence.report': _intelligence_report,
    'metadata.update': _metadata_update,
    'metadata.batch': _metadata_batch,
    'metadata.undo': _metadata_undo,
    'metadata.undo_batch': _metadata_undo_batch,
    'metadata.artwork': _metadata_artwork,
    'metadata.parse_filename': _metadata_parse_filename,
    'metadata.validate': _metadata_validate,
    'tracks.rename': _tracks_rename,
    'audio.convert': _audio_convert,
    'audio.process': _audio_process,
    'audio.restore_backup': _audio_restore_backup,
    'assistant.status': _assistant_status,
    'assistant.configure': _assistant_configure,
    'assistant.chat': _assistant_chat,
    'assistant.suggest': _assistant_suggest,
    'assistant.conversations': _assistant_conversations,
    'assistant.conversation': _assistant_conversation,
    'assistant.delete_conversation': _assistant_delete_conversation,
    'dj.recommend': _dj_recommend,
    'dj.playlist': _dj_playlist,
    'stats.overview': _stats_overview,
}
if set(HANDLERS) != METHODS:   # pragma: no cover - import-time invariant
    raise RuntimeError('Native handler registry drifted from METHODS')


def dispatch(method, params):
    if not isinstance(params, dict):
        raise ValueError('Expected JSON object parameters')
    handler = HANDLERS.get(method)
    if handler is None:
        raise ValueError('Unsupported native request')
    return handler(params)


def _request_fingerprint(method, params):
    body = {k: v for k, v in params.items() if k != 'request_id'}
    canonical = json.dumps({'method': method, 'params': body}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def dispatch_idempotent(method, params):
    """Run a mutating request at most once per (method, request_id) per host boot.

    The service worker mints one request_id per logical operation and reuses it
    across its retries, so a duplicate delivery after a disconnect/reconnect is
    answered from this cache instead of executing twice. Only successful
    results are cached: a validation error replays identically by construction,
    and caching failures could freeze a transient one. The cache is in-memory
    by design (it dies with the host boot) and bounded; durability of the
    *effect* (the queued job) lives in SQLite, as before.
    """
    if method not in MUTATING_METHODS or 'request_id' not in params:
        return dispatch(method, params)
    request_id = params.get('request_id')
    if not isinstance(request_id, str) or not REQUEST_ID.fullmatch(request_id):
        raise ValueError('Invalid request ID')
    key = (method, request_id)
    fingerprint = _request_fingerprint(method, params)
    while True:
        with _idempotent_lock:
            hit = _idempotent_cache.get(key)
            if hit is not None:
                if hit[0] != fingerprint:
                    raise ValueError('Request ID reused with different parameters')
                return copy.deepcopy(hit[1])
            event = _idempotent_inflight.get(key)
            if event is None:
                event = threading.Event()
                _idempotent_inflight[key] = event
                break      # we are the single flight; execute below outside the lock
        event.wait(timeout=120)   # a concurrent duplicate waits for the first execution
    try:
        result = dispatch(method, params)
    except BaseException:
        with _idempotent_lock:
            _idempotent_inflight.pop(key, None)
        event.set()
        raise
    with _idempotent_lock:
        _idempotent_cache[key] = (fingerprint, copy.deepcopy(result))
        while len(_idempotent_cache) > _IDEMPOTENT_CACHE_MAX:
            _idempotent_cache.popitem(last=False)
        _idempotent_inflight.pop(key, None)
    event.set()
    return result


_ERROR_CODES = {
    'Unknown command': 'unknown_method',
    'Unsupported native request': 'unknown_method',
    'Malformed message ID': 'malformed_request',
    'Malformed message': 'malformed_request',
    'Invalid job ID': 'invalid_job_id',
    'Unknown job': 'unknown_job',
    'Request ID reused with different parameters': 'request_id_conflict',
}


def _error_code(error):
    """Stable machine-readable code for a client-visible failure answer."""
    code = getattr(error, 'code', None)
    if isinstance(code, str) and code:
        return code
    text = str(error)
    if text in _ERROR_CODES:
        return _ERROR_CODES[text]
    if isinstance(error, KeyError):
        return 'not_found'
    return 'invalid_params'



def _try_lock(file):
    if os.name == 'nt':
        import msvcrt
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(file):
    file.seek(0)
    if os.name == 'nt':
        import msvcrt
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(file.fileno(), fcntl.LOCK_UN)


@contextmanager
def singleton_lock(path, wait=LOCK_WAIT_SECONDS):
    """One host per queue database.

    When the extension reconnects right after a disconnect, the previous host
    may still be shutting down, so wait briefly before giving up.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a+b') as file:
        file.seek(0, 2)
        if file.tell() == 0:
            file.write(b'0')
            file.flush()
        file.seek(0)
        started = time.monotonic()
        deadline = started + wait
        while True:
            try:
                _try_lock(file)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise RuntimeError('Another Brave Music Downloader helper is already running') from None
                time.sleep(LOCK_POLL_SECONDS)
        waited = time.monotonic() - started
        if waited > 1:
            core.LOG.info('Helper waited %.1f s for the previous helper to exit', waited)
        try:
            yield
        finally:
            _unlock(file)


CONTACT_INTERVAL = 15         # seconds between writes of the "the browser is talking to me" marker
_CONTACT_AT = [0.0]


def mark_contact(method):
    """Record that the browser (not setup's own health check) just talked to the helper.

    Setup waits for this to tell the user the extension is really connected. Nothing is written
    for setup's own round trips (they set BMD_NO_CONTACT_MARK), and a failure here is ignored:
    the marker is a convenience for the installer, never a reason to fail a request.
    """
    if os.environ.get('BMD_NO_CONTACT_MARK'):
        return
    now = time.time()
    if now - _CONTACT_AT[0] < CONTACT_INTERVAL:
        return
    _CONTACT_AT[0] = now
    try:
        paths.DATA_DIR.mkdir(parents=True, exist_ok=True)
        bmdfs.write_json_atomic(paths.CONTACT_FILE,
                                {'time': now, 'version': VERSION, 'method': method if method in METHODS else None})
    except OSError:
        pass


def run(input_stream, output_stream, contact=False):
    """Serve one native-messaging session.

    Fast methods run inline on the reader thread, preserving the historical
    reply ordering the queue protocol relies on. The slow methods
    (THREADED_METHODS: preview/diagnostics/updatecheck — network or subprocess
    bound, seconds to minutes) run on daemon worker threads so a `cancel`
    issued during one is answered at once instead of queuing behind it
    (RC-07). Replies are correlated by id by the client, so a threaded reply
    landing out of order is safe; frame writes are serialised by a lock.
    On peer EOF the session waits briefly for threaded replies already in
    flight rather than dropping them at the old helper's goodbye.
    """
    write_lock = threading.Lock()
    pending = set()
    pending_lock = threading.Lock()

    def send(answer):
        """Write one framed answer. Returns 'ok', 'big' (over the 1 MiB cap), or 'gone'."""
        try:
            with write_lock:
                write_packet(output_stream, answer)
            return 'ok'
        except ValueError:
            return 'big'
        except (BrokenPipeError, OSError):
            return 'gone'

    def finish(identifier, method, packet):
        try:
            if not isinstance(packet, dict):
                raise ValueError('Malformed message')
            params = packet.get('params', {})
            if isinstance(identifier, bool) or not isinstance(identifier, int) \
                    or not 0 <= identifier < 2 ** 31:
                raise ValueError('Malformed message ID')
            if method not in METHODS:
                raise ValueError('Unknown command')
            answer = {'id': identifier, 'ok': True, 'data': dispatch_idempotent(method, params)}
        except (ValueError, KeyError, TypeError) as error:
            answer = {'id': identifier if isinstance(identifier, int) else None, 'ok': False,
                      'code': _error_code(error),
                      'error': core._strip_url_queries(str(error))[:400]}
        except Exception:
            core.LOG.exception('Native request failed: %s', method if isinstance(method, str) else '?')
            answer = {'id': identifier if isinstance(identifier, int) else None, 'ok': False,
                      'code': 'internal', 'error': 'Native host internal error'}
        outcome = send(answer)
        if outcome == 'big':
            # The reply itself exceeds the 1 MiB frame cap (write_packet encodes first, so nothing
            # partial reached the pipe). Answer that one request with a small error instead of
            # letting the exception kill the host and every request still queued behind it.
            core.LOG.error('Native reply for %s too large to send; answering with an error',
                           method if isinstance(method, str) else '?')
            outcome = send({'id': identifier if isinstance(identifier, int) else None, 'ok': False,
                            'code': 'reply_too_large', 'error': 'Native reply too large to send.'})
        if outcome == 'gone':
            core.LOG.warning('Native pipe closed while replying to %s; ending session',
                             method if isinstance(method, str) else '?')
        return outcome

    def serve_threaded(identifier, method, packet):
        try:
            with _THREADED_SEMAPHORE:
                finish(identifier, method, packet)
        finally:
            with pending_lock:
                pending.discard(threading.current_thread())

    while True:
        try:
            packet = read_packet(input_stream)
        except BadMessage as error:
            # Recoverable malformed frame: stream stays in sync; the answer carries no id.
            if send({'id': None, 'ok': False, 'code': 'malformed_json', 'error': str(error)}) == 'gone':
                break   # peer gone mid-reply: clean disconnect, same as the main path
            continue
        except ProtocolError as error:
            core.LOG.warning('Native protocol error: %s', error)
            break
        if packet is None:
            break
        identifier = packet.get('id') if isinstance(packet, dict) else None
        method = packet.get('method') if isinstance(packet, dict) else None
        if contact and isinstance(packet, dict) and isinstance(identifier, int):
            mark_contact(method)
        if isinstance(method, str) and method in THREADED_METHODS \
                and isinstance(identifier, int) and not isinstance(identifier, bool):
            thread = threading.Thread(target=serve_threaded, args=(identifier, method, packet),
                                      daemon=True, name='bmd-request')
            with pending_lock:
                pending.add(thread)
            thread.start()
            continue
        if finish(identifier, method, packet) == 'gone':
            break
    # Peer left (EOF, framing error, or broken pipe): give threaded replies a
    # brief grace to land, then end the session as before. Fast-lane replies
    # were already written inline, so nothing completed is lost past this bound.
    deadline = time.monotonic() + 5
    while True:
        with pending_lock:
            threads = list(pending)
        if not threads or time.monotonic() >= deadline:
            break
        for thread in threads:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))



def installer_busy():
    """True while Setup/Uninstall is running (its lock names a live process).

    The browser restarts a dropped helper within seconds; a helper that started mid-install would hold
    files open and make the folder swap fail, so it declines until setup is done.
    """
    if os.environ.get('BMD_ALLOW_DURING_INSTALL'):
        return False
    lock = paths.INSTALL_ROOT / '.install.lock'
    try:
        pid = int(lock.read_text().strip() or 0)
        # Phase 3: window widened from 30 min to 4 h - a slow-network install downloads
        # for longer than that, and a respawned helper mid-swap can hold app files open.
        # A dead pid still reads as not-busy immediately; the bound only limits how long
        # a reused pid can false-positive (until the lock file is next cleaned up).
        return time.time() - lock.stat().st_mtime < 14400 and bmdfs.pid_alive(pid)
    except (OSError, ValueError):
        return False


def main():
    if installer_busy():
        print('Brave Music Downloader setup is running; the helper starts again afterwards.', file=sys.stderr)
        return 3
    try:
        paths.ensure_dirs()
        core.setup_logging()
        core.LOG.info('Helper %s starting (pid %d)', VERSION, os.getpid())
        with singleton_lock(paths.LOCK_FILE):
            core.open_store()
            threading.Thread(target=core.maintenance_loop, daemon=True, name='bmd-maintenance').start()
            threading.Thread(target=core.watchdog_loop, daemon=True, name='bmd-watchdog').start()
            threading.Thread(target=core.worker_loop, daemon=True, name='wav-native-worker').start()
            try:
                run(sys.stdin.buffer, sys.stdout.buffer, contact=True)
            finally:
                with core.ACTIVE_LOCK:
                    processes = list(core.ACTIVE.values())
                for proc in processes:
                    core.kill_process(proc)
                _stop_media_server()        # loopback player service dies with the session
                core.shutdown_store()       # passive WAL checkpoint (Stage E)
                core.WORKER_STOP.set()      # the worker exits after its current job
                core.WAKE.set()
    except Exception as exc:
        core.LOG.exception('Native host fatal')
        print('Native host fatal: ' + repr(exc), file=sys.stderr)
        return 1
    core.LOG.info('Helper stopped')
    return 0


if __name__ == '__main__':
    sys.exit(main())
