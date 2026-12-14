'use strict';
// Behavioural tests for app/extension/dashboard.js. The page's three scripts (common.js, poller.js,
// dashboard.js, in the order dashboard.html loads them) run in a vm with a minimal DOM
// (tests/js/dom-shim.js) and a faked chrome.runtime, so we exercise the real paging/merge logic,
// filters, diagnostics rendering, ambiguous-action handling and the connection status indicator.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { buildDocument } = require('./dom-shim');

const EXTENSION = path.join(__dirname, '..', '..', 'app', 'extension');
const PAGE_SOURCES = ['common.js', 'poller.js', 'dashboard.js'].map((name) => fs.readFileSync(path.join(EXTENSION, name), 'utf8'));

const DASHBOARD_IDS = [
  'connection', 'signal', 'queueStatus', 'heading', 'statActive', 'statDone', 'statError',
  'statCanceled', 'recent', 'downloadList', 'loadMore', 'singleUrl', 'singleAdd', 'singleStatus',
  'playlistUrl', 'preview', 'playlistPreview', 'playlistName', 'previewItems', 'selectAll',
  'selectedCount', 'importSelected', 'importStatus', 'tools', 'outputPath', 'diagStatus',
  'diagnosticConnection', 'checkForUpdates', 'updateStatus', 'metadata', 'normalize',
  'musicbrainz', 'artwork', 'organize',
  'trim_start', 'notifications', 'settingsStatus', 'refresh', 'goSettings', 'goQueue', 'clearFinished',
  'checkDependencies', 'format', 'advancedToggle', 'advancedSettings',
  'page-overview', 'page-downloads', 'page-import', 'page-settings', 'page-diagnostics',
  'pageDesc', 'dlTabQueue', 'dlTabImport', 'dlTabQueueBtn', 'dlTabImportBtn', 'pbError',
  'ovConnText', 'ovConnHint', 'ovSignal', 'goDiagnostics2',
  'libDetailSub', 'libDetailArt', 'libDetailArtImg', 'dirtyBar', 'dirtyDiscard', 'dirtyKeep',
  'dtOverviewBtn', 'dtIntelligenceBtn', 'dtMetadataBtn', 'dtAudioBtn', 'dtDjBtn',
  'detailTabOverview', 'detailTabIntelligence', 'detailTabMetadata', 'detailTabAudio', 'detailTabDj',
  'mdArtPreview', 'mdArtHint', 'rnPreview', 'rnHint', 'auInput', 'auOpHelp',
  'anDownloadsTitle', 'asConfigGrid',
  'diagSummary', 'diagPill', 'diagSummaryText', 'diagNextStep', 'helperVersion', 'diagProtocol', 'extensionId',
  'appVersion', 'profileBits', 'profileFormat', 'profileNote',
  'page-library', 'libSearch', 'libFormat', 'libSort', 'libSearchBtn', 'libList', 'libMore',
  'libStatus', 'libStats', 'libRefresh', 'libDetail', 'libDetailTitle', 'libDetailBody',
  'libPlaylistSelect', 'libAddToPlaylist', 'libRemove', 'libCloseDetail', 'libDetailStatus',
  'plName', 'plCreate', 'plList', 'plStatus', 'libCheck', 'libCheckOut',
  'cancelQueued', 'retryLoaded', 'rateLimit',
  'playbackBar', 'pbArt', 'pbTitle', 'pbArtist', 'pbContext', 'pbShuffle', 'pbPrev',
  'pbToggle', 'pbNext', 'pbRepeat', 'pbWave', 'pbSeek', 'pbTime', 'pbVolume', 'libPlay',
  'libAnalyse', 'libIntelBody', 'libIntelStatus',
  'mdTitle', 'mdArtist', 'mdAlbum', 'mdAlbumArtist', 'mdGenre', 'mdYear', 'mdTrackNo',
  'mdComposer', 'mdIsrc', 'mdBpm', 'mdKey', 'mdPublisher', 'mdDiscNo', 'mdApply', 'mdUndo', 'mdStatus', 'mdIssues',
  'mdArtUrl', 'mdArtUrlBtn', 'mdArtMb', 'mdArtRemove', 'fnName', 'fnPattern', 'fnParse',
  'rnTemplate', 'rnApply', 'fnStatus', 'auOp', 'auTp', 'auTrimLead', 'auTrimTrail',
  'auApplyProcess', 'auFormat', 'auBitrate', 'auConvert', 'auRestore', 'auStatus', 'auCompare',
  'batchArtist', 'batchAlbum', 'batchApply', 'batchUndo', 'batchCount',
  'page-analytics', 'anDays', 'anRefresh', 'anCards', 'anFormats', 'anBpm', 'anKeys',
  'anTopArtists', 'anDownloads', 'anStatus', 'page-assistant', 'asEnabled', 'asProvider',
  'asEndpoint', 'asEndpointHint', 'asModel', 'asKey', 'asKeyState', 'asSave', 'asStatus',
  'asConvSelect', 'asNewConv', 'asAttachTrack', 'asAttachSearch', 'asThread', 'asInput',
  'asSend', 'asChatStatus', 'djRecommendBtn', 'djPlaylistBtn', 'djResults', 'djStatus', 'mdUserTags',
];

const NAV = ['overview', 'downloads', 'library', 'analytics', 'assistant', 'settings', 'diagnostics'];
const FILTERS = ['all', 'queued', 'running', 'done', 'error', 'canceled'];

function harness(opts = {}) {
  const tabs = opts.tabs ?? [];
  const runtime = { rpc: opts.rpc ?? ((method) => {
    if (method === 'health') return { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (method === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    if (method === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    return { ok: true, data: {} };
  }) };
  const sent = [];
  const storage = { ...opts.storage };
  const storageListeners = [];
  const chrome = {
    runtime: {
      id: 'ext-id',
      // The sidebar shows the version of the installed package, read from the manifest.
      getManifest: () => ({ version: opts.version ?? '2.5.0' }),
      getURL: (p) => 'chrome-extension://ext-id/' + String(p).replace(/^\//, ''),
      sendMessage: (message) => {
        sent.push(message);
        if (message.type === 'BMD_RPC') return Promise.resolve(runtime.rpc(message.method, message.params || {}));
        return Promise.resolve({ ok: true });
      },
    },
    tabs: { query: async () => tabs },
    storage: {
      local: { get: async (keys) => {
        const out = {};
        for (const k of [].concat(keys)) if (k in storage) out[k] = storage[k];
        return out;
      }, set: async (obj) => { Object.assign(storage, obj); } },
      onChanged: { addListener: (fn) => storageListeners.push(fn) },
    },
  };
  const { document, byId } = buildDocument(DASHBOARD_IDS, { nav: opts.nav ?? NAV, filters: FILTERS });
  // The format <select> defaults to 'wav' in the HTML; the shim's makeElement starts at ''.
  byId.format.value = 'wav';
  // The advanced-settings pane carries the `hidden` attribute in the HTML; the shim starts at false.
  byId.advancedSettings.hidden = true;
  byId.advancedToggle.setAttribute('aria-expanded', 'false');
  // common.js and poller.js end with `typeof module` guards; module is undefined in the page, so
  // their functions become globals on the vm context, exactly as they are in the browser page.
  const context = vm.createContext({
    chrome, document, URL,
    setTimeout: (fn) => Promise.resolve().then(fn), clearTimeout: () => {},
    setInterval: () => 0, clearInterval: () => {},
    Date, console, queueMicrotask, Promise, Math,
  });
  for (const source of PAGE_SOURCES) vm.runInContext(source, context);
  return { chrome, document, byId, sent, storage, storageListeners,
    setRpc: (fn) => { runtime.rpc = fn; },
    flush: () => new Promise((r) => setImmediate(r)) };
}

function diagnosticsReport() {
  return {
    requirements_ok: true, issues: [],
    tools: {
      ffmpeg: { installed: true, version: '7.1.5', path: '/usr/bin/ffmpeg', source: 'app', owned: true },
      yt_dlp: { installed: false, version: '', path: '', source: 'missing', owned: false },
    },
    database: { schema: '2.3', integrity: 'ok' },
    cache_bytes: 5242880, free_bytes: 10737418240,
    log_file: '/tmp/helper.log',
  };
}

test('init() connects and shows the empty-queue hint', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.connection.textContent, /Connected/);
  assert.ok(h.byId.signal.classList.contains('online'));
  assert.equal(h.byId.downloadList.children.length, 1);
  assert.match(h.byId.downloadList.children[0].textContent, /Your queue is empty|No matching jobs/);
});

test('a failed jobs RPC flips the connection indicator to Disconnected', async () => {
  const h = harness({ rpc: () => ({ ok: false, error: 'Native helper disconnected' }) });
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.connection.textContent, /Disconnected/);
  assert.equal(h.byId.signal.classList.contains('online'), false);
  assert.equal(h.byId.queueStatus.textContent, 'Native helper disconnected', 'the reason is shown once, not behind a second "unavailable"');
  // The Overview is the landing page: its "Recent activity" box says why it is empty.
  assert.equal(h.byId.recent.children.length, 1);
  assert.match(h.byId.recent.children[0].textContent, /Nothing to show while the helper is disconnected/);
});

test('stats reflect counts from the jobs payload', async () => {
  const h = harness({ rpc: (m) => m === 'jobs' ? { ok: true, data: { jobs: [], counts:
    { queued: 3, running: 1, done: 9, error: 2, canceled: 1 }, next_cursor: null } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.statActive.textContent, '4', 'active = queued + running');
  assert.equal(h.byId.statDone.textContent, '9');
  assert.equal(h.byId.statError.textContent, '2');
  assert.equal(h.byId.statCanceled.textContent, '1');
});

test('loadMore pages through the cursor and merges without duplicating jobs', async () => {
  let page = 0;
  const h = harness({ rpc: (m) => {
    if (m !== 'jobs') return { ok: true, data: {} };
    page += 1;
    if (page === 1) return { ok: true, data: { jobs: [{ id: 'a', state: 'running', title: 'A', percent: 10 }], counts: { running: 1 }, next_cursor: 'c1' } };
    if (page === 2) return { ok: true, data: { jobs: [{ id: 'b', state: 'queued', title: 'B', percent: 0 }], counts: { running: 1 }, next_cursor: 'c2' } };
    return { ok: true, data: { jobs: [{ id: 'a', state: 'done', title: 'A', percent: 100 }], counts: { done: 1 }, next_cursor: null } };
  } });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.loadMore.hidden, false, 'cursor present → load more shown');
  assert.equal(h.byId.downloadList.children.length, 1);
  // Click loadMore: page 2 adds job B.
  await h.byId.loadMore.click();
  await h.flush(); await h.flush();
  const ids1 = h.byId.downloadList.children.map((c) => findByClass(c, 'jobtitle').textContent);
  assert.equal(h.byId.downloadList.children.length, 2, 'two distinct jobs after paging');
  // Click loadMore again: page 3 returns job A again (re-run as done). The merge must de-dupe by id,
  // so the list does not grow to three.
  await h.byId.loadMore.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.downloadList.children.length, 2, 'duplicate id from a later page is not re-added');
  assert.equal(h.byId.loadMore.hidden, true, 'no further cursor → load more hidden');
});

test('filter buttons reset paging and re-query with the state param', async () => {
  const h = harness({ rpc: (m, p) => {
    if (m !== 'jobs') return { ok: true, data: {} };
    return { ok: true, data: { jobs: [], counts: {}, next_cursor: null, _state: p && p.state } };
  } });
  await h.flush(); await h.flush(); await h.flush();
  const jobsCalls = () => h.sent.filter((m) => m.method === 'jobs');
  // Click the 'error' filter button. refresh() re-queries with the selected state; the recent-list
  // fetch that follows always sends limit:6 with no state, so look for a call carrying state:'error'.
  await h.document.filter('error').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.ok(jobsCalls().some((c) => c.params.state === 'error'),
    'a jobs RPC carried the selected error filter');
  // 'all' sends no state on the page refresh.
  await h.document.filter('all').click();
  await h.flush(); await h.flush(); await h.flush();
  // The most recent full-page fetch (limit:50, no recent re-fetch) carries no state under 'all'.
  assert.ok(jobsCalls().some((c) => c.params.limit === 50 && c.params.state === undefined),
    'all filter sends no state filter on the page fetch');
});

test('a quick single download enqueues the canonical URL and reports the three counts', async () => {
  const h = harness({ rpc: (m) => m === 'enqueue'
    ? { ok: true, data: { added: ['id1'], duplicate: ['v2'], existing: ['v3'] } }
    : m === 'jobs' ? { ok: true, data: { jobs: [], counts: {}, next_cursor: null } }
    : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  h.byId.singleUrl.value = 'https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=PLx&t=3';
  await h.byId.singleAdd.click();
  await h.flush(); await h.flush();
  const enqueueCall = h.sent.find((m) => m.method === 'enqueue');
  assert.ok(enqueueCall, 'an enqueue RPC was sent');
  assert.equal(enqueueCall.params.url, 'https://www.youtube.com/watch?v=dQw4w9WgXcQ');
  assert.equal(enqueueCall.params.format, 'wav');
  assert.match(h.byId.singleStatus.textContent, /1 queued · 1 already queued · 1 already downloaded/);
  // Recording the new job for completion notices is the service worker's job, not the page's.
  assert.equal(h.sent.some((m) => m.type !== 'BMD_RPC'), false, 'the page sent BMD_RPC messages only');
});

test('a quick single download rejects a link the helper would refuse, before any request', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  const sentBefore = h.sent.length;
  for (const url of [
    'http://www.youtube.com/watch?v=dQw4w9WgXcQ',                 // not https
    'https://www.youtube.com:8443/watch?v=dQw4w9WgXcQ',          // a port other than 443
    'https://user:pw@www.youtube.com/watch?v=dQw4w9WgXcQ',       // user name or password
    'https://www.youtube.com.evil.example/watch?v=dQw4w9WgXcQ',  // a look-alike host
    'https://www.youtube.com/watch?v=short',                      // malformed video id
    'https://www.youtube.com/watch?v=dQw4w9WgXcQx',                // video id too long
  ]) {
    h.byId.singleUrl.value = url;
    await h.byId.singleAdd.click();
    await h.flush();
    assert.match(h.byId.singleStatus.textContent, /Paste a supported YouTube video URL\./, url);
  }
  assert.equal(h.sent.length, sentBefore, 'no request left the page for a refused link');
});

test('an ambiguous cancel surfaces the helper\'s message and triggers a refresh', async () => {
  let calls = 0;
  const h = harness({ rpc: (m) => {
    if (m === 'jobs') {
      calls += 1;
      return { ok: true, data: { jobs: calls === 1 ? [{ id: '1', state: 'running', title: 'X', percent: 5 }] : [], counts: { running: calls === 1 ? 1 : 0 }, next_cursor: null } };
    }
    if (m === 'cancel') return { ok: false, error: 'The helper disconnected before confirming this action.', ambiguous: true };
    return { ok: true, data: {} };
  } });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.downloadList.children.length, 1);
  const cancelBtn = h.byId.downloadList.children[0].children.find((c) => c.className === 'actions').children[0];
  await cancelBtn.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.queueStatus.textContent, 'The helper disconnected before confirming this action.');
  assert.ok(calls >= 2, 'an ambiguous error triggered a follow-up refresh');
});

test('a plain cancel failure shows the message without an extra refresh', async () => {
  let jobsCalls = 0;
  const h = harness({ rpc: (m) => {
    if (m === 'jobs') { jobsCalls += 1; return { ok: true, data: { jobs: [{ id: '1', state: 'running', title: 'X', percent: 5 }], counts: { running: 1 }, next_cursor: null } }; }
    if (m === 'cancel') return { ok: false, error: 'The job is not waiting.' };
    return { ok: true, data: {} };
  } });
  await h.flush(); await h.flush(); await h.flush();
  const cancelBtn = h.byId.downloadList.children[0].children.find((c) => c.className === 'actions').children[0];
  const before = jobsCalls;
  await cancelBtn.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.queueStatus.textContent, 'The job is not waiting.');
  assert.equal(jobsCalls, before);
});

test('a refresh that changes only a job\'s progress keeps its card in place', async () => {
  let percent = 10;
  const h = harness({ rpc: (m) => m === 'jobs' ? { ok: true, data: { jobs: [
    { id: 'a', state: 'running', title: 'A', percent }], counts: { running: 1 }, next_cursor: null } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  const card = h.byId.downloadList.children[0];
  const progress = card.children.find((c) => c.tagName === 'PROGRESS');
  assert.equal(progress.value, 10);
  percent = 80;
  await h.byId.refresh.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.downloadList.children[0], card, 'the same card element is kept');
  assert.equal(progress.value, 80, 'its progress bar moved');
});

test('diagnostics page renders the tool cards and the library/cache lines', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  // Open the diagnostics page (clicks the .nav button with data-page='diagnostics').
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.diagnosticConnection.textContent, /Connected · v3\.0\.0 · nativeMessaging/);
  assert.equal(h.byId.outputPath.textContent, 'C:\\Music');
  assert.match(h.byId.diagStatus.textContent, /All required executables detected/);
  // Two tool cards + one library card.
  assert.equal(h.byId.tools.children.length, 3);
  const toolNames = h.byId.tools.children.map((c) => c.children[0].textContent);
  assert.ok(toolNames.some((t) => /ffmpeg/.test(t)), 'ffmpeg tool card present');
  assert.ok(toolNames.some((t) => /yt[_-]dlp|yt.dl/i.test(t)), 'yt-dlp tool card present');
  const libCard = h.byId.tools.children[2];
  assert.match(libCard.textContent, /Library & cache/);
  assert.match(libCard.textContent, /5\.0 MB/);
  assert.match(libCard.textContent, /10\.0 GB/);
});

test('diagnostics reports a missing required tool as a problem to repair', async () => {
  const h = harness({ rpc: (m) => m === 'diagnostics' ? { ok: true, data: {
    requirements_ok: false, issues: ['yt-dlp is missing'],
    tools: { yt_dlp: { installed: false, version: '', path: '', source: 'missing', owned: false } },
    database: null, cache_bytes: 0, free_bytes: 0, log_file: '',
  } } : { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: '' } } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.diagStatus.textContent, /Problems: yt-dlp is missing/);
});

test('an enabled update check shows the available release with verification guidance (Stage F)', async () => {
  const h = harness({ storage: { checkForUpdates: true }, rpc: (m) => {
    if (m === 'updatecheck') return { ok: true, data: { enabled: true, state: 'available', latest: '9.9.9', url: 'https://example.invalid/releases/v9.9.9', current: '2.7.2' } };
    if (m === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    if (m === 'health') return { ok: true, data: { version: '3.0.0', protocol: 2, transport: 'nativeMessaging', output: '' } };
    return { ok: true, data: { jobs: [], counts: {} } };
  } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.updateStatus.textContent, /Update available: v9\.9\.9/);
  assert.match(h.byId.updateStatus.textContent, /SHA256SUMS\.txt/);
  assert.equal(h.byId.checkForUpdates.checked, true);
});

test('explainConnection turns a "forbidden" message into a manifest-key hint naming the id', async () => {
  const h = harness({ rpc: () => ({ ok: false, error: 'Native host forbidden' }) });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  // The diagnostics page surfaces the explained hint. The extension id is the harness chrome.runtime.id.
  assert.match(h.byId.diagStatus.textContent, /Brave blocked this extension.*ext-id/);
  assert.match(h.byId.diagStatus.textContent, /lliokngbogdlnnjffdfgdjabpmjpobab/);
});

test('checkDependencies forces a reconnect (reconnect then health fallback)', async () => {
  const calls = [];
  const h = harness({ rpc: (m) => {
    calls.push(m);
    if (m === 'reconnect') return { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (m === 'health') return { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (m === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    return { ok: true, data: {} };
  } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  calls.length = 0;
  await h.byId.checkDependencies.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.ok(calls.includes('reconnect'), 'checkDependencies tries reconnect first');
});

test('formatBytes handles finite, huge and non-finite inputs', async () => {
  // formatBytes is not exported; we probe it indirectly through the diagnostics cache/free lines.
  const h = harness({ rpc: (m) => m === 'diagnostics' ? { ok: true, data: {
    requirements_ok: true, issues: [], tools: {},
    database: null, cache_bytes: Number.POSITIVE_INFINITY, free_bytes: 0, log_file: '' } }
    : { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: '' } } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.tools.children[0].textContent, /unknown/);
});

test('clearFinished reports the removed count', async () => {
  const h = harness({ rpc: (m) => m === 'clear' ? { ok: true, data: { removed: 5 } }
    : m === 'jobs' ? { ok: true, data: { jobs: [], counts: {}, next_cursor: null } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  // Two-step confirm: first click arms only.
  await h.byId.clearFinished.click();
  await h.flush();
  assert.equal(h.byId.clearFinished.textContent, 'Confirm clear?');
  assert.equal(h.sent.filter((m) => m.method === 'clear').length, 0);
  await h.byId.clearFinished.click();
  await h.flush(); await h.flush();
  assert.match(h.byId.queueStatus.textContent, /5 finished jobs cleared from history\. Downloaded files were not changed\./);
});

test('Phase 5: while disconnected the queue list says unavailable and stats stay dashes', async () => {
  const h = harness({ rpc: (m) => m === 'jobs' ? { ok: false, error: 'helper missing' } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  // Navigating to the queue page must not turn "never loaded" into a confident empty queue.
  const nav = h.document.querySelectorAll('.nav').find((b) => b.dataset.page === 'downloads');
  await nav.click();
  await h.flush();
  assert.match(h.byId.downloadList.textContent, /Queue unavailable while the helper is disconnected/);
  assert.notEqual(h.byId.statActive.textContent, '0', 'stats must not claim zero jobs before any successful read');
});

test('changing a setting persists it and confirms', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  h.byId.normalize.checked = false;
  h.byId.normalize._listeners.change[0]();
  await h.flush();
  assert.equal(h.storage.normalize, false);
  assert.match(h.byId.settingsStatus.textContent, /Preferences saved/);
});

test('the dashboard format dropdown persists and is sent with a quick download', async () => {
  const h = harness({ rpc: (m, p) => {
    if (m === 'enqueue') return { ok: true, data: { added: [p.url ? 'id1' : 'id0'], duplicate: [], existing: [] } };
    if (m === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    return { ok: true, data: {} };
  } });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.format.value, 'wav', 'default format');
  h.byId.format.value = 'flac';
  h.byId.format._listeners.change[0]();   // fire the change listener so the choice is persisted
  await h.flush();
  assert.equal(h.storage.format, 'flac', 'format change was persisted');
  h.byId.singleUrl.value = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ';
  await h.byId.singleAdd.click();
  await h.flush(); await h.flush();
  const enqueueCall = h.sent.find((m) => m.method === 'enqueue');
  assert.equal(enqueueCall.params.format, 'flac', 'quick download carries the selected format');
});

test('advanced options are collapsed by default and expand on toggle in the dashboard', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.advancedSettings.hidden, true, 'collapsed by default');
  await h.byId.advancedToggle.click();
  await h.flush();
  assert.equal(h.byId.advancedSettings.hidden, false, 'expanded after toggle');
  assert.equal(h.storage.advanced_open, true, 'expanded state persisted');
});

test('the Overview audio profile follows the saved format', async () => {
  // Regression (real-browser run at 2.5.0): the Overview described "24-bit PCM WAV" whatever
  // format the user had chosen, because the text was written into the page.
  const wav = harness();
  await wav.flush(); await wav.flush(); await wav.flush();
  assert.equal(wav.byId.profileBits.textContent, '24');
  assert.equal(wav.byId.profileFormat.textContent, '24-bit PCM WAV');
  assert.match(wav.byId.profileNote.textContent, /largest files/);
  for (const [format, bits, name, note] of [
    ['flac', '24', '24-bit FLAC', /Lossless/],
    ['mp3', '320', 'MP3 · 320 kbps', /Lossy/],
  ]) {
    const h = harness({ storage: { format } });
    await h.flush(); await h.flush(); await h.flush();
    assert.equal(h.byId.profileBits.textContent, bits, `${format}: the big number`);
    assert.equal(h.byId.profileFormat.textContent, name, `${format}: the name`);
    assert.match(h.byId.profileNote.textContent, note, `${format}: the description`);
  }
});

test('the audio profile changes with the format dropdown', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  for (const [format, name] of [['mp3', 'MP3 · 320 kbps'], ['flac', '24-bit FLAC'], ['wav', '24-bit PCM WAV']]) {
    h.byId.format.value = format;
    h.byId.format._listeners.change[0]();
    await h.flush(); await h.flush();
    assert.equal(h.byId.profileFormat.textContent, name, `${format}: the name`);
  }
  // A value the page has no description for falls back to WAV text, never to "undefined".
  h.byId.format.value = 'ogg';
  h.byId.format._listeners.change[0]();
  await h.flush();
  assert.equal(h.byId.profileFormat.textContent, '24-bit PCM WAV');
  assert.equal(h.byId.profileNote.textContent.includes('undefined'), false);
});

test('the sidebar shows the installed version from the manifest, not a page literal', async () => {
  // Regression (real-browser run at 2.5.0): the popup header said v2.4 in the 2.5.0 build.
  const h = harness({ version: '2.5.0' });
  await h.flush();
  assert.equal(h.byId.appVersion.textContent, 'v2.5.0');
});

test('clearFinished resets extraPages so cleared jobs from page 2 do not reappear', async () => {
  let cleared = false;
  let page = 0;
  const h = harness({ rpc: (m) => {
    if (m === 'clear') { cleared = true; return { ok: true, data: { removed: 2 } }; }
    if (m !== 'jobs') return { ok: true, data: {} };
    if (cleared) return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    page += 1;
    if (page === 1) return { ok: true, data: { jobs: [{ id: 'a', state: 'done', title: 'Page1', percent: 100 }], counts: { done: 2 }, next_cursor: 'c1' } };
    return { ok: true, data: { jobs: [{ id: 'b', state: 'done', title: 'Page2', percent: 100 }], counts: { done: 2 }, next_cursor: null } };
  } });
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.loadMore.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.downloadList.children.length, 2);
  await h.byId.clearFinished.click();   // arm
  await h.byId.clearFinished.click();   // confirm
  await h.flush(); await h.flush();
  assert.equal(h.byId.downloadList.children.length, 1);
  assert.match(h.byId.downloadList.children[0].textContent, /No matching jobs/);
});

test('quickDownload and preview reject empty URLs without sending a native RPC', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  const sentBefore = h.sent.length;
  h.byId.singleUrl.value = '   ';
  await h.byId.singleAdd.click();
  h.byId.playlistUrl.value = '   ';
  await h.byId.preview.click();
  await h.flush();
  assert.equal(h.sent.length, sentBefore, 'empty inputs do not hit native messaging');
  assert.match(h.byId.singleStatus.textContent, /YouTube video URL/);
  assert.match(h.byId.importStatus.textContent, /YouTube playlist URL/);
});

test('the playlist preview validates the link and sends the canonical playlist URL', async () => {
  const h = harness({ rpc: (m) => m === 'preview'
    ? { ok: true, data: { title: 'Mix', count: 1, truncated: false, items: [{ id: 'v1', title: 'One', artist: 'A' }] } }
    : m === 'jobs' ? { ok: true, data: { jobs: [], counts: {}, next_cursor: null } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  h.byId.playlistUrl.value = 'https://youtu.be/dQw4w9WgXcQ?list=PLtest12345678';
  await h.byId.preview.click();
  await h.flush();
  assert.equal(h.sent.some((m) => m.method === 'preview'), false, 'a video link is no playlist link');
  assert.match(h.byId.importStatus.textContent, /Paste a supported YouTube playlist URL\./);
  h.byId.playlistUrl.value = 'https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=PLtest12345678';
  await h.byId.preview.click();
  await h.flush(); await h.flush();
  assert.equal(h.sent.find((m) => m.method === 'preview').params.url, 'https://www.youtube.com/playlist?list=PLtest12345678');
  assert.equal(h.byId.playlistPreview.hidden, false);
  assert.equal(h.byId.previewItems.children.length, 1);
});

test('an enqueue answer without the three lists is reported as nothing added, not as an error', async () => {
  const h = harness({ rpc: (m) => m === 'enqueue' ? { ok: true, data: {} }
    : m === 'jobs' ? { ok: true, data: { jobs: [], counts: {}, next_cursor: null } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  h.byId.singleUrl.value = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ';
  await h.byId.singleAdd.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.singleStatus.textContent, '0 queued · 0 already queued · 0 already downloaded');
  assert.equal(h.byId.singleAdd.disabled, false);
});

test('a jobs answer without a list shows the empty hint and zeroes, not "undefined"', async () => {
  const h = harness({ rpc: (m) => m === 'jobs' ? { ok: true, data: { counts: 'x' } } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.statActive.textContent, '0');
  assert.equal(h.byId.connection.textContent, 'Connected');
  assert.equal(h.byId.downloadList.children.length, 1);
  assert.match(h.byId.downloadList.children[0].textContent, /No matching jobs/);
});

test('the active YouTube tab prefills the quick-download and playlist fields', async () => {
  const video = harness({ tabs: [{ url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=9' }] });
  await video.flush(); await video.flush();
  assert.equal(video.byId.singleUrl.value, 'https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=9');
  assert.equal(video.byId.playlistUrl.value, '');
  const playlist = harness({ tabs: [{ url: 'https://www.youtube.com/playlist?list=PLtest12345678' }] });
  await playlist.flush(); await playlist.flush();
  assert.equal(playlist.byId.singleUrl.value, '', 'a playlist page is no video');
  assert.equal(playlist.byId.playlistUrl.value, 'https://www.youtube.com/playlist?list=PLtest12345678');
  // The `list=` parameter of a watch page is a playlist too; it prefills both fields.
  const both = harness({ tabs: [{ url: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=PLtest12345678' }] });
  await both.flush(); await both.flush();
  assert.ok(both.byId.singleUrl.value && both.byId.playlistUrl.value);
  const other = harness({ tabs: [{ url: 'https://example.com/watch?v=dQw4w9WgXcQ' }] });
  await other.flush(); await other.flush();
  assert.equal(other.byId.singleUrl.value + other.byId.playlistUrl.value, '', 'another site prefills nothing');
});

test('navigation marks the open page with aria-current and leaves the others unmarked', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  const current = () => Object.fromEntries(NAV.map((name) => [name, h.document.nav(name).getAttribute('aria-current')]));
  // The dashboard opens on the Overview, where the HTML marks the first button itself.
  for (const name of NAV) h.document.nav(name).setAttribute('aria-current', name === 'overview' ? 'page' : 'false');
  assert.deepEqual(current(), { overview: 'page', downloads: 'false', library: 'false', analytics: 'false', assistant: 'false', settings: 'false', diagnostics: 'false' });
  await h.document.nav('settings').click();
  await h.flush();
  assert.deepEqual(current(), { overview: 'false', downloads: 'false', library: 'false', analytics: 'false', assistant: 'false', settings: 'page', diagnostics: 'false' });
  assert.equal(h.byId.heading.textContent, 'Audio settings');
  assert.equal(h.byId['page-settings'].hidden, false);
  assert.equal(h.byId['page-overview'].hidden, true);
});

function findByClass(el, cls) {
  if (el.className && String(el.className).split(/\s+/).includes(cls)) return el;
  for (const c of el.children || []) { const f = findByClass(c, cls); if (f) return f; }
  return null;
}

test('overview health strip mirrors connected and disconnected states', async () => {
  const up = harness();
  await up.flush(); await up.flush(); await up.flush();
  assert.equal(up.byId.ovConnText.textContent, 'Connected');
  assert.ok(up.byId.ovSignal.classList.contains('online'));
  assert.equal(up.byId.goDiagnostics2.hidden, true);
  const down = harness({ rpc: () => ({ ok: false, error: 'Native helper disconnected' }) });
  await down.flush(); await down.flush(); await down.flush();
  assert.equal(down.byId.ovConnText.textContent, 'Disconnected');
  assert.equal(down.byId.ovSignal.classList.contains('online'), false);
  assert.equal(down.byId.goDiagnostics2.hidden, false);
  assert.match(down.byId.ovConnHint.textContent, /Diagnostics|setup/);
});

test('job rows show a fallback tile, percentage and the last error', async () => {
  const job = { id: 'j1', video_id: 'vid1', state: 'error', title: 'Bad Song', message: 'failed', last_error: 'network boom', percent: 37 };
  const h = harness({ rpc: (m) => m === 'jobs'
    ? { ok: true, data: { jobs: [job], counts: { error: 1 }, next_cursor: null } }
    : m === 'health' ? { ok: true, data: { version: '3.0.1', transport: 'nativeMessaging', output: 'C:\\Music' } }
    : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  const card = h.byId.downloadList.children[0];
  assert.ok(findByClass(card, 'jobart'), 'fallback artwork tile is rendered');
  assert.equal(findByClass(card, 'jobpct').textContent, '37%');
  assert.equal(findByClass(card, 'joberror').textContent, 'network boom');
});

test('bulk cancel arms first and only then cancels the loaded queued jobs', async () => {
  const job = { id: 'j9', video_id: 'vid9', state: 'queued', title: 'Waiting', message: 'Waiting in queue…' };
  const h = harness({ rpc: (m) => m === 'jobs'
    ? { ok: true, data: { jobs: [job], counts: { queued: 1 }, next_cursor: null } }
    : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  const cancels = () => h.sent.filter((m) => m.method === 'cancel').length;
  await h.byId.cancelQueued.click();
  await h.flush();
  assert.equal(cancels(), 0, 'first click only arms the confirmation');
  assert.equal(h.byId.cancelQueued.textContent, 'Confirm cancel?');
  await h.byId.cancelQueued.click();
  await h.flush(); await h.flush();
  assert.equal(cancels(), 1);
  assert.equal(h.byId.cancelQueued.disabled, false, 'bulk buttons re-enable after the run');
});

test('playlist preview shows duration and in-queue state; import marks each row truthfully', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'jobs') return { ok: true, data: { jobs: [{ id: 'j1', video_id: 'vidA', state: 'queued', title: 'A' }], counts: { queued: 1 }, next_cursor: null } };
    if (m === 'preview') return { ok: true, data: { title: 'Mix', count: 2, truncated: false, items: [
      { id: 'vidA', title: 'A', artist: 'X', duration: 187 }, { id: 'vidB', title: 'B', artist: 'Y', duration: 65 }] } };
    if (m === 'enqueue') return { ok: true, data: { added: [], duplicate: ['vidA'], existing: ['vidB'] } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  h.byId.playlistUrl.value = 'https://www.youtube.com/playlist?list=PLtest12345678';
  await h.byId.preview.click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.previewItems.children.length, 2);
  const rowA = h.byId.previewItems.children[0];
  assert.match(rowA.textContent, /3:07/);
  assert.equal(findByClass(rowA, 'badge').textContent, 'In queue');
  await h.byId.importSelected.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(findByClass(h.byId.previewItems.children[0], 'badge').textContent, 'Already queued');
  assert.equal(findByClass(h.byId.previewItems.children[1], 'badge').textContent, 'Already downloaded');
  assert.equal(h.byId.preview.disabled, false, 'preview re-enables after import settles');
});

test('library list settles to unavailable (never endless Loading) when search fails', async () => {
  const h = harness({ rpc: (m) => m === 'library.search' ? { ok: false, error: 'helper down' } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush();
  assert.match(h.byId.libList.textContent, /unavailable while the helper is disconnected/);
  assert.equal(h.byId.libStatus.textContent, 'helper down');
});

test('a failed track fetch reports where the user can see it', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'library.search') return { ok: true, data: { tracks: [LIB_TRACK], next_cursor: null } };
    if (m === 'library.get') return { ok: false, error: 'track gone' };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.libStatus.textContent, 'track gone');
});

test('detail tabs keep the track identifiable and dirty edits block switching until discarded', async () => {
  const track2 = { ...LIB_TRACK, id: 'b'.repeat(32), title: 'Second Song' };
  const h = harness({ rpc: (m, p) => {
    if (m === 'library.search') return { ok: true, data: { tracks: [LIB_TRACK, track2], next_cursor: null } };
    if (m === 'library.get') return { ok: true, data: p.id === track2.id ? track2 : LIB_TRACK };
    if (m === 'media.session') return { ok: true, data: { base_url: 'http://127.0.0.1:9', token: 't' } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  const row1 = h.byId.libList.children[0].children[1];
  assert.equal(row1.getAttribute('aria-current'), 'false');
  await row1.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.libDetailTitle.textContent, 'Midnight Run');
  assert.equal(h.byId.libList.children[0].children[1].getAttribute('aria-current'), 'true');
  const img = (function findImg(el) { if (el.tagName === 'IMG') return el; for (const c of el.children || []) { const f = findImg(c); if (f) return f; } return null; })(h.byId.libList.children[0]);
  assert.ok(img && img.dataset.trackId === LIB_TRACK.id, 'row artwork is requested by track id');
  h.byId.dtMetadataBtn.click();
  await h.flush();
  assert.equal(h.byId.detailTabMetadata.hidden, false);
  assert.equal(h.byId.detailTabOverview.hidden, true);
  assert.equal(h.byId.libDetailTitle.textContent, 'Midnight Run', 'track stays identifiable across subviews');
  h.byId.mdTitle.value = 'Changed Title';
  await h.byId.libList.children[1].children[1].click();
  await h.flush();
  assert.equal(h.byId.dirtyBar.hidden, false, 'dirty guard intercepts the switch');
  assert.equal(h.byId.libDetailTitle.textContent, 'Midnight Run', 'still on the edited track');
  await h.byId.dirtyDiscard.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.libDetailTitle.textContent, 'Second Song');
  assert.equal(h.byId.dirtyBar.hidden, true);
});

test('player seek slider commits on input and persists the position', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush();
  await h.document.click('libPlay');
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  h.byId.pbSeek.value = '500'; // 500/1000 of 200 s = 100 s
  for (const fn of h.byId.pbSeek._listeners.input || []) fn({ target: h.byId.pbSeek });
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.storage['bmd.player']?.position, 100);
  assert.match(h.byId.pbSeek.getAttribute('aria-valuetext') || '', /of/);
});

async function openLibraryTrack(h) {
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush();
}
function fireInput(h, id) {
  const el = h.byId[id];
  for (const fn of h.byId.detailTabMetadata._listeners.input || []) fn({ target: el });
}

test('metadata save is refused client-side for out-of-range BPM, with the field marked', async () => {
  const h = harness({ rpc: libraryRpc() });
  await openLibraryTrack(h);
  h.byId.mdBpm.value = '999';
  await h.byId.mdApply.click();
  await h.flush();
  assert.equal(h.sent.some((m) => m.method === 'metadata.update'), false);
  assert.match(h.byId.mdStatus.textContent, /BPM must be between 30 and 300/);
  assert.equal(h.byId.mdBpm.getAttribute('aria-invalid'), 'true');
  assert.ok(h.byId.mdStatus.classList.contains('err'));
});

test('editing fields warns about unsaved changes; artwork URL previews; rename preview explains bad variables', async () => {
  const h = harness({ rpc: libraryRpc() });
  await openLibraryTrack(h);
  h.byId.mdTitle.value = 'Changed Title';
  fireInput(h, 'mdTitle');
  assert.match(h.byId.mdStatus.textContent, /Unsaved changes/);
  h.byId.mdArtUrl.value = 'https://example.com/cover.jpg';
  fireInput(h, 'mdArtUrl');
  assert.equal(h.byId.mdArtPreview.hidden, false);
  assert.equal(h.byId.mdArtPreview.src, 'https://example.com/cover.jpg');
  h.byId.rnTemplate.value = '{artist}/{bogus}';
  fireInput(h, 'rnTemplate');
  assert.match(h.byId.rnPreview.textContent, /Unknown variable \{bogus\}/);
  h.byId.rnTemplate.value = '{artist}/{album}/{track_no} - {title}';
  fireInput(h, 'rnTemplate');
  assert.match(h.byId.rnPreview.textContent, /The Examples\/Nights\/.*Changed Title/);
});

test('filename parse arms before overwriting dirty fields', async () => {
  const h = harness({ rpc: libraryRpc() });
  await openLibraryTrack(h);
  h.byId.mdTitle.value = 'Edited';
  const parses = () => h.sent.filter((m) => m.method === 'metadata.parse_filename').length;
  await h.byId.fnParse.click();
  await h.flush();
  assert.equal(parses(), 0, 'first click only arms');
  assert.equal(h.byId.fnParse.textContent, 'Confirm replace edits?');
  await h.byId.fnParse.click();
  await h.flush(); await h.flush();
  assert.equal(parses(), 1);
});

test('audio studio enables only the selected operation parameters and explains the operation', async () => {
  const h = harness({ rpc: libraryRpc() });
  await openLibraryTrack(h);
  assert.match(h.byId.auOpHelp.textContent, /Normalize loudness/);
  assert.equal(h.byId.auTp.disabled, true, 'true-peak ceiling only applies to limit');
  h.byId.auOp.value = 'trim';
  for (const fn of h.byId.auOp._listeners.change || []) fn({ target: h.byId.auOp });
  assert.equal(h.byId.auTrimLead.disabled, false);
  assert.match(h.byId.auOpHelp.textContent, /Trim leading\/trailing silence/);
  assert.match(h.byId.auInput.textContent, /midnight\.flac/, 'input file is named before processing');
});

test('intelligence tab groups measurements and labels BPM/key as estimates', async () => {
  const h = harness({ rpc: libraryRpc() });
  await openLibraryTrack(h);
  const text = h.byId.libIntelBody.textContent;
  assert.match(text, /measured estimates, not guaranteed facts/);
  assert.match(text, /Detection \(measured estimates\)/);
  assert.match(text, /128/, 'track BPM from the track record is shown');
});

function statsData(overrides = {}) {
  return {
    library: { tracks: 5, bytes: 1000, artists: 2, albums: 1, by_format: [{ format: 'flac', bytes: 1000 }] },
    downloads: { by_day: [], success_rate: 0.9 },
    bpm_distribution: [{ range: '110-130', count: 3 }], keys: { '8A': 2 }, top_artists: [{ artist: 'A'.repeat(40), count: 5 }],
    analysis: { analysed_pct: 40, has_bpm_pct: 80, has_key_pct: 60 },
    metadata_completeness: { title_pct: 100, artist_pct: 100, album_pct: 80 },
    duplicate_candidates: { same_size_groups: 0, same_title_artist_groups: 0 },
    ...overrides };
}

test('analytics downloads chart aggregates long ranges weekly and labels the range', async () => {
  const byDay = Array.from({ length: 40 }, (_, i) => ({ day: new Date(Date.UTC(2026, 0, 1 + i)).toISOString().slice(0, 10), count: 1 }));
  const h = harness({ rpc: (m) => m === 'stats.overview' ? { ok: true, data: statsData({ downloads: { by_day: byDay, success_rate: 1 } }) } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('analytics').click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.anDownloadsTitle.textContent, 'Downloads (last 30 days)');
  assert.equal(h.byId.anDownloads.children.length, 6, '40 days aggregate to 6 weekly bars, no silent tail truncation');
  assert.match(h.byId.anDownloads.children[0].textContent, /Week of 2026-01-01/);
});

test('analytics settles to unavailable (not blank) when the helper is down, and notes empty libraries', async () => {
  const down = harness({ rpc: (m) => m === 'stats.overview' ? { ok: false, error: 'helper down' } : { ok: true, data: {} } });
  await down.flush(); await down.flush(); await down.flush();
  await down.document.nav('analytics').click();
  await down.flush(); await down.flush();
  assert.match(down.byId.anCards.textContent, /unavailable while the helper is disconnected/);
  assert.ok(down.byId.anStatus.classList.contains('err'));
  const empty = harness({ rpc: (m) => m === 'stats.overview'
    ? { ok: true, data: statsData({ library: { tracks: 0, bytes: 0, artists: 0, albums: 0, by_format: [] },
        analysis: { analysed_pct: 0, has_bpm_pct: 0, has_key_pct: 0 } }) }
    : { ok: true, data: {} } });
  await empty.flush(); await empty.flush(); await empty.flush();
  await empty.document.nav('analytics').click();
  await empty.flush(); await empty.flush();
  assert.match(empty.byId.anStatus.textContent, /No tracks yet/);
});

function findButtonByText(el, text) {
  if (el.tagName === 'BUTTON' && (el.textContent || '').includes(text)) return el;
  for (const c of el.children || []) { const f = findButtonByText(c, text); if (f) return f; }
  return null;
}
const aiStatus = (over = {}) => ({ enabled: false, provider: 'none', model: '', key_set: false, endpoint_host: '', ...over });

test('assistant config fields follow the provider (none disables, ollama needs no key)', async () => {
  const h = harness({ rpc: (m) => m === 'assistant.status' ? { ok: true, data: aiStatus() } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('assistant').click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.asConfigGrid.disabled, true);
  h.byId.asProvider.value = 'openai-compatible';
  for (const fn of h.byId.asProvider._listeners.change || []) fn({ target: h.byId.asProvider });
  assert.equal(h.byId.asConfigGrid.disabled, false);
  assert.equal(h.byId.asKey.disabled, false);
  h.byId.asProvider.value = 'ollama';
  for (const fn of h.byId.asProvider._listeners.change || []) fn({ target: h.byId.asProvider });
  assert.equal(h.byId.asKey.disabled, true, 'local Ollama needs no API key field');
});

test('assistant save refuses a non-loopback http endpoint before any RPC', async () => {
  const h = harness({ rpc: (m) => m === 'assistant.status' ? { ok: true, data: aiStatus() } : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('assistant').click();
  await h.flush(); await h.flush();
  h.byId.asEnabled.checked = true;
  h.byId.asProvider.value = 'openai-compatible';
  h.byId.asEndpoint.value = 'http://example.com/v1';
  await h.byId.asSave.click();
  await h.flush();
  assert.equal(h.sent.some((m) => m.method === 'assistant.configure'), false);
  assert.match(h.byId.asStatus.textContent, /https|loopback/);
  assert.equal(h.byId.asEndpoint.getAttribute('aria-invalid'), 'true');
});

test('assistant save warns when an enabled cloud provider has no key', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'assistant.status') return { ok: true, data: aiStatus() };
    if (m === 'assistant.configure') return { ok: true, data: { enabled: true, provider: 'openai-compatible', key_set: false } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('assistant').click();
  await h.flush(); await h.flush();
  h.byId.asEnabled.checked = true;
  h.byId.asProvider.value = 'openai-compatible';
  await h.byId.asSave.click();
  await h.flush(); await h.flush();
  assert.equal(h.sent.filter((m) => m.method === 'assistant.configure').length, 1);
  assert.match(h.byId.asStatus.textContent, /No API key saved/);
  assert.ok(h.byId.asStatus.classList.contains('warn'));
});

test('assistant chat cannot be double-sent and suggestion cards can be dismissed without applying', async () => {
  let chats = 0;
  const h = harness({ rpc: (m) => {
    if (m === 'assistant.status') return { ok: true, data: aiStatus({ enabled: true, provider: 'ollama' }) };
    if (m === 'assistant.conversations') return { ok: true, data: { conversations: [] } };
    if (m === 'assistant.chat') { chats++; return { ok: true, data: { reply: 'Try this.', conversation_id: 'c1', actions: [{ type: 'enqueue_track', label: 'Queue X', params: { url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ' } }] } }; }
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('assistant').click();
  await h.flush(); await h.flush();
  h.byId.asInput.value = 'hello';
  h.byId.asSend.click(); h.byId.asSend.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(chats, 1, 'second submit while in flight is ignored');
  const dismiss = findButtonByText(h.byId.asThread, 'Dismiss');
  assert.ok(dismiss, 'suggestion card offers Dismiss');
  await dismiss.click();
  await h.flush();
  assert.equal(h.sent.some((m) => m.method === 'enqueue'), false, 'dismissing applies nothing');
  await h.byId.asNewConv.click();
  await h.flush();
  assert.match(h.byId.asThread.textContent, /Ask about your library/);
});

test('diagnostics summary: healthy installation reports Healthy with version, protocol and extension ID', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'health') return { ok: true, data: { version: '3.0.1', protocol: 2, protocols_supported: [1, 2], transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (m === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    if (m === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.diagPill.textContent, 'Healthy');
  assert.equal(h.byId.diagSummary.dataset.state, 'healthy');
  assert.equal(h.byId.helperVersion.textContent, '3.0.1');
  assert.match(h.byId.diagProtocol.textContent, /Protocol 2/);
  assert.equal(h.byId.extensionId.textContent, 'ext-id');
  assert.match(h.byId.diagNextStep.textContent, /No action needed/);
  assert.ok(findByClass(h.byId.tools, 'tool-pill-healthy'), 'app-managed tool is marked Healthy');
  assert.ok(findByClass(h.byId.tools, 'tool-pill-missing'), 'missing tool is marked Missing');
});

test('diagnostics summary: an old helper is Incompatible with a setup next step', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'health') return { ok: true, data: { version: '2.7.2', protocol: 1, protocols_supported: [1], transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (m === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    if (m === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.diagPill.textContent, 'Incompatible');
  assert.match(h.byId.diagNextStep.textContent, /setup to update the helper|reload/);
});

test('diagnostics summary: a missing helper is Missing, not a generic failure', async () => {
  const h = harness({ rpc: (m) => m === 'health'
    ? { ok: false, error: 'Specified native messaging host not found.' }
    : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush();
  assert.equal(h.byId.diagPill.textContent, 'Missing');
  assert.equal(h.byId.diagnosticConnection.textContent, 'Disconnected');
  assert.match(h.byId.diagNextStep.textContent, /setup to install/);
});

test('diagnostics summary: health can pass while diagnostics fails — reported as Unknown, connection kept', async () => {
  const h = harness({ rpc: (m) => {
    if (m === 'health') return { ok: true, data: { version: '3.0.1', protocol: 2, protocols_supported: [1, 2], transport: 'nativeMessaging', output: 'C:\\Music' } };
    if (m === 'diagnostics') return { ok: false, error: 'boom' };
    if (m === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.diagPill.textContent, 'Unknown');
  assert.match(h.byId.diagStatus.textContent, /could not be completed/);
  assert.match(h.byId.diagnosticConnection.textContent, /Connected/);
});

test('library artwork mints one media session for concurrent rows, not one per row', async () => {
  const track2 = { ...LIB_TRACK, id: 'b'.repeat(32), title: 'Second Song' };
  const h = harness({ rpc: (m) => {
    if (m === 'library.search') return { ok: true, data: { tracks: [LIB_TRACK, track2], next_cursor: null } };
    if (m === 'media.session') return { ok: true, data: { base_url: 'http://127.0.0.1:9', token: 't' } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.sent.filter((m) => m.method === 'media.session').length, 1);
});

test('a superseded library search cannot overwrite the newer results', async () => {
  const resolvers = [];
  const track2 = { ...LIB_TRACK, id: 'b'.repeat(32), title: 'Second Song' };
  const h = harness({ rpc: (m) => m === 'library.search'
    ? new Promise((resolve) => resolvers.push(resolve))
    : { ok: true, data: {} } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush();
  assert.equal(resolvers.length, 1);
  h.byId.libSearch.value = 'second';
  h.byId.libSearchBtn.click(); // do not await: the handler awaits the deferred search below
  await h.flush();
  assert.equal(resolvers.length, 2);
  resolvers[1]({ ok: true, data: { tracks: [track2], next_cursor: null } });
  await h.flush(); await h.flush();
  resolvers[0]({ ok: true, data: { tracks: [LIB_TRACK], next_cursor: null } });
  await h.flush(); await h.flush();
  assert.match(h.byId.libList.textContent, /Second Song/);
  assert.doesNotMatch(h.byId.libList.textContent, /Midnight Run/);
});

test('analytics refresh is single-flight while a fetch is pending', async () => {
  let calls = 0; let release;
  const gate = new Promise((r) => { release = r; });
  const h = harness({ rpc: (m) => {
    if (m === 'stats.overview') { calls++; return gate.then(() => ({ ok: true, data: statsData() })); }
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('analytics').click();
  await h.flush();
  await h.byId.anRefresh.click();
  await h.flush();
  assert.equal(calls, 1, 'second refresh while pending is ignored');
  release();
  await h.flush(); await h.flush();
  await h.byId.anRefresh.click();
  await h.flush(); await h.flush();
  assert.equal(calls, 2, 'refresh works again after settling');
});

test('diagnostics re-entry is guarded without disabling the Run checks button', async () => {
  let releaseHealth;
  const gate = new Promise((r) => { releaseHealth = r; });
  const h = harness({ rpc: (m) => {
    if (m === 'health') return gate.then(() => ({ ok: true, data: { version: '3.0.1', protocol: 2, protocols_supported: [1, 2], transport: 'nativeMessaging', output: 'C:\\Music' } }));
    if (m === 'diagnostics') return { ok: true, data: diagnosticsReport() };
    if (m === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    return { ok: true, data: {} };
  }});
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('diagnostics').click(); // starts the page-open check (pending)
  await h.flush();
  assert.equal(h.byId.checkDependencies.disabled, false, 'button is never disabled by a running check');
  await h.byId.checkDependencies.click(); // re-entry while pending: must be a no-op
  await h.flush();
  assert.equal(h.sent.filter((m) => m.method === 'health').length, 1);
  releaseHealth();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.diagnosticConnection.textContent, /Connected/);
});

test('shell: page descriptions follow navigation and downloads tabs switch queue/import', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('downloads').click();
  await h.flush();
  assert.equal(h.byId.heading.textContent, 'Download queue');
  assert.match(h.byId.pageDesc.textContent, /queue, retries and playlist imports/);
  assert.equal(h.byId.dlTabQueue.hidden, false);
  assert.equal(h.byId.dlTabImport.hidden, true);
  h.byId.dlTabImportBtn.click();
  await h.flush();
  assert.equal(h.byId.dlTabImport.hidden, false);
  assert.equal(h.byId.dlTabQueue.hidden, true);
  assert.equal(h.byId.dlTabImportBtn.getAttribute('aria-selected'), 'true');
  assert.equal(h.byId.dlTabQueueBtn.getAttribute('aria-selected'), 'false');
  h.byId.dlTabQueueBtn.click();
  await h.flush();
  assert.equal(h.byId.dlTabQueue.hidden, false);
  assert.equal(h.byId.dlTabImport.hidden, true);
});

test('a navigation button for an unknown page changes nothing', async () => {
  const h = harness({ nav: [...NAV, 'nope'] });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('downloads').click();
  await h.flush();
  assert.equal(h.byId.heading.textContent, 'Download queue');
  const marks = () => [...NAV, 'nope'].map((name) => h.document.nav(name).getAttribute('aria-current'));
  const before = marks();
  await h.document.nav('nope').click();
  await h.flush();
  assert.equal(h.byId.heading.textContent, 'Download queue', 'the heading did not change');
  assert.equal(h.byId['page-downloads'].hidden, false, 'the open page did not change');
  assert.deepEqual(marks(), before, 'no page was marked or unmarked');
  assert.equal(marks().pop(), 'false', 'the unknown button is not the current page');
});

test('the active filter is the only one pressed for assistive technology', async () => {
  const h = harness({ rpc: () => ({ ok: true, data: { jobs: [], counts: {}, next_cursor: null } }) });
  await h.flush(); await h.flush(); await h.flush();
  const pressed = () => FILTERS.map((name) => h.document.filter(name).getAttribute('aria-pressed'));
  await h.document.filter('error').click();
  await h.flush(); await h.flush();
  assert.deepEqual(pressed(), ['false', 'false', 'false', 'false', 'true', 'false']);
  assert.equal(h.document.filter('error').classList.contains('active'), true);
});

test('a setting changed in the popup is reflected on the dashboard and its audio profile', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.storageListeners.length, 1, 'the dashboard registered one chrome.storage.onChanged listener');
  h.storageListeners[0]({ format: { newValue: 'mp3' }, normalize: { newValue: false } }, 'local');
  assert.equal(h.byId.format.value, 'mp3');
  assert.equal(h.byId.normalize.checked, false);
  assert.equal(h.byId.profileFormat.textContent, 'MP3 · 320 kbps', 'the profile follows the new format');
});

test('a setting that cannot be saved says so instead of failing silently', async () => {
  const h = harness();
  await h.flush(); await h.flush(); await h.flush();
  h.chrome.storage.local.set = async () => { throw new Error('Quota exceeded'); };
  h.byId.normalize.checked = false;
  h.byId.normalize._listeners.change[0]();
  await h.flush();
  assert.match(h.byId.settingsStatus.textContent, /The setting was not saved: Quota exceeded/);
});

const LIB_TRACK = { id: 'a'.repeat(32), title: 'Midnight Run', artist: 'The Examples', album: 'Nights',
  format: 'flac', duration_sec: 200, bpm: 128, camelot: '8A', file_present: true, path: 'C:\Music\midnight.flac',
  size: 2048, genre: 'Electronic', year: 2024, loudness_lufs: -16.2, artwork_source: 'none', key_sig: 'Am' };

function libraryRpc(overrides = {}) {
  return (method) => {
    if (method === 'health') return { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: 'C:\Music' } };
    if (method === 'jobs') return { ok: true, data: { jobs: [], counts: {}, next_cursor: null } };
    if (method === 'library.search') return { ok: true, data: { tracks: [LIB_TRACK], next_cursor: null } };
    if (method === 'library.get') return { ok: true, data: LIB_TRACK };
    if (method === 'library.stats') return { ok: true, data: { tracks: 1, bytes: 2048, missing_files: 0, by_format: [] } };
    if (method === 'library.consistency') return { ok: true, data: { total: 1, missing_files: [], size_drift: [], untagged: [] } };
    if (method === 'library.duplicates') return { ok: true, data: { groups: [{ class: 'exact_file_duplicate', track_ids: ['x', 'y'] }], hashed_files: 2 } };
    if (method === 'playlists.list') return { ok: true, data: { playlists: [{ id: 'b'.repeat(32), name: 'Favourites', kind: 'manual', manual_count: 0 }] } };
    if (method === 'playlists.get') return { ok: true, data: { id: 'b'.repeat(32), name: 'Favourites', kind: 'manual', tracks: [LIB_TRACK] } };
    if (method === 'media.session') return { ok: true, data: { base_url: 'http://127.0.0.1:9', token: 'tok' } };
    if (method === 'media.peaks') return { ok: true, data: { peaks: [0.1, 0.9, 0.4], duration_sec: 200 } };
    if (method === 'intelligence.report') return { ok: true, data: { loudness_lufs: -16.2, true_peak_dbtp: -1.4, clipping: {classification: 'none'}, dynamic_range_db: 9.5, silence: {silence_ratio: 0.02}, spectral: {centroid_hz: 1800, rolloff_hz: 8000, hf_energy_ratio: 0.01, band_energies: [0.3,0.3,0.2,0.1,0.05,0.03,0.01,0.005,0.005]}, source: {codec: 'flac', bit_rate_kbps: 900}, algo_version: 'bmd-intelligence-1' } };
    if (method === 'intelligence.analyse') return { ok: true, data: { loudness_lufs: -16.2, algo_version: 'bmd-intelligence-1' } };
    if (method === 'metadata.validate') return { ok: true, data: { valid: true, issues: [] } };
    if (method === 'metadata.update' || method === 'metadata.undo' || method === 'tracks.rename' || method.startsWith('audio.')) return { ok: true, data: { job: { id: 'd'.repeat(32) } } };
    if (method === 'metadata.batch') return { ok: true, data: { batch_id: 'e'.repeat(32), jobs: [{ id: 'd'.repeat(32) }] } };
    if (method === 'metadata.parse_filename') return { ok: true, data: { fields: { artist: 'Parsed Artist', title: 'Parsed Title' } } };
    if (method === 'status') return { ok: true, data: { state: 'done', message: 'done', result: { op: 'normalize', before: { format: 'flac', size_bytes: 1, loudness_lufs: -30 }, after: { format: 'flac', size_bytes: 2, loudness_lufs: -16 } } } };
    if (method === 'stats.overview') return { ok: true, data: { library: { tracks: 3, bytes: 6000, artists: 1, albums: 2, by_format: [{format: 'flac', count: 2, bytes: 4000}] }, downloads: { by_state: { done: 2, error: 1 }, success_rate: 0.667, by_day: [{day: '2026-12-13', state: 'done', count: 2}] }, bpm_distribution: [{range: '110-130', count: 1}], keys: { '8A': 1 }, top_artists: [{artist: 'The Examples', count: 3}], analysis: { analysed_pct: 33.3, has_bpm_pct: 33.3, has_key_pct: 33.3 }, metadata_completeness: { title_pct: 100, artist_pct: 100, album_pct: 66.7 }, duplicate_candidates: { same_size_groups: 1, same_title_artist_groups: 1 } } };
    if (method === 'assistant.status') return { ok: true, data: { enabled: true, provider: 'ollama', model: 'test', key_set: false, endpoint_host: '127.0.0.1' } };
    if (method === 'assistant.conversations') return { ok: true, data: { conversations: [] } };
    if (method === 'assistant.chat') return { ok: true, data: { reply: 'Try this track.', conversation_id: 'c'.repeat(32), actions: [{type: 'enqueue_track', label: 'Queue it', params: {url: 'https://www.youtube.com/watch?v=abcdefghijk'}, requires_confirm: true}] } };
    if (method === 'dj.recommend') return { ok: true, data: { seed: LIB_TRACK, recommendations: [{track: LIB_TRACK, score: 0.9, explanation: ['Same Camelot key 8A']}] } };
    if (overrides[method]) return overrides[method]();
    return { ok: true, data: {} };
  };
}

test('library page searches and shows tracks with stats', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.libStats.textContent, /1 tracks/);
  assert.equal(h.byId.libList.children.length, 1);
  assert.match(h.byId.libList.textContent, /Midnight Run/);
  assert.match(h.byId.libList.textContent, /128 BPM/);
  const search = h.sent.find((m) => m.method === 'library.search');
  assert.ok(search, 'library.search was issued on opening the page');
});

test('track detail shows intelligence fields and playlist add fires the right RPC', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();  // trackwrap > [checkbox, row button]
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.libDetailBody.textContent, /128 BPM/);
  assert.match(h.byId.libDetailBody.textContent, /8A/);
  assert.match(h.byId.libDetailBody.textContent, /-16\.2 LUFS/);
  assert.equal(h.byId.libDetail.hidden, false);
  h.byId.libPlaylistSelect.value = 'b'.repeat(32);  // shim selects do not auto-pick option 1
  await h.document.click('libAddToPlaylist');
  await h.flush();
  const add = h.sent.find((m) => m.method === 'playlists.add');
  assert.ok(add, 'playlists.add was issued');
  assert.equal(add.params.track_id, LIB_TRACK.id);
});

test('library health check reports duplicates without deleting anything', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.click('libCheck');
  await h.flush(); await h.flush();
  assert.match(h.byId.libCheckOut.textContent, /Exact duplicate files: 2 tracks/);
  assert.match(h.byId.libCheckOut.textContent, /nothing was deleted/);
});

test('queued job cards offer Boost, which reprioritizes at high priority', async () => {
  const job = { id: 'c'.repeat(32), title: 'Queued Song', state: 'queued', stage: 'queued', percent: 0, priority: 1 };
  const h = harness({ rpc: (method) => {
    if (method === 'health') return { ok: true, data: { version: '3.0.0', transport: 'nativeMessaging', output: 'C:\Music' } };
    if (method === 'jobs') return { ok: true, data: { jobs: [job], counts: { queued: 1 }, next_cursor: null } };
    return { ok: true, data: {} };
  } });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('downloads').click();
  await h.flush(); await h.flush();
  const card = h.byId.downloadList.children[0];
  const boost = card.children.flatMap((c) => c.children || []).find((b) => b.textContent === '↑ Boost')
    || card.children.flatMap((c) => (c.children || []).flatMap((d) => d.children || [])).find((b) => b.textContent === '↑ Boost');
  assert.ok(boost, 'Boost button rendered for a queued job below high priority');
  await boost.click();
  await h.flush(); await h.flush();
  const sent = h.sent.find((m) => m.method === 'priority');
  assert.ok(sent, 'priority RPC issued');
  assert.equal(sent.params.id, job.id);
  assert.equal(sent.params.priority, 2);
});

test('playback bar appears and fills when a library track is played', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();  // trackwrap > [checkbox, row button]
  await h.flush(); await h.flush(); await h.flush();
  await h.document.click('libPlay');
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.playbackBar.hidden, false, 'the persistent bar shows during playback');
  assert.match(h.byId.pbTitle.textContent, /Midnight Run/);
  assert.match(h.byId.pbArtist.textContent, /The Examples/);
  assert.ok(h.sent.some((m) => m.method === 'media.session'), 'a media session was minted');
  await h.document.click('pbToggle');
  await h.flush(); await h.flush();
  assert.match(h.byId.pbToggle.textContent, /▶|❚❚/);
});

test('track detail shows the intelligence report and deep analysis can be run', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();  // trackwrap > [checkbox, row button]
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.libIntelBody.textContent, /-16\.2 LUFS/);
  assert.match(h.byId.libIntelBody.textContent, /900 kbps measured/);
  await h.document.click('libAnalyse');
  await h.flush(); await h.flush(); await h.flush();
  assert.ok(h.sent.some((m) => m.method === 'intelligence.analyse'), 'deep analysis was requested');
  assert.match(h.byId.libIntelStatus.textContent, /Analysis complete/);
});

test('metadata studio saves only changed fields and reports validation', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  assert.equal(h.byId.mdTitle.value, 'Midnight Run');
  assert.equal(h.byId.mdKey.value, 'Am', 'Key field reads the key_sig column');
  assert.match(h.byId.mdIssues.textContent, /looks complete/);
  h.byId.mdTitle.value = 'Changed Title';
  await h.document.click('mdApply');
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  const sent = h.sent.find((m) => m.method === 'metadata.update');
  assert.ok(sent, 'metadata.update was issued');
  assert.deepEqual(Object.keys(sent.params.fields), ['title']);
  assert.equal(sent.params.fields.title, 'Changed Title');
});

test('filename parse fills the studio fields', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  await h.document.click('fnParse');
  await h.flush(); await h.flush();
  assert.equal(h.byId.mdArtist.value, 'Parsed Artist');
  assert.equal(h.byId.mdTitle.value, 'Parsed Title');
});

test('audio studio process sends the chosen operation and renders comparison', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  h.byId.auOp.value = 'normalize';
  await h.document.click('auApplyProcess');
  await h.flush(); await h.flush(); await h.flush(); await h.flush(); await h.flush();
  const sent = h.sent.find((m) => m.method === 'audio.process');
  assert.ok(sent, 'audio.process was issued');
  assert.equal(sent.params.op, 'normalize');
  assert.match(h.byId.auCompare.textContent, /Loudness after/);
});

test('analytics page renders local statistics from the host', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('analytics').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.anCards.textContent, /Tracks/);
  assert.match(h.byId.anCards.textContent, /67%/);
  assert.match(h.byId.anFormats.textContent, /FLAC/);
  assert.match(h.byId.anBpm.textContent, /110-130/);
});

test('assistant chat renders the reply and confirms actions explicitly', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('assistant').click();
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.asStatus.textContent, /enabled \(ollama\)/);
  h.byId.asInput.value = 'find 128 BPM in 8A';
  await h.document.click('asSend');
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.asThread.textContent, /Try this track/);
  assert.ok(h.sent.some((m) => m.method === 'assistant.chat'), 'chat RPC issued');
  const card = h.byId.asThread.children.flatMap((c) => (c.children || []).flatMap((d) => d.children || []))
    .find((el) => el.textContent === 'Apply (confirm)');
  assert.ok(card, 'action card has an explicit confirm button');
  await card.click();
  await h.flush(); await h.flush(); await h.flush();
  assert.ok(h.sent.some((m) => m.method === 'enqueue'), 'confirming the card enqueues');
});

test('dj recommendations render with explanations', async () => {
  const h = harness({ rpc: libraryRpc() });
  await h.flush(); await h.flush(); await h.flush();
  await h.document.nav('library').click();
  await h.flush(); await h.flush(); await h.flush();
  await h.byId.libList.children[0].children[1].click();
  await h.flush(); await h.flush(); await h.flush(); await h.flush();
  await h.document.click('djRecommendBtn');
  await h.flush(); await h.flush(); await h.flush();
  assert.match(h.byId.djResults.textContent, /Same Camelot key 8A/);
  assert.match(h.byId.djStatus.textContent, /heuristic/);
});
