'use strict';
// Logic shared by the two extension pages, popup.html and dashboard.html. Nothing here talks to the
// native helper itself: every request goes through the service worker's BMD_RPC bridge, which is the
// only code that may use Native Messaging.

// The processing options both pages show as checkboxes, and the output formats they offer. The names
// are the chrome.storage.local keys the service worker reads when it queues a track.
const OPTION_KEYS = ['metadata','normalize','musicbrainz','artwork','organize','trim_start','notifications'];
const FORMATS = ['wav','flac','mp3'];
const WATCH_HOSTS = ['youtube.com','www.youtube.com','m.youtube.com','music.youtube.com','youtu.be'];

// Ask the service worker to run a native request. The error carries `ambiguous` when the helper
// disconnected after the request left the browser: the action may or may not have happened.
async function rpc(method, params = {}) {
  const response = await chrome.runtime.sendMessage({type:'BMD_RPC',method,params});
  if (!response?.ok) {
    const error = new Error(response?.error || 'The extension did not answer.');
    error.ambiguous = response?.ambiguous === true;
    throw error;
  }
  return response.data;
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
  const save = async (name, value) => {
    try { await chrome.storage.local.set({[name]: value}); onSaved(name); }
    catch (error) { onError(error); }
  };
  for (const name of [...OPTION_KEYS,'format']) {
    const control = document.getElementById(name);
    control.addEventListener('change', () => save(name, name === 'format' ? control.value : control.checked));
  }
  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'local') return;
    const values = Object.fromEntries(Object.entries(changes).map(([name, change]) => [name, change.newValue]));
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
  return () => { if (had && element.isConnected !== false) element.focus(); };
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
  module.exports = { youtubeParts, videoUrl, playlistUrl, applySettings, enqueueOptions, enqueueCounts, enqueueSummary, activeCount, percentOf, jobStamp, syncList, focusKept };
}
