'use strict';
// Simulates the browser around the real service worker (app/extension/background.js).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SOURCE = fs.readFileSync(path.join(__dirname, '..', '..', 'app', 'extension', 'background.js'), 'utf8');
const EXT = 'chrome-extension://ext-id/';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function harness(options = {}) {
  const h = { ports: [], badge: [], listeners: {}, sent: [], notices: [], warnings: [] };
  function makePort() {
    const port = {
      posted: [], connected: true, answered: undefined,
      onMessage: { addListener(fn) { port.deliver = fn; } },
      onDisconnect: { addListener(fn) { port.drop = (reason) => { port.connected = false; chrome.runtime.lastError = reason ? { message: reason } : undefined; fn(); chrome.runtime.lastError = undefined; }; } },
      postMessage(message) {
        if (!port.connected) throw new Error('Attempting to use a disconnected port object');
        port.posted.push(message);
        h.sent.push(message);
        h.behave(port, message);
      },
      disconnect() { port.connected = false; },
    };
    return port;
  }
  const chrome = {
    runtime: {
      id: 'ext-id', lastError: undefined,
      getURL: (p) => EXT + String(p).replace(/^\//, ''),
      connectNative() { const port = makePort(); h.ports.push(port); return port; },
      onInstalled: { addListener(fn) { h.listeners.installed = fn; } },
      onStartup: { addListener(fn) { h.listeners.startup = fn; } },
      onMessage: { addListener(fn) { h.listeners.message = fn; } },
    },
    alarms: { get: async () => true, create: async () => {}, onAlarm: { addListener(fn) { h.listeners.alarm = fn; } } },
    storage: { local: { get: async () => (options.storage || {}), set: async () => {} } },
    contextMenus: {
      removeAll(cb) { cb && cb(); },
      // As in the browser, the callback runs on a later tick, with runtime.lastError set for that call only.
      create(item, cb) { (h.menuItems = h.menuItems || []).push(item); if (cb) queueMicrotask(cb); },
      onClicked: { addListener(fn) { h.listeners.menu = fn; } },
    },
    commands: { onCommand: { addListener(fn) { h.listeners.command = fn; } } },
    notifications: { create: async (id, notice) => { h.notices.push({ id, ...notice }); } },
    action: { setBadgeText: async (v) => { h.badge.push(v.text); }, setBadgeBackgroundColor: async () => {} },
    tabs: { query: async () => [] },
  };
  // Default behaviour: answer every request successfully.
  h.behave = options.behave || ((port, message) => {
    const data = message.method === 'jobs' ? { jobs: [], counts: { queued: 2, running: 1 }, next_cursor: null } : { ok: true, version: '2.5.0' };
    queueMicrotask(() => port.deliver({ id: message.id, ok: true, data }));
  });
  h.delays = [];
  h.timers = [];   // captured timer callbacks, so a test can fire a hung request's timeout without waiting
  const spyTimeout = (fn, ms, ...rest) => { h.delays.push(ms); const id = setTimeout(fn, ms, ...rest); h.timers.push({fn, ms, id}); return id; };
  // The service worker arms a keep-alive interval while a request is in flight (SW-idle guard):
  // record it instead of running it, so tests can assert it exists and is cleared on settle.
  h.keepalives = []; h.keepalivesCleared = [];
  const spyInterval = (fn, ms) => { const id = 900000 + h.keepalives.length; h.keepalives.push({fn, ms, id}); return id; };
  const spyClearInterval = (id) => { h.keepalivesCleared.push(id); };
  const quietConsole = { ...console, warn: (...args) => h.warnings.push(args.join(' ')) };
  const context = vm.createContext({ chrome, URL, setTimeout: spyTimeout, clearTimeout, setInterval: spyInterval, clearInterval: spyClearInterval, Date, console: quietConsole, queueMicrotask,
    importScripts: (p) => vm.runInContext(fs.readFileSync(path.join(__dirname, '..', '..', 'app', 'extension', p), 'utf8'), context) });
  vm.runInContext(SOURCE, context);
  // A chrome.storage.local that behaves like the real one (reads see earlier writes), for the tests
  // that look at what the worker recorded. options.storage is the content before the worker starts.
  h.storeWrites = [];
  h.realStorage = async () => {
    const stored = { ...(options.storage || {}) };
    chrome.storage.local.get = async (key) => ({ [key]: stored[key] });
    chrome.storage.local.set = async (value) => { Object.assign(stored, value); h.storeWrites.push(value); };
    return stored;
  };
  h.rpc = (method, params = {}, sender) => new Promise((resolve) => {
    const keep = h.listeners.message({ type: 'BMD_RPC', method, params },
      sender || { id: 'ext-id', url: EXT + 'dashboard.html' }, resolve);
    if (keep !== true) resolve('rejected');
  });
  h.count = (method) => h.sent.filter((m) => m.method === method).length;
  h.chrome = chrome;
  h.context = context;            // the script's global: its top-level functions can be probed directly
  return h;
}
const JOB_ID = 'a'.repeat(32);
const VIDEO_PAGE = 'https://www.youtube.com/watch?v=abcdefghijk';
const enqueueAnswer = { added: [JOB_ID], duplicate: [], existing: [] };

test('only the popup and dashboard may use the native bridge', async () => {
  const h = harness();
  await sleep(20);
  const before = h.sent.length;
  const intruders = [
    { id: 'ext-id', url: 'https://www.youtube.com/watch?v=abcdefghijk', tab: {} },
    { id: 'other-ext', url: EXT + 'dashboard.html' },
    { id: 'ext-id', url: EXT + 'evil.html' },
    { id: 'ext-id', url: 'https://evil.example/dashboard.html' },
    { id: 'ext-id', url: 'chrome-extension://other/dashboard.html' },
    { id: 'ext-id', url: undefined },
  ];
  for (const sender of intruders) assert.equal(await h.rpc('jobs', {}, sender), 'rejected', JSON.stringify(sender));
  assert.equal(h.sent.length, before, 'nothing reached the helper');
  for (const url of [EXT + 'popup.html', EXT + 'dashboard.html#queue', EXT + 'dashboard.html?x=1']) {
    assert.equal((await h.rpc('health', {}, { id: 'ext-id', url })).ok, true, url);
  }
});

test('requests are routed with ids, params and results; unknown operations never reach the helper', async () => {
  const h = harness();
  await sleep(20);
  const reply = await h.rpc('jobs', { limit: 10, cursor: 'abc', state: 'done' });
  assert.equal(reply.ok, true);
  const posted = h.sent.filter((m) => m.method === 'jobs').pop();
  assert.deepEqual(posted.params, { limit: 10, cursor: 'abc', state: 'done' });
  assert.ok(Number.isInteger(posted.id));
  const bad = await h.rpc('format_disk');
  assert.equal(bad.ok, false);
  assert.equal(h.count('format_disk'), 0);
  h.behave = (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: false, error: 'Unknown job' }));
  const failed = await h.rpc('status', { id: 'x' });
  assert.deepEqual([failed.ok, failed.error], [false, 'Unknown job']);
});

test('read-only requests are retried once on a fresh connection after a disconnect', async () => {
  let first = true;
  const h = harness({ behave: (port, m) => {
    if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
    if (first) { first = false; queueMicrotask(() => port.drop('Native host has exited.')); }
    else queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { jobs: [{ id: 'j' }], counts: {} } }));
  } });
  await sleep(20);
  const result = await h.rpc('jobs');
  assert.equal(result.ok, true);
  assert.equal(result.data.jobs.length, 1);
  assert.equal(h.count('jobs'), 2, 'sent exactly twice: original + one retry');
  assert.ok(h.ports.length >= 2, 'a new port was opened');
});

test('read-only retry is limited to one attempt', async () => {
  const h = harness({ behave: (port, m) => {
    if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
    queueMicrotask(() => port.drop('Native host has exited.'));
  } });
  await sleep(20);
  const result = await h.rpc('jobs');
  assert.equal(result.ok, false);
  assert.match(result.error, /exited|repair/);
  assert.equal(h.count('jobs'), 2);
  await sleep(600);
  assert.equal(h.count('jobs'), 2, 'nothing keeps replaying in the background');
});

test('state-changing requests get one idempotent retry and then report an unknown outcome', async () => {
  // The helper makes enqueue/cancel/retry/clear idempotent (enqueue dedups per video and by
  // existing file; the others act on known states), so exactly one replay after a disconnect
  // rescues the request that was lost while the previous helper was shutting down. When the
  // replay also dies without an answer, the outcome of the first send is unknowable and is
  // reported as such — never silently re-sent again.
  for (const method of ['enqueue', 'cancel', 'retry', 'clear']) {
    const h = harness({ behave: (port, m) => {
      if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
      queueMicrotask(() => port.drop('Native host has exited.'));
    } });
    await sleep(20);
    const result = await h.rpc(method, { id: 'a'.repeat(32), url: 'https://youtu.be/abcdefghijk' });
    assert.equal(result.ok, false, method);
    assert.equal(result.ambiguous, true, method);
    assert.match(result.error, /before confirming/);
    await sleep(2000);                                  // longer than the one mutating retry pause
    assert.equal(h.count(method), 2, `${method} was sent exactly twice: original + one retry, no more`);
  }
});

test('a mutating request no helper ever answered is reported as not sent, not unknown', async () => {
  // No connection ever answers (helpers die unanswering, or none is installed at all):
  // postMessage accepts the frames, but nothing was ever read. After the bounded replays
  // the outcome is known - nothing happened - so the report is the not-sent repair hint,
  // not the unknown-outcome warning an answered connection keeps (test above).
  const h = harness({ behave: (port) => queueMicrotask(() => port.drop('Native host has exited.')) });
  await sleep(1200);   // let the warm-up's 1 s dial back-off lapse
  const result = await h.rpc('enqueue', { url: 'https://youtu.be/abcdefghijk' });
  assert.equal(result.ok, false, JSON.stringify(result));
  assert.notEqual(result.ambiguous, true, 'never answered: nothing was read, so the outcome is known');
  assert.match(result.error, /setup again to repair/);
  assert.doesNotMatch(result.error, /before confirming/);
});

test('a mutating request posted to fresh helpers that die unanswering is rescued by a later dial', async () => {
  // Regression (real browser): the page button showed "! Error" (helper disconnected before
  // confirming) although no helper ever read the request — each fresh helper was still waiting
  // for the previous helper's lock when it exited unanswering. Connections that never answered
  // get further replays (waiting out the dial back-off those deaths arm), unlike an answered
  // connection, which keeps exactly one replay per the test above.
  let enqueuePosts = 0;
  const h = harness({ behave: (port, m) => {
    if (m.method === 'enqueue') {
      enqueuePosts += 1;
      if (enqueuePosts < 3) return queueMicrotask(() => port.drop('Native host has exited.'));
      return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: enqueueAnswer }));
    }
    if (m.method === 'jobs') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { jobs: [], counts: {} } }));
    queueMicrotask(() => port.drop('Native host has exited.'));   // warm-up health dies unanswering too
  } });
  await sleep(1200);   // let the warm-up's 1 s dial back-off lapse
  const result = await h.rpc('enqueue', { url: 'https://youtu.be/abcdefghijk' });
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.equal(h.count('enqueue'), 3, 'posted to two dying helpers, rescued by the third');
});

test('a request to a host the browser never started is reported as not sent, not as unknown', async () => {
  // Regression (real-browser run at 2.5.0, no helper installed): the page button said "The helper
  // disconnected before confirming this action. Check the queue before trying again." for a
  // request that had provably never left the browser.
  for (const reason of ['Specified native messaging host not found.', 'Access to the specified native messaging host is forbidden.']) {
    const h = harness({ behave: (port) => queueMicrotask(() => port.drop(reason)) });
    await sleep(30);
    await sleep(1200);                                   // the warm-up's failed connection blocks dials for 1 s
    const result = await h.rpc('cancel', { id: 'c'.repeat(32) });
    assert.equal(result.ok, false, reason);
    assert.equal(result.ambiguous, false, `${reason}: nothing was sent, so the outcome is not unknown`);
    assert.ok(result.error.startsWith(reason), `${reason}: the browser's own reason is shown`);
    assert.match(result.error, /setup again to repair/);
    // The dial went out after the back-off window and the request was posted once, but the
    // browser itself reports the host was never started: nothing reached a helper, so the
    // outcome is known and the request is not replayed.
    assert.equal(h.count('cancel'), 1, 'sent once and never replayed');
  }
  // The exception relies on the browser's reason: a host that had already answered on this
  // connection may have received the request, whatever the disconnect message says later.
  let answered = false;
  const h = harness({ behave: (port, m) => {
    if (m.method === 'health') { answered = true; return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} })); }
    queueMicrotask(() => port.drop('Specified native messaging host not found.'));
  } });
  await sleep(30);
  assert.ok(answered, 'the helper answered the warm-up');
  const result = await h.rpc('cancel', { id: 'c'.repeat(32) });
  assert.equal(result.ambiguous, true, 'an answered connection keeps the unknown-outcome warning');
});

test('a helper that cannot start triggers back-off instead of a reconnect storm', async () => {
  const h = harness({ behave: (port) => queueMicrotask(() => port.drop('Specified native messaging host not found.')) });
  await sleep(30);                                     // warm-up health already failed once
  const portsBefore = h.ports.length;
  const results = [];
  for (let i = 0; i < 4; i++) results.push(await h.rpc('cancel', { id: 'b'.repeat(32) }));
  // One port per request pair (original + retry share it only while it stays open; a refused
  // dial opens nothing). The point of the back-off is that connectNative is not hammered.
  assert.ok(h.ports.length - portsBefore <= 2, 'connectNative is not hammered during the back-off window');
  const blocked = results.filter((r) => /retrying in/.test(r.error));
  assert.ok(blocked.length >= 3, 'later calls fail fast with a clear message');
  assert.ok(blocked.every((r) => r.ambiguous !== true), 'unsent requests are not reported as ambiguous');
  assert.match(blocked[0].error, /setup again to repair/);
});

test('a healthy connection resets the back-off, and the reconnect request clears it', async () => {
  let broken = true;
  const h = harness({ behave: (port, m) => {
    if (broken) return queueMicrotask(() => port.drop('Native host has exited.'));
    queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { ok: true, version: '2.5.0' } }));
  } });
  await sleep(30);
  assert.equal((await h.rpc('health')).ok, false);      // blocked now
  broken = false;
  const reset = await h.rpc('reconnect');
  assert.equal(reset.ok, true);
  assert.equal(reset.data.version, '2.5.0');
  const after = await h.rpc('jobs');
  assert.equal(after.ok, true, 'back-off was cleared');
  // an answered connection that later drops must reconnect immediately (no penalty)
  h.ports[h.ports.length - 1].drop('Native host has exited.');
  assert.equal((await h.rpc('health')).ok, true);
});

test('the periodic alarm refreshes the toolbar badge from the helper', async () => {
  const h = harness();
  await sleep(20);
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(50);
  assert.equal(h.badge.pop(), '3');
});

test('a track queued from a page is recorded for its completion notice, and the badge follows at once', async () => {
  let state = 'queued';
  const h = harness({ behave: (port, m) => {
    const data = m.method === 'enqueue' ? enqueueAnswer
      : m.method === 'jobs' ? { jobs: [{ id: JOB_ID, state, title: 'Track', message: 'Saved' }], counts: { queued: 2, running: 1 }, next_cursor: null }
      : { ok: true, version: '2.5.0' };
    queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
  } });
  const stored = await h.realStorage();
  await sleep(20);
  h.badge.length = 0;
  const reply = await h.rpc('enqueue', { url: VIDEO_PAGE, format: 'wav' });
  assert.equal(reply.ok, true);
  assert.equal(stored.bmdWatchedStates[JOB_ID], 'queued', 'the new job is on the watch list');
  // watchJobs() runs after the answer; it reads the queue and updates the badge without waiting for the alarm.
  await sleep(40);
  assert.equal(h.badge.pop(), '3', 'the badge was refreshed right after the enqueue');
  assert.equal(h.notices.length, 0, 'a queued job is not announced');
  state = 'done';
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.deepEqual(h.notices.map((n) => [n.id, n.title]), [['bmd-done-' + JOB_ID, 'Download complete']],
    'the job the page queued is announced when it finishes');
  assert.equal(stored.bmdWatchedStates[JOB_ID], 'done');
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.equal(h.notices.length, 1, 'and only once');
  // A failed job is reported the same way.
  const other = 'b'.repeat(32);
  stored.bmdWatchedStates[other] = 'running';
  state = 'error';
  h.behave = (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'jobs'
    ? { jobs: [{ id: other, state: 'error', title: 'Other', message: 'ffmpeg failed' }], counts: {} }
    : { ok: true } }));
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.deepEqual(h.notices[1], { id: 'bmd-error-' + other, title: 'Download failed', message: 'Other — ffmpeg failed', priority: 0, type: 'basic', iconUrl: 'icons/icon128.png' });
});

test('a job that was finished before the extension first looked at the queue is not announced', async () => {
  const old = 'c'.repeat(32);
  const h = harness({ behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'jobs'
    ? { jobs: [{ id: old, state: 'done', title: 'Old', message: 'Saved' }], counts: {} } : { ok: true } })) });
  const stored = await h.realStorage();
  await sleep(20);
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.equal(h.notices.length, 0, 'the first run only records');
  assert.equal(stored.bmdWatchedStates[old], 'done');
});

test('desktop notices respect the saved preference, on both paths', async () => {
  for (const notifications of [false, true]) {
    const h = harness({ storage: { notifications, format: 'wav' }, behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'enqueue' ? enqueueAnswer : { jobs: [], counts: {} } })) });
    await sleep(20);
    const reply = await new Promise((resolve) => {
      const keep = h.listeners.message({ type: 'BMD_ENQUEUE_CURRENT', title: 'A Song' },
        { id: 'ext-id', url: VIDEO_PAGE, tab: { title: 'Tab title' } }, resolve);
      if (keep !== true) resolve('rejected');
    });
    assert.equal(reply.added, 1);
    await sleep(40);
    assert.deepEqual(h.notices.map((n) => n.title), notifications ? ['Brave Music Downloader'] : [], 'notifications = ' + notifications);
  }
});

test('a notification preference that cannot be read does not fail the track it reports on', async () => {
  const h = harness({ behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'enqueue' ? enqueueAnswer : { jobs: [], counts: {} } })) });
  const get = h.chrome.storage.local.get;
  h.chrome.storage.local.get = async (key) => {
    if (key === 'notifications') throw new Error('Storage is closing');
    return get(key);
  };
  h.chrome.notifications.create = async () => { throw new Error('Permission denied'); };
  await sleep(20);
  const reply = await new Promise((resolve) => {
    const keep = h.listeners.message({ type: 'BMD_ENQUEUE_CURRENT', title: 'A Song' },
      { id: 'ext-id', url: VIDEO_PAGE, tab: { title: 'Tab title' } }, resolve);
    if (keep !== true) resolve('rejected');
  });
  await sleep(40);
  assert.equal(reply.added, 1, 'the track was queued and the page got its answer');
  assert.equal(reply.message, 'Queued for WAV download.');
});

test('watchJobs survives a storage and a badge failure without an unhandled rejection', async () => {
  const h = harness();
  const stored = await h.realStorage();
  await sleep(20);
  h.chrome.storage.local.set = async () => { throw new Error('QUOTA_BYTES quota exceeded'); };
  h.chrome.action.setBadgeText = async () => { throw new Error('The action API is not available'); };
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.deepEqual(h.warnings, ['Job states were not recorded: QUOTA_BYTES quota exceeded', 'Toolbar badge was not updated: The action API is not available']);
  // Both are tried again on the next run, and work once the browser does.
  h.chrome.storage.local.set = async (value) => { Object.assign(stored, value); };
  h.chrome.action.setBadgeText = async (v) => { h.badge.push(v.text); };
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.equal(h.badge.pop(), '3', 'the badge was set on the retry');
  assert.equal(h.warnings.length, 2, 'nothing else was logged');
});

test('a jobs answer without a list, or with counts that are not numbers, gives an empty or numeric badge', async () => {
  for (const [data, badge] of [[null, ''], [{}, ''], [{ jobs: 'x', counts: { queued: 'x', running: 2 } }, '2'], [{ counts: { queued: 60, running: 60 } }, '99+']]) {
    const h = harness({ behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'jobs' ? data : { ok: true } })) });
    await sleep(20);
    h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
    await sleep(40);
    assert.equal(h.badge.pop(), badge, JSON.stringify(data));
    assert.deepEqual(h.warnings, [], 'nothing was logged for ' + JSON.stringify(data));
  }
});

test('the keyboard shortcut queues the active YouTube tab and reports a failure as a notice', async () => {
  let failing = false;
  const h = harness({ storage: { format: 'flac' }, behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'enqueue' ? enqueueAnswer : { jobs: [], counts: {} } })) });
  h.chrome.tabs.query = async () => [{ url: VIDEO_PAGE, title: 'A Song' }];
  await sleep(20);
  h.listeners.command('queue-current-wav');
  await sleep(40);
  const posted = h.sent.filter((m) => m.method === 'enqueue').pop();
  assert.deepEqual([posted.params.url, posted.params.title, posted.params.format], [VIDEO_PAGE, 'A Song', 'flac']);
  assert.deepEqual(h.notices.map((n) => [n.title, n.message]), [['Brave Music Downloader', 'Queued for FLAC download.']]);
  // Another shortcut key is not ours.
  h.listeners.command('some-other-command');
  await sleep(20);
  assert.equal(h.count('enqueue'), 1);
  // A tab that is no longer there (query fails) ends in a notice, not in an unhandled rejection.
  h.chrome.tabs.query = async () => { throw new Error('No current window'); };
  h.listeners.command('queue-current-wav');
  await sleep(40);
  assert.equal(h.notices[1].title, 'Track not queued');
  assert.equal(h.notices[1].message, 'No current window');
  // So does a helper that refuses.
  h.chrome.tabs.query = async () => [{ url: VIDEO_PAGE, title: 'A Song' }];
  h.behave = (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: false, error: 'Download folder is not writable' }));
  h.listeners.command('queue-current-wav');
  await sleep(40);
  assert.deepEqual([h.notices[2].title, h.notices[2].message], ['Track not queued', 'Download folder is not writable']);
  // A page that is not YouTube gets its own advice.
  h.chrome.tabs.query = async () => [{ url: 'https://example.com/', title: 'Other' }];
  h.listeners.command('queue-current-wav');
  await sleep(40);
  assert.deepEqual([h.notices[3].title, h.notices[3].message], ['Brave Music Downloader', 'Open a YouTube track first.']);
});

test('the context menu queues the page track or the linked track, and ignores other sites', async () => {
  const h = harness({ behave: (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: m.method === 'enqueue' ? enqueueAnswer : { jobs: [], counts: {} } })) });
  await sleep(20);
  h.listeners.menu({ menuItemId: 'bmd-current-track' }, { url: VIDEO_PAGE, title: 'Page track' });
  h.listeners.menu({ menuItemId: 'bmd-linked-track', linkUrl: 'https://youtu.be/abcdefghijk?t=1' }, { url: 'https://www.youtube.com/', title: 'YouTube' });
  h.listeners.menu({ menuItemId: 'bmd-current-track' }, { url: 'https://example.com/', title: 'Not YouTube' });
  await sleep(40);
  const urls = h.sent.filter((m) => m.method === 'enqueue').map((m) => m.params.url);
  assert.deepEqual(urls, [VIDEO_PAGE, 'https://www.youtube.com/watch?v=abcdefghijk']);
  // A helper failure on this path is a notice too.
  h.behave = (port, m) => queueMicrotask(() => port.deliver({ id: m.id, ok: false, error: 'Queue database is locked' }));
  h.listeners.menu({ menuItemId: 'bmd-current-track' }, { url: VIDEO_PAGE, title: 'Page track' });
  await sleep(40);
  const last = h.notices[h.notices.length - 1];
  assert.deepEqual([last.title, last.message], ['Track not queued', 'Queue database is locked']);
});

test('installation recreates both context menu items and the alarm, and reports API errors instead of leaving them unchecked', async () => {
  const h = harness();
  await sleep(20);
  let alarmCreates = 0;
  h.chrome.alarms.create = async () => { alarmCreates += 1; };
  // The browser reports a failed removeAll through runtime.lastError, which the worker must read.
  h.chrome.contextMenus.removeAll = (cb) => { h.chrome.runtime.lastError = { message: 'Context menu API is not available' }; cb(); h.chrome.runtime.lastError = undefined; };
  h.listeners.installed();
  assert.equal(h.warnings.pop(), 'Old context menu items were not removed: Context menu API is not available');
  assert.deepEqual(h.menuItems.map((item) => [item.id, item.contexts[0], item.title]), [
    ['bmd-current-track', 'page', 'Queue current track'],
    ['bmd-linked-track', 'link', 'Queue linked YouTube track'],
  ]);
  assert.ok(h.menuItems.every((item) => item.documentUrlPatterns.includes('https://music.youtube.com/*')));
  h.listeners.startup();
  await sleep(20);
  assert.equal(alarmCreates, 0, 'the alarm already exists, so it is not created again');
  assert.deepEqual(h.warnings, []);
  // An alarm API failure is reported by name.
  h.chrome.alarms.get = async () => undefined;
  h.chrome.alarms.create = async () => { throw new Error('Alarm quota exceeded'); };
  h.listeners.startup();
  await sleep(20);
  assert.equal(h.warnings.pop(), 'The queue-watch alarm was not created: Alarm quota exceeded');
});

test('the legacy track-enqueued message is no longer accepted', async () => {
  // Jobs queued from a page are recorded by the worker itself, from the helper's own answer; a
  // message naming job ids is not needed and must not be honoured.
  const h = harness();
  await sleep(20);
  const sentBefore = h.sent.length;
  const ask = () => new Promise((resolve) => {
    const keep = h.listeners.message({ type: 'BMD_TRACK_ENQUEUED', ids: ['d'.repeat(32)] }, { id: 'ext-id', url: EXT + 'popup.html' }, resolve);
    if (keep !== true) resolve('rejected');
  });
  assert.equal(await ask(), 'rejected');
  assert.equal(h.sent.length, sentBefore, 'nothing reached the helper');
});

test('the read-only retry pause is short and jittered', async () => {
  const pauses = [];
  for (let run = 0; run < 12; run++) {
    let first = true;
    const h = harness({ behave: (port, m) => {
      if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
      if (first) { first = false; queueMicrotask(() => port.drop('Native host has exited.')); }
      else queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { jobs: [], counts: {} } }));
    } });
    await sleep(10);
    const started = h.delays.length;
    assert.equal((await h.rpc('jobs')).ok, true);
    // the only timer between 50 and 1000 ms created by the retry is the pause (request timeouts are >= 20 s)
    pauses.push(...h.delays.slice(started).filter((ms) => ms >= 50 && ms <= 1000));
  }
  assert.equal(pauses.length, 12);
  assert.ok(pauses.every((ms) => ms >= 100 && ms < 200), pauses.join(','));
  assert.ok(new Set(pauses.map((ms) => Math.round(ms))).size > 3, 'jitter varies between runs');
});

test('enqueue from a YouTube page uses the saved output format, not a hard-coded WAV', async () => {
  // Regression (audit): the service worker hard-coded format:'wav' in enqueueTrack, so the
  // right-click menu and keyboard shortcut ignored the format chosen in the popup/dashboard.
  const h = harness({ storage: { format: 'flac' }, behave: (port, m) => {
    const data = m.method === 'enqueue'
      ? { added: ['a'.repeat(32)], duplicate: [], existing: [] }
      : { jobs: [], counts: {}, next_cursor: null };
    queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
  } });
  await sleep(20);
  const reply = await new Promise((resolve) => {
    const keep = h.listeners.message(
      { type: 'BMD_ENQUEUE_CURRENT', title: 'A Song' },
      { id: 'ext-id', url: 'https://www.youtube.com/watch?v=abcdefghijk', tab: { title: 'Tab title' } },
      resolve);
    if (keep !== true) resolve('rejected');
  });
  assert.equal(reply.added, 1, 'one track was queued');
  const posted = h.sent.filter((m) => m.method === 'enqueue').pop();
  assert.equal(posted.params.format, 'flac', 'the saved format travels with the enqueue');
  assert.match(reply.message, /FLAC/, 'the confirmation names the real format');
});

test('an unrecognized stored format falls back to WAV instead of failing the enqueue', async () => {
  const h = harness({ storage: { format: 'ogg' }, behave: (port, m) => {
    const data = m.method === 'enqueue'
      ? { added: ['a'.repeat(32)], duplicate: [], existing: [] }
      : { jobs: [], counts: {}, next_cursor: null };
    queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
  } });
  await sleep(20);
  const reply = await new Promise((resolve) => {
    const keep = h.listeners.message(
      { type: 'BMD_ENQUEUE_CURRENT', title: 'A Song' },
      { id: 'ext-id', url: 'https://www.youtube.com/watch?v=abcdefghijk', tab: { title: 'T' } },
      resolve);
    if (keep !== true) resolve('rejected');
  });
  assert.equal(reply.added, 1);
  const posted = h.sent.filter((m) => m.method === 'enqueue').pop();
  assert.equal(posted.params.format, 'wav', 'unknown stored values fall back to wav');
  assert.match(reply.message, /WAV/);
});

test('a URL with a timestamp fragment is queued by its video id instead of being refused', async () => {
  // Regression: canonicalVideo refused any URL with a #fragment, although the popup's own check
  // accepted it, so "watch?v=<id>&t=42s#start" (a link copied from the address bar) failed with
  // "Open a supported YouTube video". The canonical URL is built from the validated id alone.
  // (youtu.be is not a content-script host; its fragment handling is covered by the helper's
  // URL tests and by canonicalVideo's id extraction, tested here through the watch/shorts forms.)
  const enqueueFrom = async (pageUrl) => {
    const h = harness({ behave: (port, m) => {
      const data = m.method === 'enqueue'
        ? { added: ['a'.repeat(32)], duplicate: [], existing: [] }
        : { jobs: [], counts: {}, next_cursor: null };
      queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
    } });
    await sleep(20);
    const reply = await new Promise((resolve) => {
      const keep = h.listeners.message(
        { type: 'BMD_ENQUEUE_CURRENT', title: 'A Song' },
        { id: 'ext-id', url: pageUrl, tab: { title: 'Tab title' } }, resolve);
      if (keep !== true) resolve('rejected');
    });
    return { reply, posted: h.sent.filter((m) => m.method === 'enqueue').pop() };
  };
  const canonical = 'https://www.youtube.com/watch?v=abcdefghijk';
  for (const pageUrl of [canonical + '&t=42s#start', canonical + '#start',
                        'https://www.youtube.com/shorts/abcdefghijk#']) {
    const { reply, posted } = await enqueueFrom(pageUrl);
    assert.equal(reply.added, 1, pageUrl + ' is queued: ' + JSON.stringify(reply));
    assert.equal(posted.params.url, canonical, 'the helper receives the id, never the fragment');
  }
  // A malformed video id on a real watch page fails with the honest message.
  const bad = await enqueueFrom('https://www.youtube.com/watch?v=not-a-video-id#t=1');
  assert.match(String(bad.reply.error), /Open a supported YouTube video/);
  assert.equal(bad.posted, undefined, 'nothing reached the helper');
  // Senders the extension must not act for are ignored (no response at all).
  for (const pageUrl of ['https://www.youtube.com.evil.example/watch?v=abcdefghijk',
                        'https://www.youtube.com:444/watch?v=abcdefghijk']) {
    const { reply, posted } = await enqueueFrom(pageUrl);
    assert.equal(reply, 'rejected', pageUrl + ' is not served');
    assert.equal(posted, undefined, 'and nothing reaches the helper');
  }
});

test('watchJobs skips redundant storage writes and badge updates when state is unchanged', async () => {
  let setCalls = 0;
  const h = harness({ storage: { bmdWatchedStates: { ['a'.repeat(32)]: 'running' } },
    behave: (port, m) => {
      const data = m.method === 'jobs'
        ? { jobs: [{ id: 'a'.repeat(32), state: 'running', title: 'Track' }], counts: { running: 1 }, next_cursor: null }
        : { ok: true, version: '2.7.2' };
      queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
    } });
  h.chrome.storage.local.set = async () => { setCalls += 1; };
  await sleep(20);
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  const badgeAfterFirst = h.badge.length;
  assert.equal(setCalls, 0, 'unchanged job states do not write to chrome.storage.local');
  h.listeners.alarm({ name: 'bmd-v2-queue-watch' });
  await sleep(40);
  assert.equal(h.badge.length, badgeAfterFirst, 'unchanged badge count does not re-call setBadgeText');
});

test('overlapping watched-state updates are serialized, so none of them is lost', async () => {
  // Audit probe: every update of bmdWatchedStates reads the stored map, adds its own entries and
  // writes the whole map back. Interleaved, both reads happen before either write, and the later
  // write drops the earlier update. withWatchedStates runs the updates one after another.
  const h = harness();
  let stored = {};
  const writes = [];
  // Reads and writes take time, as they do in the browser: that is what makes updates overlap.
  h.chrome.storage.local.get = async (key) => { await sleep(5); return { [key]: { ...stored } }; };
  h.chrome.storage.local.set = async (value) => { await sleep(2); writes.push(value.bmdWatchedStates); stored = { ...value.bmdWatchedStates }; };
  const body = async (id, state) => {
    const { bmdWatchedStates } = await h.chrome.storage.local.get('bmdWatchedStates');
    const seen = bmdWatchedStates || {};
    seen[id] = state;
    await h.chrome.storage.local.set({ bmdWatchedStates: seen });
  };
  const update = (id, state) => h.context.withWatchedStates(() => body(id, state));
  const bare = body;                                                                    // the same update, unserialized
  const a = 'a'.repeat(32), b = 'b'.repeat(32), c = 'c'.repeat(32);
  // Negative control: without the serializer the mock storage really does lose updates.
  await Promise.all([bare(a, 'queued'), bare(b, 'queued'), bare(c, 'running')]);
  assert.deepEqual(stored, { [c]: 'running' }, 'unserialized, the last write wins and drops the others');
  stored = {};
  writes.length = 0;
  await Promise.all([update(a, 'queued'), update(b, 'queued'), update(c, 'running')]);
  assert.deepEqual(stored, { [a]: 'queued', [b]: 'queued', [c]: 'running' }, 'every update survives');
  assert.equal(writes.length, 3, 'one write per update, none repeated');
  assert.deepEqual(writes[1], { [a]: 'queued', [b]: 'queued' }, 'the second update saw the first one\'s write');
  // A failing update reaches its caller and does not block the updates queued behind it.
  await assert.rejects(h.context.withWatchedStates(async () => { throw new Error('storage full'); }), /storage full/);
  await update(c, 'done');
  assert.equal(stored[c], 'done', 'the chain still works after a failure');
});

test('a hung port is dropped on timeout and the next request redials (Stage D)', async () => {
  let h;
  h = harness({ behave: (port, m) => {
    // The first port never answers (hung helper); any later port answers normally.
    if (h.ports.indexOf(port) > 0) queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { ok: true, version: '2.7.2' } }));
  } });
  await sleep(30);   // let the warm health dial post to port #1 and arm its timer
  const hung = h.timers.find((t) => t.ms === 20000);
  assert.ok(hung, 'the warm health request armed a 20s timeout');
  hung.fn();         // fire the timeout without waiting 20s
  await sleep(10);
  const reply = await h.rpc('health');
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.equal(h.ports.length, 2, 'a fresh port was dialled after the hung one was dropped');
});

test('identical jobs polls are coalesced and briefly cached (Stage D)', async () => {
  const h = harness();
  await sleep(20);
  const [a, b] = await Promise.all([h.rpc('jobs'), h.rpc('jobs')]);
  assert.equal(a.ok, true);
  assert.equal(b.ok, true);
  assert.equal(h.count('jobs'), 1, 'concurrent identical jobs requests share one flight');
  await h.rpc('jobs');
  assert.equal(h.count('jobs'), 1, 'a repeat within the cache window does not re-post');
});

test('Phase 6: alternating jobs param shapes are each cached, not evicting each other', async () => {
  // The dashboard polls {limit:50,state} for the queue and {limit:6} for Recent activity on
  // every tick while a filter is active; a single-entry result cache made each tick re-post
  // both shapes to the native host.
  const h = harness();
  await sleep(20);
  const big = { limit: 50, state: 'error' };
  const small = { limit: 6 };
  await h.rpc('jobs', big);
  await h.rpc('jobs', small);
  const afterFirstRound = h.count('jobs');
  await h.rpc('jobs', big);
  await h.rpc('jobs', small);
  assert.equal(afterFirstRound, 2, 'one native post per distinct shape');
  assert.equal(h.count('jobs'), 2, 'the second round is served from cache for both shapes');
});

test('updatecheck is allowed through the worker whitelist (dashboard update banner)', async () => {
  // Regression: the helper implements updatecheck and the dashboard calls it, but the worker's
  // READ_ONLY set lacked it, so every real call died with "Unknown native operation" while the
  // mocked-rpc dashboard tests stayed green.
  const h = harness();
  await sleep(20);
  const reply = await h.rpc('updatecheck');
  assert.equal(reply.ok, true, JSON.stringify(reply));
  assert.equal(h.count('updatecheck'), 1, 'the request reached the helper');
});

test('a mutating request clears the jobs cache instead of leaving a stale snapshot', async () => {
  // Regression: invalidation used to assign jobsCache.at = 0 (a property on the Map), so a plain
  // jobs poll after a mutation served the pre-change snapshot until the TTL expired.
  let generation = 0;
  const h = harness({ behave: (port, m) => {
    const data = m.method === 'jobs' ? { jobs: [], generation: ++generation } : { ok: true };
    queueMicrotask(() => port.deliver({ id: m.id, ok: true, data }));
  } });
  await sleep(20);
  const first = await h.rpc('jobs');
  assert.equal(first.ok, true);
  const before = h.count('jobs');
  await h.rpc('jobs');
  assert.equal(h.count('jobs'), before, 'repeat poll within the TTL is served from cache');
  await h.rpc('enqueue', {});
  const after = await h.rpc('jobs');
  assert.equal(after.ok, true);
  assert.ok(after.data.generation > first.data.generation,
    `post-mutation poll must not serve the stale snapshot (got generation ${after.data.generation}, cached was ${first.data.generation})`);
});

test('an in-flight request arms a keepalive interval and clears it on settle', async () => {
  // SW-idle guard: Chromium terminates an idle service worker after ~30 s; a request awaiting
  // the helper (preview alone allows 140 s) must hold the worker open meanwhile.
  let h;
  h = harness({ behave: (port, m) => {
    if (h.ports.indexOf(port) > 0) queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: { ok: true } }));
  } });
  await sleep(30);   // the warm health dial is in flight on the hung first port
  const armed = h.keepalives.find((k) => k.ms === 20000);
  assert.ok(armed, 'a 20s keepalive was armed for the in-flight request');
  const hung = h.timers.find((t) => t.ms === 20000);
  hung.fn();         // time the request out: the keepalive must be cleared with it
  await sleep(10);
  assert.ok(h.keepalivesCleared.includes(armed.id), 'the keepalive was cleared when the request settled');
});

test('the keepalive is cleared when a request is answered and when its port drops', async () => {
  // The timeout settle is pinned by the hung-request test above; these are the other two
  // settle paths (onMessage resolve and failPending on disconnect), which must not leak it.
  const answered = harness();
  await sleep(30);   // the warm health dial has been answered by now
  assert.ok(answered.keepalives.length >= 1, 'a keepalive was armed for the warm dial');
  assert.ok(answered.keepalivesCleared.includes(answered.keepalives[0].id),
    'the answered request cleared its keepalive');

  const dropped = harness({ behave: (port) => queueMicrotask(() => port.drop('Native host has exited.')) });
  await sleep(50);
  assert.ok(dropped.keepalives.length >= 1, 'a keepalive was armed before the drop');
  assert.ok(dropped.keepalivesCleared.includes(dropped.keepalives[0].id),
    'the dropped request cleared its keepalive (failPending)');
});

test('persisted backoff blocks the first dial after a worker restart (Stage D)', async () => {
  const h = harness({ storage: { bmdBackoff: { failures: 5, blockedUntil: Date.now() + 30000 } } });
  await sleep(20);
  const reply = await h.rpc('health');
  assert.equal(reply.ok, false);
  assert.ok(reply.retryAfterMs > 0, 'the bridge surfaces retryAfterMs: ' + JSON.stringify(reply));
  assert.equal(h.ports.length, 0, 'no port was dialled while backed off');
});

test('protocol negotiation: health offers protocol range 1-2 (v2 handshake)', async () => {
  const h = harness();
  await sleep(30);   // the warm-up health dial at worker start negotiates
  const warm = h.sent.find((m) => m.method === 'health');
  assert.ok(warm, 'a health request was posted');
  assert.equal(warm.params.protocol_min, 1);
  assert.equal(warm.params.protocol_max, 2);
  const reply = await h.rpc('health');
  assert.equal(reply.ok, true);
});

test('one request_id per logical mutating operation, reused across its replay', async () => {
  // Protocol v2 idempotency: the worker mints a request_id once per logical call and
  // reuses it on the disconnect replay, so a helper that already ran the first send
  // answers the replay from its cache instead of executing twice.
  let enqueuePosts = 0;
  const h = harness({ behave: (port, m) => {
    if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
    if (m.method === 'enqueue') {
      enqueuePosts += 1;
      if (enqueuePosts > 2) return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: enqueueAnswer }));
    }
    queueMicrotask(() => port.drop('Native host has exited.'));
  } });
  await sleep(20);
  const result = await h.rpc('enqueue', { url: 'https://youtu.be/abcdefghijk' });
  assert.equal(result.ok, false);
  const posts = h.sent.filter((m) => m.method === 'enqueue');
  assert.equal(posts.length, 2, 'original + one replay');
  assert.match(posts[0].params.request_id, /^[A-Za-z0-9_-]{16,64}$/);
  assert.equal(posts[1].params.request_id, posts[0].params.request_id, 'the replay reuses the same request_id');
  // A second logical call mints a fresh id (wait out the 2 s dial back-off the
  // two unanswered deaths armed, or the call fails fast without ever posting).
  await sleep(2200);
  await h.rpc('enqueue', { url: 'https://youtu.be/abcdefghijk' }).catch(() => {});
  const later = h.sent.filter((m) => m.method === 'enqueue').at(-1);
  assert.notEqual(later.params.request_id, posts[0].params.request_id, 'a new logical operation gets a new request_id');
});

test('structured host error codes reach the page reply', async () => {
  const h = harness({ behave: (port, m) => {
    if (m.method === 'health') return queueMicrotask(() => port.deliver({ id: m.id, ok: true, data: {} }));
    queueMicrotask(() => port.deliver({ id: m.id, ok: false, error: 'Invalid job ID', code: 'invalid_job_id' }));
  } });
  await sleep(20);
  const reply = await h.rpc('cancel', { id: 'not-hex' });
  assert.equal(reply.ok, false);
  assert.equal(reply.code, 'invalid_job_id');
});
