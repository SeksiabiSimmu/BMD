"""Protocol v2 contract tests (Prompt 4): negotiation, structured error codes,
request_id idempotency, the threaded slow lane, and host restart/reconnect.

Runs in-process against the real store (test_app.Base) plus one genuine
subprocess restart test driving the shipped native_host.py over real pipes.
"""
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (puts app/helper + tests on sys.path, for strict_mode)
from test_app import Base, frame, read_frames  # support.py puts app/helper on sys.path first

import helper
import native_host

HELPER_DIR = Path(__file__).resolve().parents[1] / 'app' / 'helper'
RID1 = 'a1' * 16
VID = 'abcdefghijk'


class TalkMixin:
    def talk(self, *messages, raw=b''):
        data = b''.join(frame(m) for m in messages) + raw
        out = io.BytesIO()
        native_host.run(io.BytesIO(data), out)
        return read_frames(out.getvalue())


class NegotiationTests(TalkMixin, Base):
    def test_no_range_offered_means_protocol_1_exactly_as_before(self):
        reply = self.talk({'id': 1, 'method': 'health'})[0]
        self.assertTrue(reply['ok'])
        self.assertEqual(reply['data']['protocol'], 1)
        self.assertNotIn('idempotent_requests', reply['data']['features'])

    def test_range_1_to_2_negotiates_2_with_capabilities(self):
        reply = self.talk({'id': 1, 'method': 'health',
                           'params': {'protocol_min': 1, 'protocol_max': 2, 'client_version': 'test'}})[0]
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(reply['data']['protocol'], 2)
        self.assertEqual(reply['data']['protocols_supported'], [1, 2])
        self.assertIn('idempotent_requests', reply['data']['features'])
        self.assertIn('structured_errors', reply['data']['features'])
        self.assertEqual(reply['data']['client_version'], 'test')
        self.assertTrue(reply['data']['boot_id'])

    def test_future_max_is_clamped_not_refused(self):
        reply = self.talk({'id': 1, 'method': 'health', 'params': {'protocol_max': 99}})[0]
        self.assertEqual(reply['data']['protocol'], 2)

    def test_no_overlap_is_protocol_incompatible_not_a_silent_downgrade(self):
        reply = self.talk({'id': 1, 'method': 'health', 'params': {'protocol_min': 3, 'protocol_max': 4}})[0]
        self.assertFalse(reply['ok'])
        self.assertEqual(reply['code'], 'protocol_incompatible')

    def test_invalid_ranges_are_invalid_params(self):
        for params in ({'protocol_min': True}, {'protocol_min': 0}, {'protocol_min': 2, 'protocol_max': 1},
                       {'protocol_max': '2'}):
            reply = self.talk({'id': 1, 'method': 'health', 'params': params})[0]
            self.assertFalse(reply['ok'], params)
            self.assertEqual(reply['code'], 'invalid_params', params)


class CompatibilityAgreementTests(TalkMixin, Base):
    """The extension/helper compatibility definition must agree on BOTH sides.

    Regression: BMD 3.0.0 shipped with common.js hostAcceptable requiring the
    *negotiated* protocol >= 2, while native_host answers protocol 1 whenever
    the caller offered no range (a service worker left over from the upgrade).
    A perfectly matching "3.0.0" helper was therefore reported as
    "The installed helper is incompatible: 3.0.0" and setup repair (which
    reinstalls the same helper) could never fix it. These tests drive REAL
    _health replies through the REAL hostAcceptable, and pin the protocol
    constants equal across background.js, common.js and native_host.py.
    """

    ROOT = Path(__file__).resolve().parents[1]

    def _host_acceptable(self, replies):
        node = shutil.which('node')
        if not node:
            if support.strict_mode():
                self.fail('node is not installed (BMD_TEST_STRICT=1)')
            self.skipTest('node is not installed')
        script = (
            "const c = require(process.argv[1] + '/common.js');"
            "let d='';process.stdin.on('data',(x)=>d+=x).on('end',()=>"
            "process.stdout.write(JSON.stringify(JSON.parse(d).map(c.hostAcceptable))));"
        )
        run = subprocess.run([node, '-e', script, str(self.ROOT / 'app' / 'extension')],
                             input=json.dumps(replies), capture_output=True, text=True,
                             check=True, timeout=60)
        return json.loads(run.stdout)

    def test_real_health_replies_are_acceptable_ranged_and_unranged(self):
        unranged = self.talk({'id': 1, 'method': 'health', 'params': {}})[0]
        ranged = self.talk({'id': 1, 'method': 'health',
                            'params': {'protocol_min': 1, 'protocol_max': 2, 'client_version': '3.0.0'}})[0]
        self.assertTrue(unranged['ok'] and ranged['ok'], (unranged, ranged))
        # The trigger shape, pinned: no range offered -> protocol 1, version
        # 3.0.0, capability list still advertising protocol 2.
        self.assertEqual(unranged['data']['protocol'], 1)
        self.assertEqual(unranged['data']['version'], native_host.VERSION)
        self.assertEqual(unranged['data']['protocols_supported'],
                         list(range(native_host.PROTOCOL_MIN, native_host.PROTOCOL_MAX + 1)))
        self.assertEqual(self._host_acceptable([unranged['data'], ranged['data']]), [True, True])

    def test_protocol_constants_agree_across_the_boundary(self):
        common = (self.ROOT / 'app' / 'extension' / 'common.js').read_text(encoding='utf-8')
        worker = (self.ROOT / 'app' / 'extension' / 'background.js').read_text(encoding='utf-8')
        required = int(re.search(r'const HOST_PROTOCOL_REQUIRED = (\d+);', common).group(1))
        offered = int(re.search(r'const HOST_PROTOCOL_OFFERED_MAX = (\d+);', common).group(1))
        worker_max = int(re.search(r'const PROTOCOL_MAX = (\d+);', worker).group(1))
        self.assertEqual(required, native_host.PROTOCOL_MAX)
        self.assertEqual(offered, worker_max)
        self.assertEqual(worker_max, native_host.PROTOCOL_MAX)
        # The version floor in hostAcceptable is the 3.0 generation: the helper's
        # own VERSION major must be the floor generation (or later).
        self.assertGreaterEqual(int(native_host.VERSION.split('.')[0]), 3)


class ErrorCodeTests(TalkMixin, Base):
    def test_unknown_method_code(self):
        reply = self.talk({'id': 1, 'method': 'rm -rf'})[0]
        self.assertEqual((reply['ok'], reply['code']), (False, 'unknown_method'))

    def test_invalid_job_id_code(self):
        reply = self.talk({'id': 1, 'method': 'cancel', 'params': {'id': '../x'}})[0]
        self.assertEqual(reply['code'], 'invalid_job_id')

    def test_malformed_id_code_and_null_id(self):
        reply = self.talk({'id': True, 'method': 'health'})[0]
        self.assertEqual(reply['code'], 'malformed_request')

    def test_non_dict_frame_is_malformed_not_internal(self):
        # F5 regression: a well-framed JSON list must answer malformed_request
        # with a null id, not an internal error with an exception traceback.
        with self.assertNoLogs(helper.LOG, level='ERROR'):
            replies = self.talk([1, 2, 3])
        self.assertEqual(len(replies), 1, replies)
        self.assertIsNone(replies[0]['id'])
        self.assertEqual(replies[0]['code'], 'malformed_request')

    def test_internal_error_code_hides_exception_text(self):
        with mock.patch.object(native_host, 'dispatch', side_effect=RuntimeError('secret path /x')):
            reply = self.talk({'id': 1, 'method': 'health'})[0]
        self.assertEqual(reply['code'], 'internal')
        self.assertNotIn('secret path', reply['error'])


class IdempotencyTests(TalkMixin, Base):
    def setUp(self):
        super().setUp()
        native_host._idempotent_cache.clear()

    def _enqueue_params(self, rid=RID1):
        return {'format': 'wav', 'metadata': True, 'normalize': False, 'request_id': rid,
                'items': [{'id': VID, 'title': 'T'}]}

    def test_duplicate_delivery_executes_once(self):
        params = self._enqueue_params()
        first, second = self.talk({'id': 1, 'method': 'enqueue', 'params': params},
                                  {'id': 2, 'method': 'enqueue', 'params': params})
        self.assertTrue(first['ok'] and second['ok'], (first, second))
        self.assertEqual(first['data'], second['data'], 'the replay is answered from the cache, same job ids')
        self.assertEqual(len(first['data']['added']), 1)
        self.assertEqual(self.store.counts().get('queued', 0) + self.store.counts().get('running', 0), 1)

    def test_dispatch_is_called_once_per_request_id(self):
        calls = []
        real = native_host.dispatch

        def counting(method, params):
            calls.append(method)
            return real(method, params)

        with mock.patch.object(native_host, 'dispatch', side_effect=counting):
            native_host.dispatch_idempotent('enqueue', self._enqueue_params())
            native_host.dispatch_idempotent('enqueue', self._enqueue_params())
        self.assertEqual(calls, ['enqueue'])

    def test_request_id_reuse_with_different_params_conflicts(self):
        native_host.dispatch_idempotent('enqueue', self._enqueue_params())
        other = self._enqueue_params()
        other['items'] = [{'id': 'zyxwvutsrq1'[::-1][:11], 'title': 'U'}]
        with self.assertRaises(ValueError) as ctx:
            native_host.dispatch_idempotent('enqueue', other)
        self.assertEqual(native_host._error_code(ctx.exception), 'request_id_conflict')

    def test_invalid_request_id_rejected(self):
        with self.assertRaises(ValueError):
            native_host.dispatch_idempotent('enqueue', self._enqueue_params(rid='short'))

    def test_read_only_methods_are_never_cached(self):
        calls = []
        real = native_host.dispatch

        def counting(method, params):
            calls.append(method)
            return real(method, params)

        with mock.patch.object(native_host, 'dispatch', side_effect=counting):
            native_host.dispatch_idempotent('health', {'request_id': RID1})
            native_host.dispatch_idempotent('health', {'request_id': RID1})
        self.assertEqual(calls, ['health', 'health'])


class ThreadedLaneTests(TalkMixin, Base):
    def test_cancel_is_answered_while_preview_is_still_running(self):
        # RC-07: preview occupies the slow lane; cancel (fast lane) must not queue
        # behind it. The patched dispatch sleeps inside preview only.
        job_id = self.enqueue(VID)
        real = native_host.dispatch

        def slow_preview(method, params):
            if method == 'preview':
                time.sleep(1.5)
                return {'title': 'slow', 'items': [], 'count': 0}
            return real(method, params)

        with mock.patch.object(native_host, 'dispatch', side_effect=slow_preview):
            replies = self.talk({'id': 1, 'method': 'preview', 'params': {'url': 'https://example.invalid/x'}},
                                {'id': 2, 'method': 'cancel', 'params': {'id': job_id}})
        by_id = {r['id']: r for r in replies}
        self.assertEqual([r['id'] for r in replies], [2, 1],
                         'cancel reply lands before the slow preview reply')
        self.assertTrue(by_id[2]['ok'] and by_id[1]['ok'], replies)


class ReconnectTests(TalkMixin, Base):
    def test_job_state_survives_store_reopen_and_reconciles(self):
        # Host restart in-process: close the DB, reopen the same file, and the
        # extension reconstructs state from `jobs` exactly as after a reconnect.
        job_id = self.enqueue(VID)
        self.store.close()
        self.store = helper.open_store(self.tmp / 'queue.sqlite3')
        reply = self.talk({'id': 1, 'method': 'status', 'params': {'id': job_id}})[0]
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(reply['data']['id'], job_id)
        self.assertIn(reply['data']['state'], ('queued', 'running', 'error', 'retrying'))


class SubprocessRestartTests(unittest.TestCase):
    """Drive the real native_host.py over pipes; kill it; restart it; the queued
    job and the negotiated protocol must both be there afterwards."""

    def _spawn(self, env, cwd):
        return subprocess.Popen(
            [sys.executable, str(HELPER_DIR / 'native_host.py')],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=str(cwd), env=env)

    @staticmethod
    def _read_exact(stream, count):
        chunks = []
        while count:
            chunk = stream.read(count)
            if not chunk:
                raise EOFError('host closed the pipe')
            chunks.append(chunk)
            count -= len(chunk)
        return b''.join(chunks)

    def _rpc(self, proc, message):
        proc.stdin.write(frame(message))
        proc.stdin.flush()
        header = self._read_exact(proc.stdout, 4)
        (size,) = struct.unpack('<I', header)
        return json.loads(self._read_exact(proc.stdout, size).decode('utf-8'))

    def test_state_survives_a_real_process_restart(self):
        import tempfile
        # ignore_cleanup_errors: a transient Windows holder (AV/indexer) can briefly
        # keep native-host.lock open after the host exits; assertions above are unaffected.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            root = Path(td)
            env = dict(os.environ)
            env.update({
                'BMD_DATA_DIR': str(root / 'data'), 'BMD_OUTPUT': str(root / 'out'),
                'BMD_INSTALL_ROOT': str(root / 'install'), 'BMD_APP_ROOT': str(HELPER_DIR.parent),
                'BMD_NO_CONTACT_MARK': '1', 'PYTHONUTF8': '1', 'PYTHONDONTWRITEBYTECODE': '1',
            })
            for key in list(env):
                if key.startswith('PYTHON') and key not in ('PYTHONUTF8', 'PYTHONDONTWRITEBYTECODE'):
                    del env[key]
            proc = self._spawn(env, root)
            try:
                boot1 = self._rpc(proc, {'id': 1, 'method': 'health',
                                         'params': {'protocol_min': 1, 'protocol_max': 2}})
                self.assertEqual(boot1['data']['protocol'], 2)
                enq = self._rpc(proc, {'id': 2, 'method': 'enqueue', 'params': {
                    'format': 'wav', 'metadata': True, 'normalize': False,
                    'items': [{'id': VID, 'title': 'Restarted'}]}})
                self.assertTrue(enq['ok'], enq)
                job_id = enq['data']['added'][0]
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        stream.close()
                    except Exception:
                        pass
            proc = self._spawn(env, root)
            try:
                boot2 = self._rpc(proc, {'id': 1, 'method': 'health',
                                         'params': {'protocol_min': 1, 'protocol_max': 2}})
                self.assertEqual(boot2['data']['protocol'], 2)
                self.assertNotEqual(boot1['data']['boot_id'], boot2['data']['boot_id'],
                                    'a new host boot is identifiable as such')
                status = self._rpc(proc, {'id': 2, 'method': 'status', 'params': {'id': job_id}})
                self.assertTrue(status['ok'], status)
                self.assertEqual(status['data']['id'], job_id)
            finally:
                proc.terminate()
                proc.wait(timeout=10)
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        stream.close()
                    except Exception:
                        pass


if __name__ == '__main__':
    unittest.main()
