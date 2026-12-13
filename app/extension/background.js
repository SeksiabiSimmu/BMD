'use strict';
// Shared link rules and option defaults live in common.js (loaded by the pages too).
importScripts('common.js');
// The service worker: the only code that talks to the native helper, over Native Messaging (no
// localhost server, no shared token). The popup, the dashboard and the content script hand it their
// requests; nothing else in the extension can reach the helper.
// The native port is kept open. After a disconnect, a read-only request is sent again once. A
// state-changing request is also sent again once (each of them is idempotent in the helper), and if
// that does not get an answer either, the caller is told that the outcome is unknown.
const NATIVE_HOST = 'com.bravemusic.downloader';
const ALARM = 'bmd-v2-queue-watch';
const MENU_PAGE = 'bmd-current-track';
const MENU_LINK = 'bmd-linked-track';
const PAGE_HOSTS = new Set(['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com']);
const DEFAULTS = {...OPTION_DEFAULTS};
const READ_ONLY = new Set(['health','diagnostics','jobs','status','preview','updatecheck',
  'library.search','library.get','library.facets','library.stats','library.duplicates','library.consistency',
  'playlists.list','playlists.get','media.session','media.peaks','intelligence.report',
  'metadata.parse_filename','metadata.validate','assistant.status','assistant.suggest',
  'assistant.conversations','assistant.conversation','dj.recommend','dj.playlist','stats.overview']);
const MUTATING = new Set(['enqueue','cancel','retry','clear','priority','library.remove',
  'playlists.create','playlists.delete','playlists.add','playlists.remove','intelligence.analyse',
  'metadata.update','metadata.batch','metadata.undo','metadata.undo_batch','metadata.artwork',
  'tracks.rename','audio.convert','audio.process','audio.restore_backup',
  'assistant.configure','assistant.chat','assistant.delete_conversation']);
const RATE_LIMITS = new Set(['250K','500K','1M','2M','5M']);
// Protocol v2 negotiation (host `health`): we offer [1, 2]; a v1 host answers 1 and
// simply never sees request_id-gated behaviour beyond the harmless extra param,
// which its enqueue/cancel/etc. handlers ignore. Structured error `code` fields
// ride the same replies and are surfaced to pages unchanged.
const PROTOCOL_MIN = 1;
const PROTOCOL_MAX = 2;
let requestSeq = 0;
function newRequestId() {
  try {
    if (typeof crypto !== 'undefined' && crypto.randomUUID) return crypto.randomUUID().replace(/-/g, '');
  } catch { /* fall through to the counter form */ }
  requestSeq += 1;
  return `${Date.now().toString(16)}${requestSeq.toString(16).padStart(8, '0')}${Math.floor(Math.random() * 0xffffffff).toString(16).padStart(8, '0')}`.slice(0, 64);
}
const BACKOFF_MS = [0, 1000, 2000, 5000, 15000, 30000];
// Pause before the one read-only retry. The new helper waits for the old one's lock by itself, so this only
// has to cover the browser noticing the disconnect; jitter keeps several windows from reconnecting in lockstep.
const RETRY_PAUSE_MS = 100;
const RETRY_JITTER_MS = 100;
const REPAIR_HINT = 'Run the Brave Music Downloader setup again to repair it.';
let port = null;
let seq = 0;
let failures = 0;        // consecutive connections that died before answering anything
let blockedUntil = 0;    // while set, do not dial again (host missing or crashing at start)
let lastBadgeText = null;
let watchChain = Promise.resolve();
const waiting = new Map();

function withWatchedStates(fn) {
  const next = watchChain.then(fn, fn);
  watchChain = next.catch(() => {});
  return next;
}

class HostError extends Error {
  constructor(message, flags = {}) { super(message); Object.assign(this, flags); }
}
// canonicalVideo lives in common.js (importScripts above), kept in step with helper.py by
// tests/test_link_rules_agree.py.
function isOwnPage(raw) {
  try {
    const u = new URL(raw);
    const own = new URL(chrome.runtime.getURL('/'));
    // Compare scheme + host: URL.origin is the opaque string "null" for extension URLs in some engines.
    return u.protocol === own.protocol && u.host === own.host && ['/popup.html', '/dashboard.html'].includes(u.pathname);
  } catch { return false; }
}
function isYoutubePage(raw) {
  try { const u = new URL(raw); return u.protocol === 'https:' && !u.port && PAGE_HOSTS.has(u.hostname); }
  catch { return false; }
}
// Backoff survives service-worker restarts (Stage D): persisted small record in
// chrome.storage.local, loaded lazily before the first dial and saved whenever
// the ladder arms or resets. Capped to the ladder's own 30 s ceiling on load.
let backoffReady = null;
function loadBackoff() {
  if (!backoffReady) backoffReady = (async () => {
    try {
      const {bmdBackoff} = await chrome.storage.local.get('bmdBackoff');
      if (bmdBackoff && Number.isFinite(bmdBackoff.blockedUntil) && bmdBackoff.blockedUntil > Date.now()) {
        failures = Math.min(Math.max(Number(bmdBackoff.failures) || 0, 0), BACKOFF_MS.length - 1);
        blockedUntil = Math.min(bmdBackoff.blockedUntil, Date.now() + BACKOFF_MS[BACKOFF_MS.length - 1]);
      }
    } catch { /* storage unavailable: backoff simply starts clean */ }
  })();
  return backoffReady;
}
function saveBackoff() {
  try {
    const saved = chrome.storage.local.set({bmdBackoff: {failures, blockedUntil}});
    if (saved && saved.catch) saved.catch(() => {});
  } catch { }
}
loadBackoff();

function dropPort(dead) {
  // A timed-out port is suspect (hung helper): clear it so the next request
  // redials instead of posting into the void (Stage D hung-port recovery).
  if (!dead || port !== dead) return;
  port = null;
  try { dead.disconnect(); } catch { /* already closed */ }
}

function failPending(error, notSent = false) {
  for (const item of waiting.values()) {
    clearTimeout(item.timer);
    clearInterval(item.keepAlive);
    // What was posted on a connection whose helper was never started cannot have reached it:
    // that request is known not to have happened, not of unknown outcome. Whether the connection
    // ever answered anything is kept too: a helper that dies before answering even once (it was
    // still waiting for the previous helper's lock, for instance) never read the request either.
    item.reject(new HostError(error.message, {disconnected: true, sent: item.sent && !notSent, answered: item.port?.answered === true}));
  }
  waiting.clear();
}
function connect() {
  if (port) return port;
  const wait = blockedUntil - Date.now();
  if (wait > 0) throw new HostError(`Native helper unavailable; retrying in ${Math.ceil(wait / 1000)}s. ${REPAIR_HINT}`, {disconnected: true, sent: false, retryAfterMs: wait});
  const next = chrome.runtime.connectNative(NATIVE_HOST);
  next.answered = false;
  port = next;
  next.onMessage.addListener((packet) => {
    next.answered = true;
    if (failures || blockedUntil) { failures = 0; blockedUntil = 0; saveBackoff(); }
    if (!packet || !Number.isInteger(packet.id)) return;
    const item = waiting.get(packet.id);
    if (!item) return;
    waiting.delete(packet.id);
    clearTimeout(item.timer);
    clearInterval(item.keepAlive);
    if (packet.ok) item.resolve(packet.data);
    else {
      const error = new Error(packet.error || 'Native helper request failed');
      if (typeof packet.code === 'string') error.code = packet.code;
      item.reject(error);
    }
  });
  next.onDisconnect.addListener(() => {
    const reason = chrome.runtime.lastError?.message || 'Native helper disconnected.';
    if (port === next) port = null;
    if (!next.answered) {
      failures += 1;
      blockedUntil = Date.now() + BACKOFF_MS[Math.min(failures, BACKOFF_MS.length - 1)];
      saveBackoff();
    }
    // "not found" (nothing is installed) and "forbidden" (the registration does not name this
    // extension): the browser never started the helper, so nothing posted on this port arrived.
    const neverStarted = !next.answered && /not found|forbidden/i.test(reason);
    failPending(new Error(`${reason} ${REPAIR_HINT}`), neverStarted);
  });
  return next;
}
// Keep-alive against service-worker idle termination: Chromium stops an idle worker after ~30 s,
// which would drop the native port and every request still in flight — preview and diagnostics
// wait longer than that by design. While a request is in flight, a cheap API call every 20 s
// resets the idle timer. Best-effort: where the API is unavailable this is simply skipped.
const KEEPALIVE_MS = 20000;
function keepAlive() {
  try { chrome.runtime.getPlatformInfo?.(() => { void chrome.runtime.lastError; }); } catch { /* best effort */ }
}
function send(method, params) {
  return new Promise((resolve, reject) => {
    const number = ++seq;
    // updatecheck shares the diagnostics budget: a cold dial may wait out a dying helper's lock
    // (14 s) plus its own fetch, which exceeds the default 20 s.
    const timeout = method === 'intelligence.analyse' ? 600000 : method === 'preview' ? 140000 : method === 'assistant.chat' || method === 'diagnostics' || method === 'updatecheck' ? 45000 : 20000;
    const item = {resolve, reject, sent: false, timer: null, keepAlive: null};
    item.keepAlive = setInterval(keepAlive, KEEPALIVE_MS);
    item.timer = setTimeout(() => {
      clearInterval(item.keepAlive);
      waiting.delete(number);
      reject(new HostError('Native helper timed out', {timedOut: true, sent: item.sent, answered: item.port?.answered === true}));
      dropPort(item.port);   // hung/suspect port: the next request redials a fresh helper
    }, timeout);
    waiting.set(number, item);
    loadBackoff().then(() => {
      if (!waiting.has(number)) return;   // already timed out while loading backoff
      try {
        item.port = connect();
        item.port.postMessage({id: number, method, params});
        item.sent = true;
      } catch (error) {
        clearTimeout(item.timer);
        clearInterval(item.keepAlive);
        waiting.delete(number);
        reject(error instanceof HostError ? error : new HostError(error.message, {disconnected: true, sent: false}));
      }
    });
  });
}
const pause = (ms) => new Promise((done) => setTimeout(done, ms));
// Mutating requests are retried after a helper disconnect. Every one of them is idempotent in
// the helper (enqueue dedups per video and by existing file; cancel, retry and clear act on known
// states), so a replay after a connection died mid-flight can double nothing — it only rescues the
// request that was lost when the previous helper was still shutting down. A connection that has
// answered something gets exactly one replay, as before. A fresh connection whose helper died
// before answering even once never read the request (it was still waiting for the previous
// helper's lock, which takes up to 14 s), so those get further replays, bounded in count and time,
// including waiting out the dial back-off those deaths have armed.
const MUTATING_RETRY_MS = 1200;
const MUTATING_MAX_TRIES = 5;
const MUTATING_DEADLINE_MS = 45000;
const UNKNOWN_OUTCOME = 'The helper disconnected before confirming this action. Check the queue before trying again.';
// jobs reads are coalesced (Stage D): the alarm and both visible pages poll the
// same data at 0.5-2 s cadences, so concurrent identical requests share one
// flight and results are cached for 2.5 s (just over the fastest poll interval).
// Phase 6: the result cache is per param-shape, not single-entry — the dashboard
// alternates {limit:50,state} (queue) and {limit:6} (Recent activity) every tick
// while a filter is active, and a single entry made each shape evict the other,
// doubling native posts. The map is bounded (oldest shape dropped past 8 entries)
// so a service-worker lifetime cannot accumulate stale shapes.
const JOBS_CACHE_TTL_MS = 2500;
const JOBS_CACHE_MAX_SHAPES = 8;
const jobsCache = new Map();   // key -> {at, data}
const jobsInflight = new Map();
async function native(method, params = {}, opts = {}) {
  if (method !== 'jobs') return nativeWithRetry(method, params);
  const key = JSON.stringify(params || {});
  if (!opts.fresh) {
    const hit = jobsCache.get(key);
    if (hit && Date.now() - hit.at < JOBS_CACHE_TTL_MS) return hit.data;
  }
  const existing = jobsInflight.get(key);
  if (existing) return existing;
  const promise = nativeWithRetry(method, params).then((data) => {
    jobsInflight.delete(key);
    jobsCache.delete(key);
    jobsCache.set(key, {at: Date.now(), data});
    while (jobsCache.size > JOBS_CACHE_MAX_SHAPES) jobsCache.delete(jobsCache.keys().next().value);
    return data;
  }, (error) => { jobsInflight.delete(key); throw error; });
  jobsInflight.set(key, promise);
  return promise;
}
async function nativeWithRetry(method, params = {}) {
  const readOnly = READ_ONLY.has(method);
  if (!readOnly && !MUTATING.has(method)) throw new Error('Unknown native operation');
  // One request_id per logical mutating operation, minted before the retry loop
  // and reused by every replay: if a replay reaches a helper that already ran
  // the first send, it answers from its idempotency cache instead of executing
  // twice. A caller-supplied request_id (tests, future surfaces) is respected.
  if (!readOnly && params && !('request_id' in params)) params = {...params, request_id: newRequestId()};
  if (method === 'health' && params && !('protocol_max' in params)) {
    let clientVersion;
    try { clientVersion = chrome.runtime.getManifest?.().version; } catch { clientVersion = undefined; }
    params = {...params, protocol_min: PROTOCOL_MIN, protocol_max: PROTOCOL_MAX,
              ...(typeof clientVersion === 'string' ? {client_version: clientVersion} : {})};
  }
  let leftTheBrowser = false;   // did any attempt actually leave the browser?
  let sawAnswered = false;      // did any attempt's connection ever answer a request?
  let tries = 0;
  const startedAt = Date.now();
  for (;;) {
    try {
      return await send(method, params);
    } catch (error) {
      // A mutating request that timed out after leaving the browser may still take effect in the
      // helper, so it is reported as ambiguous (outcome unknown), not as a definite failure —
      // but only when some connection has actually answered (the helper is alive and may have
      // read it). A timeout on a connection that never answered is a dial that went nowhere,
      // like a disconnect before answering: fall through to the bounded rescue below.
      if (error.timedOut && error.sent && !readOnly) {
        if (sawAnswered || error.answered === true)
          throw new HostError(UNKNOWN_OUTCOME, {disconnected: true, sent: true, ambiguous: true});
        error = new HostError(error.message, {disconnected: true, sent: true, answered: false});
      }
      if (!(error instanceof HostError) || !error.disconnected) throw error;
      tries += 1;
      leftTheBrowser = leftTheBrowser || error.sent === true;
      sawAnswered = sawAnswered || error.answered === true;
      // A posted request is replayed. One the browser never sent (no host registered, or dialling
      // is backed off) already has a known outcome — nothing happened — and fails at once, unless
      // an earlier attempt of this same call did post one to a helper that died unanswering: then
      // waiting out the back-off those deaths armed is part of the same rescue.
      const freshMutating = !readOnly && !sawAnswered;
      const posted = error.sent === true;
      const mayRetry = posted && (tries === 1 || (freshMutating && tries < MUTATING_MAX_TRIES));
      const mayWaitOutBackoff = !posted && freshMutating && leftTheBrowser && tries < MUTATING_MAX_TRIES;
      if ((mayRetry || mayWaitOutBackoff) && Date.now() - startedAt < MUTATING_DEADLINE_MS) {
        const wait = mayRetry && !mayWaitOutBackoff ? MUTATING_RETRY_MS
          : Math.max(MUTATING_RETRY_MS, (error.retryAfterMs || 0) + 250);
        await pause(readOnly ? RETRY_PAUSE_MS + Math.random() * RETRY_JITTER_MS : wait);
        continue;
      }
      if (!readOnly && leftTheBrowser) {
        if (!sawAnswered) {
          // No attempt was ever answered, so no helper ever read the request (each dial died
          // before answering - still waiting on the previous helper's lock, or no helper is
          // installed at all - even though postMessage accepted the frames). The outcome is
          // known: nothing happened. Report it as not sent, not as an unknown outcome.
          throw new HostError(`Native helper unavailable. ${REPAIR_HINT}`, {disconnected: true, sent: false});
        }
        // The request left the browser on a connection that died without an answer, and the
        // replay(s) did not reach a helper either: whether the first one arrived is unknowable.
        throw new HostError(UNKNOWN_OUTCOME, {disconnected: true, sent: true, ambiguous: true});
      }
      throw error;
    }
  }
}
function reconnectNative() {
  failures = 0;
  blockedUntil = 0;
  if (port) { try { port.disconnect(); } catch { /* already closed */ } port = null; }
  failPending(new Error('Native helper connection was reset.'));
  return native('health');
}
// For failures nobody is waiting for (an alarm, an event). An unhandled rejection would be logged
// by the browser as an error thrown by the extension; this names what failed instead.
function report(what) {
  return (error) => console.warn(`${what}: ${error?.message || error}`);
}
// Whether the person wants desktop notifications. The preference could not be read: the default
// (on) applies, as it does for a preference that was never saved.
async function noticesAllowed() {
  try { const {notifications} = await chrome.storage.local.get('notifications'); return notifications !== false; }
  catch { return true; }
}
// Shows a desktop notification. It never rejects: callers show notices after their real work is done,
// from event handlers and alarms, where a failed notification must not turn into an unhandled error.
async function showNotice(title, message, id) {
  if (!await noticesAllowed()) return;
  try { await chrome.notifications.create(id || '', {
    type:'basic', iconUrl:'icons/icon128.png',
    title:String(title).slice(0,120), message:String(message).slice(0,240), priority:0
  }); } catch { /* Notification permission may be unavailable. */ }
}
// Remembers the jobs a request just added, so that watchJobs() reports how each of them ends. Jobs
// queued from a page need this: the alarm alone would only record them without announcing them,
// like every job that is already in the queue when the extension starts.
async function markWatched(ids) {
  if (!Array.isArray(ids) || !ids.length) return;
  try {
    await withWatchedStates(async () => {
      const {bmdWatchedStates} = await chrome.storage.local.get('bmdWatchedStates');
      const seen = bmdWatchedStates || {};
      for (const id of ids) if (typeof id === 'string') seen[id] = 'queued';
      await chrome.storage.local.set({bmdWatchedStates:trimSeen(seen)});
    });
  } catch (error) {
    // The jobs are queued whatever happens here; without the record they end without a notice.
    console.warn('Watched jobs were not recorded:', error.message);
  }
}
function countsOf(result) {
  const size = (list) => Array.isArray(list) ? list.length : 0;
  return {added:size(result?.added), duplicate:size(result?.duplicate), existing:size(result?.existing)};
}
async function enqueueTrack(raw, title) {
  const url = canonicalVideo(raw);
  if (!url) throw new Error('Open a supported YouTube video before downloading.');
  // A storage failure must not fail the enqueue: the defaults below already cover missing values.
  let values = {};
  try { values = await chrome.storage.local.get([...Object.keys(DEFAULTS), 'format', 'rate_limit']); } catch { values = {}; }
  const settings = Object.fromEntries(Object.entries(DEFAULTS).map(([k,def]) => [k,typeof values[k] === 'boolean' ? values[k] : def]));
  // The saved output format travels with every enqueue (WAV, FLAC or MP3); an
  // unrecognised stored value falls back to WAV instead of failing the request.
  const format = ['wav','flac','mp3'].includes(values.format) ? values.format : 'wav';
  const {notifications, ...options} = settings;
  const rateLimit = RATE_LIMITS.has(values.rate_limit) ? values.rate_limit : '';
  const result = await native('enqueue', {url,title:String(title || 'YouTube track').slice(0,240),...options,format,
                                           ...(rateLimit ? {rate_limit: rateLimit} : {})});
  jobsCache.clear();   // same invalidation as pageRequest: polls must not serve the pre-enqueue snapshot
  const {added, duplicate, existing} = countsOf(result);
  const message = added ? `Queued for ${format.toUpperCase()} download.` : existing ? 'Already saved in your library.' : duplicate ? 'Already in the queue.' : 'No new tracks added.';
  await markWatched(result?.added);
  // The queue has changed: update the toolbar badge now rather than at the next alarm.
  watchJobs().catch(report('Queue watch failed'));
  showNotice('Brave Music Downloader', message);
  return {added,duplicate,existing,message};
}
function trimSeen(seen) { return Object.fromEntries(Object.entries(seen).slice(-500)); }
// Reads the queue, announces the end of every job it has seen running and keeps the toolbar badge
// at the number of jobs still to run. It never rejects: it runs from an alarm and after requests
// that changed the queue, where nobody is waiting for an answer.
async function watchJobs() {
  let payload;
  // Fresh always: completion notices depend on seeing transitions, never on a page-poll cache.
  try { payload = await native('jobs', {limit:200}, {fresh:true}); } catch { return; }   // the next request or alarm reconnects
  const jobs = Array.isArray(payload?.jobs) ? payload.jobs : [];
  const ended = [];
  try {
    await withWatchedStates(async () => {
      const {bmdWatchedStates} = await chrome.storage.local.get('bmdWatchedStates');
      const seen = bmdWatchedStates || {};
      // The first run after installation only records what is in the queue: it must not announce
      // every job that was finished long before.
      const fresh = bmdWatchedStates === undefined;
      let changed = fresh;
      for (const job of jobs) {
        if (!job?.id) continue;
        if (!fresh && ['done','error'].includes(job.state) && seen[job.id] && seen[job.id] !== job.state) ended.push(job);
        if (seen[job.id] !== job.state) changed = true;
        seen[job.id] = job.state;
      }
      if (changed) await chrome.storage.local.set({bmdWatchedStates:trimSeen(seen)});
    });
  } catch (error) {
    // Nothing was recorded, so the next run reads these jobs as new; only this run's notices are lost.
    console.warn('Job states were not recorded:', error.message);
  }
  for (const job of ended) {
    await showNotice(job.state === 'done' ? 'Download complete' : 'Download failed',
      `${String(job.title || job.filename || 'Track').slice(0,100)} — ${job.message || job.state}`,
      `bmd-${job.state}-${job.id}`);
  }
  const count = (name) => Number(payload?.counts?.[name]) || 0;
  const active = count('queued') + count('running');
  const badgeText = active ? String(active > 99 ? '99+' : active) : '';
  if (badgeText !== lastBadgeText) {
    try {
      await chrome.action.setBadgeText({text:badgeText});
      await chrome.action.setBadgeBackgroundColor({color:'#356bea'});
      lastBadgeText = badgeText;
    } catch (error) { console.warn('Toolbar badge was not updated:', error.message); }   // retried by the next run
  }
}
function installMenus() {
  chrome.contextMenus.removeAll(() => {
    // Reading lastError marks the result as handled; an unchecked one is logged as an extension error.
    if (chrome.runtime.lastError) console.warn('Old context menu items were not removed:', chrome.runtime.lastError.message);
    const pages = ['https://youtube.com/*','https://www.youtube.com/*','https://music.youtube.com/*','https://m.youtube.com/*'];
    const created = () => { if (chrome.runtime.lastError) console.warn('Context menu item was not created:', chrome.runtime.lastError.message); };
    chrome.contextMenus.create({id:MENU_PAGE,title:'Queue current track',contexts:['page'],documentUrlPatterns:pages}, created);
    chrome.contextMenus.create({id:MENU_LINK,title:'Queue linked YouTube track',contexts:['link'],documentUrlPatterns:pages}, created);
  });
}
async function ensureAlarm() {
  if (!await chrome.alarms.get(ALARM)) await chrome.alarms.create(ALARM,{periodInMinutes:1});
}
chrome.runtime.onInstalled.addListener(() => { installMenus(); ensureAlarm().catch(report('The queue-watch alarm was not created')); });
chrome.runtime.onStartup.addListener(() => { ensureAlarm().catch(report('The queue-watch alarm was not created')); });
chrome.alarms.onAlarm.addListener((alarm) => { if (alarm.name === ALARM) watchJobs().catch(report('Queue watch failed')); });
chrome.contextMenus.onClicked.addListener((info,tab) => {
  if (![MENU_PAGE,MENU_LINK].includes(info.menuItemId) || !isYoutubePage(tab?.url || info.pageUrl || '')) return;
  const target = info.menuItemId === MENU_LINK ? info.linkUrl : tab?.url;
  enqueueTrack(target,tab?.title).catch((error) => showNotice('Track not queued',error.message));
});
// The listener itself is not async: a rejected promise inside one would be reported as an unhandled
// rejection. The work runs in its own promise, and whatever it throws ends in a notification.
chrome.commands.onCommand.addListener((key) => {
  if (key !== 'queue-current-wav') return;
  (async () => {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    if (!isYoutubePage(tab?.url || '')) return showNotice('Brave Music Downloader','Open a YouTube track first.');
    await enqueueTrack(tab.url,tab.title);
  })().catch((error) => showNotice('Track not queued',error.message));
});
// One request from the popup or the dashboard. After a request that changes the queue the queue is
// read again at once, so that the toolbar badge and the completion notices follow without waiting
// for the next alarm.
async function pageRequest(method, params) {
  // Bandwidth preset (dashboard setting): applied here so popup enqueues honour
  // a limit chosen on the dashboard without either page knowing about the other.
  if (method === 'enqueue' && params && !('rate_limit' in params)) {
    try {
      const {rate_limit} = await chrome.storage.local.get('rate_limit');
      if (RATE_LIMITS.has(rate_limit)) params = {...params, rate_limit};
    } catch { /* storage unavailable: enqueue unlimited, as before */ }
  }
  const data = method === 'reconnect' ? await reconnectNative() : await native(method, params);
  if (MUTATING.has(method)) {
    jobsCache.clear();   // the queue changed: page polls must not serve the pre-change snapshot
    await markWatched(data?.added);
    watchJobs().catch(report('Queue watch failed'));
  }
  return data;
}
chrome.runtime.onMessage.addListener((message,sender,respond) => {
  if (message?.type === 'BMD_RPC') {
    // Native requests are accepted only from the extension's popup and dashboard pages.
    if (sender.id !== chrome.runtime.id || !isOwnPage(sender.url)) return;
    pageRequest(message.method, message.params || {})
      .then(data => respond({ok:true,data}))
      .catch(error => respond({ok:false,error:error.message,code:typeof error.code === 'string' ? error.code : undefined,
                               ambiguous:error.ambiguous === true,
                               sent:error.sent, answered:error.answered, retryAfterMs:error.retryAfterMs, timedOut:error.timedOut === true}));
    return true;
  }
  if (message?.type !== 'BMD_ENQUEUE_CURRENT' || !sender.tab || !isYoutubePage(sender.url || '')) return;
  enqueueTrack(sender.url,typeof message.title === 'string' ? message.title : sender.tab.title)
    .then(respond).catch(error => respond({error:error.message}));
  return true;
});
ensureAlarm().catch(report('The queue-watch alarm was not created'));
native('health').catch(() => { /* the next request or alarm reconnects */ });
