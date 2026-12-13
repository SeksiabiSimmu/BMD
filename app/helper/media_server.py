"""Loopback media streaming for the extension player (BMD 3.0, Prompt 6).

Serves exactly two route families to the one pinned extension origin:
    GET|HEAD /media/<track_id>?t=<token>     audio bytes of an indexed track
    GET|HEAD /artwork/<track_id>?t=<token>   extracted cover JPEG (or 204)

Security shape (the whole point of this module):
- binds 127.0.0.1 only, ephemeral port (never a fixed/guessable port);
- a per-boot 256-bit token gates every route (constant-time compare, rotated
  on demand); wrong/absent token and unknown track both answer 404 (no oracle);
- a present-but-foreign Origin is refused 403; CORS is granted only to the
  pinned extension origin;
- files come only from tracks-index rows whose resolved path is strictly
  inside the configured output root and is not a symlink/junction;
- no directory listing, no other routes, no range beyond single-range.

The server is started lazily by native_host on the first `media.session`
call and stopped when the host session ends. It holds no state beyond the
token; all resolution goes through the store getters injected at start.
"""
import hmac
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import bmdfs

TRACK_ID = re.compile(r'^[0-9a-f]{32}$')
_CONTENT_TYPES = {'.wav': 'audio/wav', '.flac': 'audio/flac', '.mp3': 'audio/mpeg'}
_CHUNK = 1024 * 256


class MediaServer:
    def __init__(self, store_getter, output_getter, extension_origin, artwork_provider=None):
        self._store = store_getter
        self._output = output_getter
        self._origin = extension_origin
        self._artwork = artwork_provider
        self.token = secrets.token_hex(32)
        self._server = None
        self._thread = None

    @property
    def base_url(self):
        return f'http://127.0.0.1:{self._server.server_address[1]}' if self._server else None

    def rotate_token(self):
        self.token = secrets.token_hex(32)
        return self.token

    def start(self):
        if self._server is not None:
            return self.base_url
        outer = self

        class Handler(BaseHTTPRequestHandler):
            server_version = 'BMDMedia/1'
            protocol_version = 'HTTP/1.1'

            def log_message(self, fmt, *args):   # keep stdout/stderr clean; host logs via exceptions only
                pass

            # -- helpers -------------------------------------------------
            def _refuse(self, code):
                self.send_response(code)
                self.send_header('Content-Length', '0')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()

            def _origin_ok(self):
                origin = self.headers.get('Origin')
                if origin is None:
                    return True   # non-browser local caller; the token still gates
                return origin == outer._origin

            def _cors(self):
                if self.headers.get('Origin') == outer._origin:
                    self.send_header('Access-Control-Allow-Origin', outer._origin)
                    self.send_header('Access-Control-Allow-Methods', 'GET, HEAD')
                    self.send_header('Access-Control-Allow-Headers', 'Range')
                    self.send_header('Vary', 'Origin')

            def _authorized(self, query):
                given = (query.get('t') or [''])[0]
                # Bytes on both sides: compare_digest raises TypeError on a
                # non-ASCII str token (e.g. ?t=%C3%A9), which would drop the
                # connection instead of answering the designed token-free 404.
                return hmac.compare_digest(given.encode('utf-8', 'replace'), outer.token.encode())

            def _track_path(self, track_id):
                if not TRACK_ID.fullmatch(track_id or ''):
                    return None
                store = outer._store()
                if store is None:
                    return None
                row = store.track_get(track_id)
                if row is None:
                    return None
                path = Path(row['path'])
                root = Path(outer._output())
                if bmdfs.is_link(str(path)) or not bmdfs.is_within(path, root):
                    return None
                return path if path.is_file() else None

            # -- verbs ----------------------------------------------------
            def do_GET(self):
                self._handle(head_only=False)

            def do_HEAD(self):
                self._handle(head_only=True)

            def _handle(self, head_only):
                if not self._origin_ok():
                    return self._refuse(403)
                parsed = urlparse(self.path)
                route = re.fullmatch(r'/(media|artwork)/([0-9a-f]{32})', parsed.path or '')
                if route is None:
                    return self._refuse(404)
                if not self._authorized(parse_qs(parsed.query)):
                    return self._refuse(404)
                kind, track_id = route.group(1), route.group(2)
                if kind == 'artwork':
                    return self._artwork_route(track_id, head_only)
                path = self._track_path(track_id)
                if path is None:
                    return self._refuse(404)
                self._file_route(path, head_only)

            def _artwork_route(self, track_id, head_only):
                data = outer._artwork(track_id) if outer._artwork else None
                if not data:
                    return self._refuse(204)
                self.send_response(200)
                self._cors()
                self.send_header('Content-Type', 'image/jpeg')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Cache-Control', 'private, max-age=3600')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                if not head_only:
                    self.wfile.write(data)

            def _file_route(self, path, head_only):
                size = path.stat().st_size
                start, end, status = 0, size - 1, 200
                range_header = self.headers.get('Range') or ''
                match = re.fullmatch(r'bytes=(\d{1,12})?-(\d{1,12})?', range_header.strip())
                if range_header.strip() and not match:
                    # Malformed or absurdly long range digits: refuse, never guess.
                    self.send_response(416)
                    self.send_header('Content-Range', f'bytes */{size}')
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                if match and (match.group(1) or match.group(2)):
                    status = 206
                    if not match.group(1):
                        suffix = int(match.group(2))
                        start = max(0, size - suffix)
                    else:
                        start = int(match.group(1))
                        end = int(match.group(2)) if match.group(2) else size - 1
                    end = min(end, size - 1)
                    if start > end or start >= size:
                        self.send_response(416)
                        self.send_header('Content-Range', f'bytes */{size}')
                        self.send_header('Content-Length', '0')
                        self.end_headers()
                        return
                length = end - start + 1 if size else 0
                self.send_response(status)
                self._cors()
                self.send_header('Content-Type', _CONTENT_TYPES.get(path.suffix.lower(), 'application/octet-stream'))
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Content-Length', str(length))
                if status == 206:
                    self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                if head_only or not length:
                    return
                with open(path, 'rb') as fh:
                    fh.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = fh.read(min(_CHUNK, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)

        self._server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name='bmd-media')
        self._thread.start()
        return self.base_url

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
            self._thread = None
