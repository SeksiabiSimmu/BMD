'use strict';
// Logic shared by the two extension pages, popup.html and dashboard.html, and by the service
// worker, which loads this file with importScripts (link rules and option defaults live here
// exactly once). Nothing here talks to the native helper itself: every request goes through the
// service worker's BMD_RPC bridge, which is the only code that may use Native Messaging.

// The processing options both pages show as checkboxes, and the output formats they offer. The names
// are the chrome.storage.local keys the service worker reads when it queues a track. OPTION_DEFAULTS
// is the single source for the values those keys fall back to (the service worker spreads it).
// musicbrainz defaults OFF (opt-in): no title/artist is sent anywhere until the user enables it.
// A stored value always wins over this default, so existing explicit choices are preserved.
const OPTION_KEYS = ['metadata','normalize','musicbrainz','artwork','organize','trim_start','notifications'];
const OPTION_DEFAULTS = {metadata:true,normalize:true,musicbrainz:false,artwork:true,organize:true,trim_start:false,notifications:true};
const FORMATS = ['wav','flac','mp3'];
const WATCH_HOSTS = ['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com','youtu.be'];

// Ask the service worker to run a native request. The error carries `ambiguous` when the helper
// disconnected after the request left the browser: the action may or may not have happened.
async function rpc(method, params = {}) {
  const response = await chrome.runtime.sendMessage({type:'BMD_RPC',method,params});
  if (!response?.ok) {
    const error = new Error(response?.error || 'The extension did not answer.');
    error.ambiguous = response?.ambiguous === true;
    // Structured connection state from the service worker (Stage D): pages render
    // retry/data-safety guidance from these instead of parsing message text.
    if (response) {
      error.code = response.code;
      error.sent = response.sent;
      error.answered = response.answered;
      error.retryAfterMs = response.retryAfterMs;
      error.timedOut = response.timedOut === true;
    }
    throw error;
  }
  return response.data;
}
// Whether a health reply describes a helper this extension can work with.
// This is the extension's half of the one compatibility definition (the
// helper mirrors it in native_host.py _health/_negotiate_protocol): a
// compatible helper is a BMD 3.0+ host that can speak protocol >= 2
// (negotiation/idempotency/structured errors). Capability, not the protocol
// negotiated on this one boot, is what counts: a host answers protocol 1
// whenever the caller offered no range (a service worker left over from an
// upgrade, before the browser reloads the extension), and such a 3.0.0 host
// DOES support protocol 2 (see its protocols_supported) and serves every
// method over the v1 framing. Rejecting it on the negotiated value alone
// reported a perfectly matching "3.0.0" helper as incompatible and sent the
// user to setup repair, which reinstalls the very same helper. Genuinely old
// hosts (2.7.x and earlier: version below the floor, and no protocol-2
// capability) are still rejected, as is a future host whose supported list
// contains no protocol this extension both needs (>= the required floor) and
// offers (<= the offered maximum, background.js PROTOCOL_MAX). The constants
// below, background.js and native_host.py PROTOCOL_MAX are pinned equal by
// tests/test_protocol_v2.py, so the halves cannot drift apart.
const HOST_PROTOCOL_REQUIRED = 2;
const HOST_PROTOCOL_OFFERED_MAX = 2;
function hostAcceptable(h) {
  if (!h || typeof h.version !== 'string' || !h.transport) return false;
  const [major, minor] = h.version.split('.').map((n) => Number(n));
  if (!Number.isInteger(major) || !Number.isInteger(minor)) return false;
  if (!(major > 3 || (major === 3 && minor >= 0))) return false;
  const usable = (p) => Number.isInteger(p) && p >= HOST_PROTOCOL_REQUIRED && p <= HOST_PROTOCOL_OFFERED_MAX;
  if (Array.isArray(h.protocols_supported)) return h.protocols_supported.some(usable);
  if (h.protocol !== undefined) return usable(h.protocol);
  return true;   // 3.0+ host version, reply predates the capability fields
}
// "Retrying automatically in Ns." suffix for connection errors that carry a
// backoff window; empty otherwise. Pairs with the message's own repair hint.
function retryHint(error) {
  return error && Number.isFinite(error.retryAfterMs) && error.retryAfterMs > 0
    ? ` Retrying automatically in ${Math.ceil(error.retryAfterMs / 1000)}s.` : '';
}

// ---- YouTube links ---------------------------------------------------------------------------------
// The same rules the helper applies before it downloads anything (helper.py: valid_parts,
// canonical_video, canonical_playlist): https, a YouTube host, no port other than 443, no user name
// or password, and a well-formed id. videoUrl and playlistUrl return the canonical URL, built from
// the id alone, or null. A #fragment (a timestamp anchor) is dropped rather than refused.
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;
const PLAYLIST_ID = /^[A-Za-z0-9_-]{8,128}$/;
function youtubeParts(raw) {
  if (typeof raw !== 'string' || raw.length === 0 || raw.length > 2048) return null;
  try {
    const u = new URL(raw);
    return u.protocol === 'https:' && !u.port && !u.username && !u.password && WATCH_HOSTS.includes(u.hostname) ? u : null;
  } catch { return null; }
}
function videoId(u) {
  if (u.hostname === 'youtu.be') return u.pathname.replace(/^\/+|\/+$/g, '');
  if (u.pathname === '/watch') return u.searchParams.get('v');
  if (u.pathname.startsWith('/shorts/')) return u.pathname.match(/^\/shorts\/([A-Za-z0-9_-]+)\/?$/)?.[1];
  return null;
}
function videoUrl(raw) {
  const u = youtubeParts(raw);
  const id = u && videoId(u);
  return id && VIDEO_ID.test(id) ? 'https://www.youtube.com/watch?v=' + id : null;
}
// The service worker's canonicaliser, moved here from background.js (Stage 3 dedup). It mirrors
// helper.canonical_video exactly, including the absence of youtubeParts' 2048-char input cap:
// menu/context and shortcut enqueue passes the active tab's URL straight through.
function canonicalVideo(raw) {
  try {
    const u = new URL(raw);
    // A #fragment (a timestamp anchor) is dropped, not refused: the returned URL is built from
    // the validated video id alone.
    if (u.protocol !== 'https:' || u.port || u.username || u.password || !WATCH_HOSTS.includes(u.hostname)) return null;
    let vid = null;
    if (u.hostname === 'youtu.be') vid = u.pathname.replace(/^\/+|\/+$/g, '');
    else if (u.pathname === '/watch') vid = u.searchParams.get('v');
    else vid = u.pathname.match(/^\/shorts\/([A-Za-z0-9_-]{11})\/?$/)?.[1];
    return /^[A-Za-z0-9_-]{11}$/.test(vid || '') ? `https://www.youtube.com/watch?v=${vid}` : null;
  } catch { return null; }
}
function playlistUrl(raw) {
  const u = youtubeParts(raw);
  if (!u || !['/playlist','/watch'].includes(u.pathname)) return null;
  const id = u.searchParams.get('list') || '';
  return PLAYLIST_ID.test(id) ? 'https://www.youtube.com/playlist?list=' + id : null;
}
// AI provider endpoint rule (mirrors ai_service._validate_endpoint): https
// anywhere, http only on loopback. Pure check used by the dashboard form;
// the helper re-validates before anything is stored or called.
function providerEndpointOk(raw) {
  try {
    const u = new URL(String(raw ?? '').trim());
    return u.protocol === 'https:' || (u.protocol === 'http:' && ['127.0.0.1', 'localhost', '::1'].includes(u.hostname));
  } catch { return false; }
}
// Artwork preview URL (mirrors the helper's https-only rule in
// native_host._artwork_spec): returns the normalized href or null. The
// parsed/normalized form — never raw typed text — feeds <img src>.
function httpsImageUrl(raw) {
  try {
    const u = new URL(String(raw ?? '').trim());
    return u.protocol === 'https:' ? u.href : null;
  } catch { return null; }
}

// ---- Settings --------------------------------------------------------------------------------------
// Writes saved values into the page's controls. A value that is missing or has the wrong type leaves
// its control at the default written in the HTML.
const RATE_LIMIT_VALUES = ['', '250K', '500K', '1M', '2M', '5M'];
function applySettings(values) {
  for (const name of OPTION_KEYS) {
    if (typeof values[name] === 'boolean') document.getElementById(name).checked = values[name];
  }
  if (FORMATS.includes(values.format)) document.getElementById('format').value = values.format;
  const rateLimit = document.getElementById('rateLimit');
  if (rateLimit && RATE_LIMIT_VALUES.includes(values.rate_limit)) rateLimit.value = values.rate_limit;
}
// Loads the saved settings, saves a control whenever it changes, and keeps the page in step when the
// other page changes a value. onSaved(name) runs after a save, onChanged(values) after such a sync,
// onError(error) when a save failed. Returns the saved values, for the page's own use.
async function bindSettings({onSaved = () => {}, onChanged = () => {}, onError = () => {}} = {}) {
  // A storage failure leaves the controls at their HTML defaults instead of bricking page init.
  let saved = {};
  try { saved = await chrome.storage.local.get([...OPTION_KEYS,'format','rate_limit','advanced_open']); }
  catch (error) { console.warn('Saved settings were not loaded:', error.message); }
  applySettings(saved);
  // The last value known to be saved for each control. A failed save reverts the control to it,
  // so what the user sees never claims a preference the helper will not actually use.
  const known = {};
  for (const name of [...OPTION_KEYS,'format','rate_limit']) if (saved[name] !== undefined) known[name] = saved[name];
  const save = async (name, value) => {
    try { await chrome.storage.local.set({[name]: value}); known[name] = value; onSaved(name); }
    catch (error) {
      const control = document.getElementById(name) || document.getElementById('rateLimit');
      if (!control) { onError(error); return; }
      if (name === 'format') control.value = known.format || 'wav';
      else if (name === 'rate_limit') control.value = known.rate_limit || '';
      else control.checked = name in known ? known[name] : OPTION_DEFAULTS[name];
      onError(error);
    }
  };
  for (const name of [...OPTION_KEYS,'format']) {
    const control = document.getElementById(name);
    control.addEventListener('change', () => save(name, name === 'format' ? control.value : control.checked));
  }
  const rateControl = document.getElementById('rateLimit');
  if (rateControl) rateControl.addEventListener('change', () => save('rate_limit', rateControl.value));
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'local') return;
    const values = Object.fromEntries(Object.entries(changes).map(([name, change]) => [name, change.newValue]));
    for (const [name, value] of Object.entries(values)) if (value !== undefined) known[name] = value;
    applySettings(values);
    onChanged(values);
  });
  return saved;
}
// The "Advanced options" disclosure. Collapsed by default; the expanded state is remembered.
function bindAdvancedToggle(saved) {
  const toggle = document.getElementById('advancedToggle'), box = document.getElementById('advancedSettings');
  if (saved.advanced_open === true) { box.hidden = false; toggle.setAttribute('aria-expanded','true'); }
  toggle.addEventListener('click', () => {
    const open = box.hidden;
    box.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    // The panel has toggled either way; only the remembered state is lost when this fails.
    chrome.storage.local.set({advanced_open: open}).catch((error) => console.warn('Advanced options state was not saved:', error.message));
  });
}

// Disabling the focused button drops keyboard focus to <body> and it never comes back on its own.
// Capture whether the element had focus before disabling it, and call the returned function after
// re-enabling to put focus back where the keyboard left it.
function focusKept(element) {
  const had = Boolean(element) && document.activeElement === element;
  return () => {
    if (!had || element.isConnected === false) return;
    // Never refocus a control inside a pane/page the action just hid: focus would land on an
    // invisible element (browsers drop it to <body>). The navigation that hid it owns focus.
    for (let node = element; node; node = node.parentNode) if (node.hidden) return;
    element.focus();
  };
}

// ---- Jobs ------------------------------------------------------------------------------------------
// The options sent with every enqueue: the output format and the checkboxes other than the
// notification preference, which the service worker reads for itself.
function enqueueOptions() {
  const checks = OPTION_KEYS.filter((name) => name !== 'notifications').map((name) => [name, document.getElementById(name).checked]);
  // Bandwidth preset: only the dashboard carries the select; the popup relies on
  // the service worker applying the stored preset (background.js pageRequest).
  const rateLimit = document.getElementById('rateLimit')?.value;
  return {format: document.getElementById('format').value, ...Object.fromEntries(checks),
          ...(rateLimit ? {rate_limit: rateLimit} : {})};
}
// What the helper returns for an enqueue: the job ids it added, the videos already in the queue and
// the videos already saved. A list the helper did not send counts as empty.
function enqueueCounts(result) {
  const size = (list) => Array.isArray(list) ? list.length : 0;
  return {added: size(result?.added), duplicate: size(result?.duplicate), existing: size(result?.existing)};
}
function enqueueSummary(counts) {
  return `${counts.added} queued · ${counts.duplicate} already queued · ${counts.existing} already downloaded`;
}
// The jobs that still have to run. A count that is not a number counts as zero.
function activeCount(counts) {
  return ['queued','running'].reduce((sum, name) => sum + (Number(counts?.[name]) || 0), 0);
}
// The progress bar stays inside 0..100 whatever the helper reports.
function percentOf(job) { return Math.min(100, Math.max(0, Number(job.percent) || 0)); }
// Everything a job card shows except its progress. A card whose stamp is unchanged is left as it is.
function jobStamp(job) {
  return JSON.stringify([job.state,job.title,job.filename,job.video_id,job.message,job.artist,job.album,job.artwork_source,job.priority,job.kind,job.op]);
}
// One job card for both pages (extracted Stage 5 from the popup/dashboard twins). The pages
// differ only in presentation, supplied via opts: CSS class names (classes.*), the root tag,
// upper-cased state text, the album fallback, the artwork-source suffix (popup only), the
// title fallback, and onAction(method, id) for the Cancel/Retry buttons.
function jobCard(job, opts = {}) {
  const cls = opts.classes || {};
  const box = document.createElement(opts.tag || 'div'); box.className = cls.card || 'job';
  const top = document.createElement('div'); top.className = cls.top || 'job-top';
  const title = document.createElement('div'); title.className = cls.title || 'job-title';
  title.textContent = job.title || job.filename || job.video_id || opts.titleFallback || '';
  const state = document.createElement('span'); state.className = (cls.state || 'job-state') + ' ' + job.state;
  state.textContent = opts.uppercaseState ? (job.state || '?').toUpperCase() : (job.state || '?');
  top.append(title, state);
  const desc = document.createElement('div'); desc.className = cls.desc || 'job-desc';
  const kindLabel = job.kind && job.kind !== 'download'
    ? ({retag: 'Retag', process: job.op ? ('Process · ' + job.op) : 'Process', rename: 'Rename'}[job.kind] || job.kind) + ' · '
    : '';
  desc.textContent = kindLabel + (job.message || '') +
    (job.state === 'done' && job.filename ? ` · ${job.artist || ''} / ${job.album || opts.albumFallback || ''} / ${job.filename}` : '') +
    (job.priority === 2 && ['queued','running'].includes(job.state) ? ' · High priority' : '') +
    (opts.artworkSuffix && job.state === 'done' && job.artwork_source && job.artwork_source !== 'none' ? ` · Art: ${job.artwork_source}` : '');
  const progress = document.createElement('progress');
  if (cls.progress) progress.className = cls.progress;
  progress.max = 100; progress.value = percentOf(job);
  progress.setAttribute('aria-label', 'Progress for ' + (title.textContent || 'track'));
  const actions = document.createElement('div'); actions.className = cls.actions || 'job-actions';
  if (job.state === 'queued' && job.priority !== 2) {
    const boost = document.createElement('button'); boost.textContent = '↑ Boost';
    boost.setAttribute('aria-label', 'Move ' + (title.textContent || 'track') + ' to high priority');
    boost.addEventListener('click', () => { boost.disabled = true; opts.onAction('priority', job.id, boost); });
    actions.append(boost);
  }
  if (['queued', 'running'].includes(job.state)) {
    const cancel = document.createElement('button'); cancel.textContent = 'Cancel';
    cancel.setAttribute('aria-label', 'Cancel ' + (title.textContent || 'track'));
    // Disable the clicked button at once so the click visibly registers; the page's onAction
    // re-enables it (the third argument) when the request settles.
    cancel.addEventListener('click', () => { cancel.disabled = true; opts.onAction('cancel', job.id, cancel); });
    actions.append(cancel);
  } else if (['error', 'canceled'].includes(job.state)) {
    const retry = document.createElement('button'); retry.textContent = '↻ Retry';
    retry.setAttribute('aria-label', 'Retry ' + (title.textContent || 'track'));
    retry.addEventListener('click', () => { retry.disabled = true; opts.onAction('retry', job.id, retry); });
    actions.append(retry);
  }
  box.append(top, desc, progress, actions);
  return box;
}
// One playlist-preview row (checkbox + numbered title/artist) for both pages; the caller keeps
// the selection state and decides what a toggle updates.
function previewRow(entry, index, opts) {
  const label = document.createElement('label'); label.className = opts.rowClass;
  const checkbox = document.createElement('input'); checkbox.type = 'checkbox'; checkbox.checked = !!entry.selected;
  checkbox.addEventListener('change', () => opts.onToggle(entry, checkbox.checked));
  const info = document.createElement('span'); if (opts.infoClass) info.className = opts.infoClass;
  const title = document.createElement('strong'); title.textContent = `${index + 1}. ${entry.title}`;
  const by = document.createElement('small'); by.textContent = entry.artist || entry.id;
  info.append(title, by); label.append(checkbox, info);
  return label;
}
// Brings `container` in line with `items` without rebuilding what did not change. A card is kept,
// and only `update(card, item)` run on it, while its key and its stamp are the same; a new or changed
// item gets a card from `build(item)`; cards for items that are gone are removed. Keeping a card in
// place also keeps the keyboard focus on its buttons, which a rebuilt card would lose.
function syncList(container, items, keyOf, stampOf, build, update) {
  const kept = new Map();
  for (const node of container.children) if (node.dataset.key !== undefined) kept.set(node.dataset.key, node);
  const cards = items.map((item, index) => {
    const key = keyOf(item) == null ? '@' + index : String(keyOf(item));   // no id: matched by position
    const stamp = stampOf(item);
    const node = kept.get(key);
    if (node && node.dataset.stamp === stamp) {
      if (update) update(node, item);
      return node;
    }
    const fresh = build(item);
    fresh.dataset.key = key;
    fresh.dataset.stamp = stamp;
    return fresh;
  });
  const wanted = new Set(cards);
  for (const node of [...container.children]) if (!wanted.has(node)) node.remove();
  cards.forEach((node, index) => {
    if (container.children[index] !== node) container.insertBefore(node, container.children[index] || null);
  });
}

// ---- BMD 3.0 player service (Prompt 6) --------------------------------------
// One playback state machine shared by every surface. Exactly one surface owns
// the <audio> element at a time (the one that started playback); other surfaces
// mirror state from chrome.storage.local (`bmd.player`) and control messages
// (`BMD_PLAYER` runtime broadcasts) and never create a second audible stream.
// Audio bytes never cross Native Messaging: the host's loopback media server
// streams them (media.session hands out base_url + per-boot token).
function fmtClock(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '0:00';
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}
function createPlayer(deps = {}) {
  const rpcFn = deps.rpc || rpc;
  const storage = deps.storage || (typeof chrome !== 'undefined' ? chrome.storage.local : null);
  const sessionStore = deps.sessionStorage ||
    (typeof chrome !== 'undefined' && chrome.storage && chrome.storage.session ? chrome.storage.session : null);
  const createAudio = deps.createAudio || (() => document.createElement('audio'));
  const broadcast = deps.broadcast || ((message) => {
    try { const p = chrome.runtime.sendMessage(message); if (p && p.catch) p.catch(() => {}); } catch { /* no other surface listening */ }
  });
  const onState = deps.onState || (() => {});
  const onError = deps.onError || (() => {});
  const mediaSession = 'mediaSession' in deps ? deps.mediaSession
    : (typeof navigator !== 'undefined' ? navigator.mediaSession : null);
  const defaultState = () => ({track_id: null, title: '', artist: '', format: '', queue: [], index: -1,
    playing: false, loading: false, position: 0, volume: 1, repeat: 'off', shuffle: false, context_label: '', updated_at: 0});
  let state = defaultState();
  let audio = null, owns = false, session = null, sessionPromise = null, retriedSession = false, lastPersistAt = 0;
  const instanceId = deps.instanceId || ('player-' + Date.now().toString(36) + '-' + Math.floor(Math.random() * 1e9).toString(36));

  async function persist(force = false) {
    const now = Date.now();
    if (!force && now - lastPersistAt < 5000) return;
    lastPersistAt = now;
    if (audio && owns) state.position = audio.currentTime || state.position;
    state.updated_at = now;
    if (owns) { state.owner = instanceId; state.owner_at = now; }
    try { await storage?.set({'bmd.player': {...state}}); } catch { /* storage is a mirror, not truth */ }
    broadcast({type: 'BMD_PLAYER', action: 'state', state: {...state}});
    onState({...state, owns});
  }
  async function ensureSession() {
    if (session) return session;
    // Single-flight: concurrent callers (e.g. 50 library rows asking for
    // artwork at once) share one session mint instead of racing 50 RPCs.
    if (sessionPromise) return sessionPromise;
    sessionPromise = (async () => {
      try {
        const stored = await sessionStore?.get('bmd.media');
        if (stored?.bmdMedia?.token) session = stored.bmdMedia;
      } catch { /* fall through to a fresh session */ }
      if (!session || !session.base_url || !session.token) {
        session = await rpcFn('media.session', {});
        try { await sessionStore?.set({'bmd.media': session}); } catch { /* in-memory session still works */ }
      }
      return session;
    })();
    try { return await sessionPromise; } finally { sessionPromise = null; }
  }
  function trackUrl(trackId, sess) { return `${sess.base_url}/media/${trackId}?t=${encodeURIComponent(sess.token)}`; }
  function artworkUrl(trackId, sess) { return `${sess.base_url}/artwork/${trackId}?t=${encodeURIComponent(sess.token)}`; }
  function bindAudio(el) {
    const on = (event, fn) => { if (el.addEventListener) el.addEventListener(event, fn); else el['on' + event] = fn; };
    on('play', () => { state.playing = true; state.loading = false; retriedSession = false; persist(true); });
    on('pause', () => { state.playing = false; state.loading = false; persist(true); });
    on('waiting', () => { state.loading = true; persist(true); });
    on('playing', () => { state.loading = false; persist(true); });
    on('ended', () => { advance(false); });
    on('timeupdate', () => { state.position = el.currentTime || 0; persist(false); onState({...state, owns}); });
    on('loadedmetadata', () => {
      if (state.position > 0 && Math.abs((el.currentTime || 0) - state.position) > 1) {
        try { el.currentTime = state.position; } catch { /* seek before ready is best-effort */ }
      }
      updateMediaSession();
    });
    on('error', () => { handleAudioError().catch(() => {}); });
  }
  function ensureAudio() {
    if (!audio) { audio = createAudio(); owns = true; bindAudio(audio); audio.volume = state.volume; bindMediaSession(); }
    return audio;
  }
  async function handleAudioError() {
    if (!owns || !state.track_id) return;
    if (!retriedSession) {
      // Stale session (host restarted, port/token rotated): mint a fresh one and retry once.
      retriedSession = true;
      session = null;
      try { await loadCurrent(true); return; } catch { /* fall through to the error state */ }
    }
    state.playing = false;
    state.loading = false;
    await persist(true);
    onError(new Error('Playback failed for ' + (state.title || 'this track') + ' — the file may be missing or unsupported.'));
  }
  async function loadCurrent(keepPosition = false) {
    const el = ensureAudio();
    const sess = await ensureSession();
    const track = state.queue[state.index];
    if (!track) throw new Error('Nothing to play');
    el.src = trackUrl(track.id, sess);
    state.track_id = track.id; state.title = track.title || ''; state.artist = track.artist || '';
    state.format = track.format || '';
    if (!keepPosition) state.position = 0;
    try { el.load?.(); } catch { /* fake/shim elements may not implement load */ }
    updateMediaSession();
    return sess;
  }
  function nextIndex(manual) {
    const len = state.queue.length;
    if (!len) return -1;
    if (!manual && state.repeat === 'one') return state.index;
    if (state.shuffle && len > 1) {
      let pick = state.index;
      while (pick === state.index) pick = Math.floor(Math.random() * len);
      return pick;
    }
    const next = state.index + 1;
    if (next < len) return next;
    if (manual || state.repeat === 'all') return 0;
    return -1;
  }
  async function advance(manual) {
    const next = nextIndex(manual);
    if (next < 0) { state.playing = false; if (audio) { try { audio.pause?.(); } catch {} } await persist(true); return; }
    state.index = next;
    await loadCurrent(false);
    await playAudio();
  }
  async function playAudio() {
    const el = ensureAudio();
    let played = true;
    try { const p = el.play?.(); if (p && p.catch) await p; }
    catch { played = false; }
    state.playing = played;
    await persist(true);
    if (!played) onError(new Error('Playback was refused by the browser — press play again.'));
  }
  function bindMediaSession() {
    if (!mediaSession || typeof mediaSession.setActionHandler !== 'function') return;
    try {
      mediaSession.setActionHandler('play', () => toggle().catch(() => {}));
      mediaSession.setActionHandler('pause', () => toggle().catch(() => {}));
      mediaSession.setActionHandler('previoustrack', () => prev().catch(() => {}));
      mediaSession.setActionHandler('nexttrack', () => next().catch(() => {}));
      mediaSession.setActionHandler('seekbackward', () => seek((audio?.currentTime || 0) - 10).catch(() => {}));
      mediaSession.setActionHandler('seekforward', () => seek((audio?.currentTime || 0) + 10).catch(() => {}));
    } catch { /* some engines throw for unsupported actions */ }
  }
  function updateMediaSession() {
    if (!mediaSession || !state.track_id) return;
    try {
      if (typeof MediaMetadata !== 'undefined' && !('mediaMetadataCtor' in deps)) {
        mediaSession.metadata = new MediaMetadata({title: state.title || 'Unknown title',
          artist: state.artist || '', album: state.queue[state.index]?.album || ''});
      }
      if ('playbackState' in mediaSession) mediaSession.playbackState = state.playing ? 'playing' : 'paused';
    } catch { /* metadata is best-effort */ }
  }
  async function play(track, queue, index, contextLabel = '') {
    const items = (queue && queue.length ? queue : [track]).map((t) => ({
      id: t.id, title: t.title || '', artist: t.artist || '', album: t.album || '',
      format: t.format || '', duration_sec: t.duration_sec ?? null}));
    state.queue = items;
    state.index = index !== undefined ? index : Math.max(0, items.findIndex((t) => t.id === track.id));
    if (state.index < 0) state.index = 0;
    state.context_label = contextLabel;
    retriedSession = false;
    await loadCurrent(false);
    await playAudio();
  }
  async function toggle() {
    if (owns && audio) {
      // A fresher owner elsewhere may have taken over while we were paused:
      // relinquish instead of becoming a second audible stream.
      if (!state.playing && state.owner && state.owner !== instanceId && state.owner_at
          && (Date.now() - state.owner_at < 15000)) {
        owns = false;
        broadcast({type: 'BMD_PLAYER', action: 'toggle'});
        return;
      }
      if (state.playing) { audio.pause?.(); } else { await playAudio(); }
      return;
    }
    const ownerFresh = state.owner && state.owner !== instanceId && state.owner_at
      && (Date.now() - state.owner_at < 15000);
    if (state.playing && ownerFresh) { broadcast({type: 'BMD_PLAYER', action: 'toggle'}); return; }
    if (state.track_id && state.queue[state.index]) { await loadCurrent(true); await playAudio(); return; }
    broadcast({type: 'BMD_PLAYER', action: 'toggle'});
  }
  async function next() { if (owns) return advance(true); broadcast({type: 'BMD_PLAYER', action: 'next'}); }
  async function prev() {
    if (!owns) { broadcast({type: 'BMD_PLAYER', action: 'prev'}); return; }
    if ((audio?.currentTime || 0) > 3) { await seek(0); return; }
    const target = state.index > 0 ? state.index - 1 : (state.repeat === 'all' ? state.queue.length - 1 : 0);
    state.index = target;
    await loadCurrent(false);
    await playAudio();
  }
  async function seek(seconds) {
    if (!Number.isFinite(seconds)) return;
    if (owns && audio) { try { audio.currentTime = Math.max(0, seconds); } catch {} state.position = seconds; await persist(true); return; }
    broadcast({type: 'BMD_PLAYER', action: 'seek', position: seconds});
  }
  async function setVolume(value) {
    state.volume = Math.min(1, Math.max(0, Number(value) || 0));
    if (owns && audio) { audio.volume = state.volume; await persist(true); return; }
    broadcast({type: 'BMD_PLAYER', action: 'volume', value: state.volume});
    onState({...state, owns});
  }
  async function setRepeat(mode) {
    state.repeat = ['off', 'all', 'one'].includes(mode) ? mode : 'off';
    await persist(true);
  }
  async function setShuffle(value) { state.shuffle = !!value; await persist(true); }
  function handleMessage(message) {
    if (message?.type !== 'BMD_PLAYER') return;
    if (message.action === 'state' && message.state) {
      if (!owns) { state = {...defaultState(), ...message.state}; onState({...state, owns}); }
      return;
    }
    if (!owns) return;
    if (message.action === 'toggle') toggle().catch(() => {});
    else if (message.action === 'next') next().catch(() => {});
    else if (message.action === 'prev') prev().catch(() => {});
    else if (message.action === 'seek') seek(message.position).catch(() => {});
    else if (message.action === 'volume') {
      state.volume = Math.min(1, Math.max(0, Number(message.value) || 0));
      if (audio) audio.volume = state.volume;
      persist(true).catch(() => {});
    }
  }
  async function init() {
    try {
      const stored = await storage?.get('bmd.player');
      if (stored?.['bmd.player']) {
        state = {...defaultState(), ...stored['bmd.player']};
        if (state.playing && (!state.owner_at || Date.now() - state.owner_at > 30000))
          state.playing = false;   // owner is gone: mirror would show pause for silence
      }
    } catch { /* fresh state */ }
    try {
      const storedSession = await sessionStore?.get('bmd.media');
      if (storedSession?.bmdMedia?.token) session = storedSession.bmdMedia;
    } catch { /* session minted lazily on first play */ }
    // Listener registration stays with the page (common.js must not register
    // message listeners — see tests/js/shared.test.js); pages pass onMessage.
    try { deps.onMessage?.(handleMessage); } catch { /* broadcasts are best-effort */ }
    onState({...state, owns: false});
    return {...state};
  }
  return {
    init, play, toggle, next, prev, seek, setVolume, setRepeat, setShuffle, handleMessage,
    getState: () => ({...state, owns}), isOwner: () => owns, artworkUrl,
    artworkUrlFor: async (trackId) => artworkUrl(trackId, await ensureSession()),
  };
}

if (typeof module !== 'undefined') {
  module.exports = { youtubeParts, videoUrl, canonicalVideo, playlistUrl, providerEndpointOk, httpsImageUrl, OPTION_DEFAULTS, hostAcceptable, retryHint, applySettings, enqueueOptions, enqueueCounts, enqueueSummary, activeCount, percentOf, jobStamp, jobCard, previewRow, syncList, focusKept, createPlayer, fmtClock };
}
