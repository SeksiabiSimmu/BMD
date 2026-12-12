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
      error.sent = response.sent;
      error.answered = response.answered;
      error.retryAfterMs = response.retryAfterMs;
      error.timedOut = response.timedOut === true;
    }
    throw error;
  }
  return response.data;
}
// Whether a health reply describes a helper this extension can work with. The floor is
// 2.3.0 (first helper accepting the `format` enqueue parameter); a protocol field, when
// present (Stage D), must be a supported integer. An older helper without `protocol`
// is judged by the version floor alone, exactly as before.
function hostAcceptable(h) {
  if (!h || typeof h.version !== 'string' || !h.transport) return false;
  if (h.protocol !== undefined && !(Number.isInteger(h.protocol) && h.protocol >= 1)) return false;
  const [major, minor] = h.version.split('.').map((n) => Number(n));
  if (!Number.isInteger(major) || !Number.isInteger(minor)) return false;
  return major > 2 || (major === 2 && minor >= 3);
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

// ---- Settings --------------------------------------------------------------------------------------
// Writes saved values into the page's controls. A value that is missing or has the wrong type leaves
// its control at the default written in the HTML.
function applySettings(values) {
  for (const name of OPTION_KEYS) {
    if (typeof values[name] === 'boolean') document.getElementById(name).checked = values[name];
  }
  if (FORMATS.includes(values.format)) document.getElementById('format').value = values.format;
}
// Loads the saved settings, saves a control whenever it changes, and keeps the page in step when the
// other page changes a value. onSaved(name) runs after a save, onChanged(values) after such a sync,
// onError(error) when a save failed. Returns the saved values, for the page's own use.
async function bindSettings({onSaved = () => {}, onChanged = () => {}, onError = () => {}} = {}) {
  // A storage failure leaves the controls at their HTML defaults instead of bricking page init.
  let saved = {};
  try { saved = await chrome.storage.local.get([...OPTION_KEYS,'format','advanced_open']); }
  catch (error) { console.warn('Saved settings were not loaded:', error.message); }
  applySettings(saved);
  // The last value known to be saved for each control. A failed save reverts the control to it,
  // so what the user sees never claims a preference the helper will not actually use.
  const known = {};
  for (const name of [...OPTION_KEYS,'format']) if (saved[name] !== undefined) known[name] = saved[name];
  const save = async (name, value) => {
    try { await chrome.storage.local.set({[name]: value}); known[name] = value; onSaved(name); }
    catch (error) {
      const control = document.getElementById(name);
      if (name === 'format') control.value = known.format || 'wav';
      else control.checked = name in known ? known[name] : OPTION_DEFAULTS[name];
      onError(error);
    }
  };
  for (const name of [...OPTION_KEYS,'format']) {
    const control = document.getElementById(name);
    control.addEventListener('change', () => save(name, name === 'format' ? control.value : control.checked));
  }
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
  return {format: document.getElementById('format').value, ...Object.fromEntries(checks)};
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
  return JSON.stringify([job.state,job.title,job.filename,job.video_id,job.message,job.artist,job.album,job.artwork_source]);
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
  desc.textContent = (job.message || '') +
    (job.state === 'done' && job.filename ? ` · ${job.artist || ''} / ${job.album || opts.albumFallback || ''} / ${job.filename}` : '') +
    (opts.artworkSuffix && job.state === 'done' && job.artwork_source && job.artwork_source !== 'none' ? ` · Art: ${job.artwork_source}` : '');
  const progress = document.createElement('progress');
  if (cls.progress) progress.className = cls.progress;
  progress.max = 100; progress.value = percentOf(job);
  progress.setAttribute('aria-label', 'Progress for ' + (title.textContent || 'track'));
  const actions = document.createElement('div'); actions.className = cls.actions || 'job-actions';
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

if (typeof module !== 'undefined') {
  module.exports = { youtubeParts, videoUrl, canonicalVideo, playlistUrl, OPTION_DEFAULTS, hostAcceptable, retryHint, applySettings, enqueueOptions, enqueueCounts, enqueueSummary, activeCount, percentOf, jobStamp, jobCard, previewRow, syncList, focusKept };
}
