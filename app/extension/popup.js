'use strict';
// The toolbar popup. It never talks to the native helper itself: common.js sends every request
// through the service worker's BMD_RPC bridge.
const el = (id) => document.getElementById(id);
const setText = (id, value) => { el(id).textContent = value; };
let helperConnected = false;   // a health check was answered by a helper new enough for the RPC contract
let currentVideo = null;       // the canonical URL of the video in the active tab
let playlistPreview = [];
let busyPreview = false;
let busyAdd = false;
let requestBusy = false;
let activeTabName = 'track';
let queueInFlight = false;
let queueAgain = false;
let lastQueuePayload = null;

function canRequest() { return helperConnected; }
function updateButtons() {
  el('enqueueTrack').disabled = !canRequest() || !currentVideo || busyAdd;
  el('preview').disabled = !canRequest() || busyPreview;
  el('enqueueSelected').disabled = !canRequest() || busyAdd || !playlistPreview.some((x) => x.selected);
}
function openTab(name) {
  activeTabName = name;
  document.querySelectorAll('.tab').forEach((button) => {
    const active = button.dataset.tab === name;
    button.classList.toggle('active', active);
    // ARIA tab pattern: the selected tab is the only one in the Tab order (roving tabindex),
    // and Arrow/Home/End keys move between tabs (bound below).
    button.setAttribute('role', 'tab');
    button.setAttribute('aria-selected', String(active));
    button.setAttribute('aria-controls', 'pane-' + button.dataset.tab);
    button.tabIndex = active ? 0 : -1;
  });
  for (const key of ['track','playlist','queue']) el('pane-' + key).hidden = key !== name;
  if (name === 'queue') {
    if (lastQueuePayload) renderQueue(lastQueuePayload);
    refreshQueue();
  }
}
async function enqueue(items, isSingle = false) {
  const restoreFocus = focusKept(isSingle ? el('enqueueTrack') : el('enqueueSelected'));
  busyAdd = true;
  updateButtons();
  const status = isSingle ? 'trackStatus' : 'playlistStatus';
  setText(status, 'Adding to queue…');
  let switched = false;
  try {
    const request = isSingle ? {url: currentVideo, title: el('track').textContent} : {items};
    const counts = enqueueCounts(await rpc('enqueue', {...enqueueOptions(), ...request}));
    const summary = enqueueSummary(counts);
    setText(status, summary);
    // The summary must survive the switch to the Queue tab below, or the user never sees (and a
    // screen reader never announces) the result of the click they just made.
    setText('queueStatus', summary);
    await refreshQueue();
    if (counts.added) {
      openTab('queue');
      switched = true;
      const pane = el('pane-queue');
      if (pane && typeof pane.focus === 'function') pane.focus();
    }
  } catch (error) {
    setText(status, error.message);
    // The action may have happened after all: show the queue as it is now.
    if (error.ambiguous) await refreshQueue();
  } finally { busyAdd = false; updateButtons(); if (!switched) restoreFocus(); }
}
el('enqueueTrack').addEventListener('click', () => enqueue([], true));
el('playlistUrl').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') { event.preventDefault(); el('preview').click(); }
});

function updateSelected() {
  const selected = playlistPreview.filter((x) => x.selected).length;
  setText('selectedCount', `${selected}/${playlistPreview.length} selected`);
  el('selectAll').checked = selected > 0 && selected === playlistPreview.length;
  el('selectAll').indeterminate = selected > 0 && selected < playlistPreview.length;
  updateButtons();
}
function renderPreview(data) {
  const items = Array.isArray(data.items) ? data.items : [];
  playlistPreview = items.map((x) => ({...x,selected:true}));
  setText('playlistTitle', data.title);
  el('previewArea').hidden = false;
  const container = el('playlistItems');
  container.replaceChildren();
  playlistPreview.forEach((entry,index) => {
    container.append(previewRow(entry, index, {rowClass:'playlist-row', infoClass:'playlist-info',
      onToggle:(e, checked) => { e.selected = checked; updateSelected(); }}));
  });
  updateSelected();
}
el('selectAll').addEventListener('change', (event) => {
  const checked=event.target.checked;
  playlistPreview.forEach((x)=>{x.selected=checked;});
  el('playlistItems').querySelectorAll('input[type=checkbox]').forEach((cb)=>{cb.checked=checked;});
  updateSelected();
});
el('preview').addEventListener('click', async () => {
  const url = playlistUrl(el('playlistUrl').value.trim());
  if (!url) {
    el('playlistUrl').setAttribute('aria-invalid', 'true');
    setText('playlistStatus','Paste a supported YouTube playlist URL.'); return;
  }
  el('playlistUrl').removeAttribute('aria-invalid');
  const restoreFocus = focusKept(el('preview'));
  busyPreview=true; updateButtons();
  setText('playlistStatus','Reading playlist track list…');
  el('previewArea').hidden=true;
  try {
    const data=await rpc('preview',{url});
    if (!Array.isArray(data.items) || !data.items.length) {
      el('previewArea').hidden = true;
      setText('playlistStatus','This playlist has no tracks to import.');
    } else {
      renderPreview(data);
      setText('playlistStatus',`${data.count} tracks listed${data.truncated?' (first 200 only)':''}. Choose tracks below.`);
    }
  } catch (error) { setText('playlistStatus',error.message); }
  finally {busyPreview=false;updateButtons();restoreFocus();}
});
el('enqueueSelected').addEventListener('click', () => {
  const selected=playlistPreview.filter((x)=>x.selected).map(({id,title})=>({id,title}));
  if (selected.length) enqueue(selected);
});

async function act(method,id,button) {
  if (requestBusy) { if (button) button.disabled = false; return; }
  requestBusy=true;
  try {
    await rpc(method, method === 'priority' ? {id, priority: 2} : {id});
    await refreshQueue();
  } catch (error) {
    setText('queueStatus',error.message);
    if (error.ambiguous) await refreshQueue();
  } finally { requestBusy=false; if (button && button.isConnected !== false) button.disabled = false; }
}
// The shared card builder lives in common.js; the popup passes its presentation choices.
function popupJobCard(job) {
  return jobCard(job, {tag:'article', uppercaseState:true, albumFallback:'Singles', artworkSuffix:true,
    classes:{top:'job-top', title:'job-title', state:'job-state', desc:'job-desc', progress:'job-progress', actions:'job-actions'},
    onAction:(method, id, button) => act(method, id, button)});
}
function hint(text) {
  const empty=document.createElement('div'); empty.className='hint'; empty.textContent=text;
  el('jobList').replaceChildren(empty);
}
// "Loading…" ends only with a first successful read. Until then a failed request has to say that the
// queue is not available, or that word stays on screen for as long as the helper is unreachable. The
// reason itself is shown once, by the Native connection panel.
function queueUnavailable() {
  if (!lastQueuePayload) {
    setText('counts','Queue unavailable. The Native connection panel below has the reason.');
    // The list itself must not keep saying "Loading…": disconnected is a settled state, not a
    // pending one, and must not be mistaken for an empty queue either.
    hint('Queue unavailable while the helper is disconnected. See the Native connection panel below.');
  }
}
function renderQueue(payload) {
  const counts = payload.counts || {};
  const active = activeCount(counts);
  setText('queueCount',String(active));
  setText('counts',`${active} active · ${counts.done||0} saved · ${counts.error||0} failed · ${counts.canceled||0} canceled`);
  const jobs = Array.isArray(payload.jobs) ? payload.jobs : [];
  if (!jobs.length) return hint('Your queue is empty. Add a track or import a playlist.');
  // A running job's card differs from its last version only in its progress bar, so that bar is
  // updated in place and a button the keyboard is on keeps its focus.
  syncList(el('jobList'), jobs, (job) => job.id, jobStamp, popupJobCard,
    (card, job) => { card.querySelector('progress').value = percentOf(job); });
}
async function refreshQueue() {
  if (!helperConnected) return;
  // A refresh requested while one is in flight runs again afterwards instead of being dropped,
  // so the reply that lands is never older than the action that asked for the refresh.
  if (queueInFlight) { queueAgain = true; return; }
  queueInFlight = true;
  try {
    do {
      queueAgain = false;
      try {
        const payload = await rpc('jobs');
        lastQueuePayload = payload;
        setOnline(true);
        setText('queueCount', String(activeCount(payload.counts || {})));
        if (activeTabName === 'queue') renderQueue(payload);
      } catch (error) {
        // The buttons stay as they are: the next poll, or the next click, reports whether the helper
        // is back, and a click that fails says why instead of leaving a disabled button with no reason.
        setOnline(false);
        queueUnavailable();
        setText('queueStatus', error.message);
      }
    } while (queueAgain && helperConnected);
  } finally {
    queueInFlight = false;
  }
}
// The dot in the header. Its colour alone does not say which state it shows, so the title and the
// accessible name follow it.
function setOnline(online) {
  const dot = el('connected');
  const label = online ? 'Helper connected' : 'Helper disconnected';
  dot.classList.toggle('online', online);
  dot.title = label;
  dot.setAttribute('aria-label', label);
}
// Two-step confirm: the first click arms the button ("Confirm clear?") and only a second click
// within four seconds actually clears. Clearing removes history rows (done/error/canceled jobs);
// downloaded files are never touched. The timestamp (not just the timer) decides, so a click
// landing after the window re-arms instead of clearing.
let clearArmedAt = 0;
function armClear(button, label) {
  const now = Date.now();
  if (now - clearArmedAt < 4000 && button.textContent === label) return false;
  clearArmedAt = now;
  button.textContent = label;
  button.classList.add('arm');
  setTimeout(() => {
    if (Date.now() - clearArmedAt >= 4000) { button.textContent = 'Clear finished'; button.classList.remove('arm'); }
  }, 4000);
  return true;
}
function disarmClear(button) {
  clearArmedAt = 0;
  button.textContent = 'Clear finished';
  button.classList.remove('arm');
}
el('clear').addEventListener('click', async () => {
  if (requestBusy) return;
  if (armClear(el('clear'), 'Confirm clear?')) return;
  disarmClear(el('clear'));
  const restoreFocus = focusKept(el('clear'));
  requestBusy = true;
  el('clear').disabled = true;
  try {
    const result = await rpc('clear');
    setText('queueStatus', `${result.removed} finished jobs cleared from history. Downloaded files were not changed.`);
    lastQueuePayload = null;
  } catch (error) {
    setText('queueStatus', error.message);
  } finally {
    el('clear').disabled = false;
    requestBusy = false;
    restoreFocus();
  }
  await refreshQueue();
});
el('openDashboard').addEventListener('click', () => chrome.runtime.openOptionsPage());
// hostAcceptable (the 3.0 version floor + protocol-2 capability check) lives in common.js, shared
// with the dashboard since Stage D; the manifest pins the allowed extension id, so the host is
// trusted once it answers and only genuinely-too-old helpers are rejected.
el('checkHost').addEventListener('click', async () => {
  setText('hostStatus', 'Checking helper…');
  try {
    const h = await rpc('health');
    helperConnected = hostAcceptable(h);
    if (!helperConnected) throw new Error('The installed helper is incompatible: ' + (h && h.version ? h.version : 'no version') + '. Run the Brave Music Downloader setup to update or repair the helper.');
    setText('hostStatus', 'Connected via Native Messaging · v' + h.version);
    setOnline(true);
    updateButtons();
    await refreshQueue();
  } catch (error) {
    helperConnected = false;
    setOnline(false);
    queueUnavailable();
    setText('hostStatus', error.message + retryHint(error));
    updateButtons();
  }
});
for (const button of document.querySelectorAll('.tab')) {
  button.addEventListener('click', () => openTab(button.dataset.tab));
  // ARIA tablist keyboard model: arrows move between tabs (activating and focusing the new
  // one), Home/End jump to the first/last tab.
  button.addEventListener('keydown', (event) => {
    const tabs = [...document.querySelectorAll('.tab')];
    const index = tabs.indexOf(button);
    let target = null;
    if (event.key === 'ArrowRight') target = tabs[(index + 1) % tabs.length];
    else if (event.key === 'ArrowLeft') target = tabs[(index - 1 + tabs.length) % tabs.length];
    else if (event.key === 'Home') target = tabs[0];
    else if (event.key === 'End') target = tabs[tabs.length - 1];
    if (!target) return;
    event.preventDefault();
    openTab(target.dataset.tab);
    if (typeof target.focus === 'function') target.focus();
  });
}

(async function init() {
  // The version shown is the installed package's own, read from the manifest. A literal in the
  // page went stale in every release before this one (it still said v2.0 at 2.3).
  setText('appVersion', 'v' + chrome.runtime.getManifest().version);
  // Settings outcomes are reported beside the settings themselves, never in a pane that may be
  // hidden; the control is reverted by bindSettings when the save fails.
  const settingsNote = (text, isError) => {
    const note = el('settingsStatus');
    if (!note) return;
    note.textContent = text;
    note.classList.toggle('err', Boolean(isError));
  };
  const saved = await bindSettings({
    onSaved: (name) => settingsNote(name === 'format' ? 'Output format saved.' : 'Preferences saved.', false),
    onError: (error) => settingsNote('The setting was not saved: ' + error.message, true),
  });
  el('playlistUrl').addEventListener('input', () => el('playlistUrl').removeAttribute('aria-invalid'));
  bindAdvancedToggle(saved);
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  // The active tab's URL is readable because of the YouTube host permissions; any other tab
  // reports no URL and the popup asks for a YouTube video instead.
  const tabUrl = tab?.url || '';
  currentVideo = videoUrl(tabUrl);
  if (currentVideo) setText('track', tab.title || 'YouTube track');
  else {
    setText('track', 'Open a YouTube / YouTube Music video.');
    setText('trackStatus', 'Individual watch pages are supported.');
  }
  if (playlistUrl(tabUrl)) {
    el('playlistUrl').value = tabUrl;
    if (!currentVideo) openTab('playlist');
  }
  updateButtons();
  el('checkHost').click();
  createPoller(refreshQueue, 2000, document);
})().catch(error => setText('trackStatus', 'Startup failed: ' + error.message));

// Phase 20: opt-in browser-native preview (off by default, never authoritative).
// Runs the portable JS Audio Core in a Worker on a user-picked local file and
// labels the result as a preview; the Python helper's tags are unaffected.
// Every DOM access is guarded so test stubs without these elements stay inert.
(function initBrowserPreview() {
  const flag = el('browserPreview');
  const controls = el('browserPreviewControls');
  const fileInput = el('browserPreviewFile');
  const runBtn = el('browserPreviewRun');
  const out = el('browserPreviewResult');
  if (!flag || !controls || !fileInput || !runBtn || !out) return;
  const show = (text) => { out.textContent = text; };
  const hintEl = el('browserPreviewHint');
  const sync = () => {
    controls.hidden = !flag.checked;
    const hasFile = Boolean(flag.checked && fileInput.files && fileInput.files.length);
    runBtn.disabled = !hasFile;
    if (hintEl) hintEl.textContent = hasFile ? '' : 'Choose an audio file to estimate its tempo and key.';
  };
  flag.addEventListener('change', () => {
    sync();
    try { chrome.storage.local.set({browserPreview: flag.checked}); } catch (e) { /* storage unavailable: flag still applies this session */ }
  });
  fileInput.addEventListener('change', sync);
  try {
    chrome.storage.local.get(['browserPreview'], (saved) => {
      if (saved && saved.browserPreview) { flag.checked = true; sync(); }
    });
  } catch (e) { /* default off */ }
  runBtn.addEventListener('click', async () => {
    if (!flag.checked || !fileInput.files || !fileInput.files[0]) return;
    runBtn.disabled = true;
    show('Browser preview: decoding…');
    let worker = null;
    try {
      const file = fileInput.files[0];
      if (file.size > 50 * 1024 * 1024) { show('Browser preview: file is over 50 MB — pick a shorter track.'); return; }
      const buf = await file.arrayBuffer();
      const ctx = new OfflineAudioContext(1, 1, 48000);
      const decoded = await ctx.decodeAudioData(buf.slice(0));
      const channels = [];
      for (let c = 0; c < decoded.numberOfChannels; c++) channels.push(decoded.getChannelData(c).slice());
      show('Browser preview: analyzing in Worker…');
      worker = new Worker(chrome.runtime.getURL('audio/audio_core_worker.js'));
      const msg = await new Promise((resolve, reject) => {
        // A hung worker must not strand the button disabled forever: give up after a minute.
        const timer = setTimeout(() => reject(new Error('the preview worker did not answer within a minute')), 60000);
        worker.onmessage = (e) => { clearTimeout(timer); resolve(e.data); };
        worker.onerror = (e) => { clearTimeout(timer); reject(new Error(e.message || 'worker error')); };
        worker.postMessage({
          type: 'analyse', jobId: 'popup-preview', contractVersion: 3,
          sampleRate: decoded.sampleRate, channels,
        }, channels.map((c) => c.buffer));
      });
      if (msg.type !== 'result') throw new Error((msg.code || 'error') + ': ' + (msg.message || ''));
      const t = msg.result.tempo;
      const bpmText = t.bpm === null ? 'no tempo found' : `${t.bpm} BPM`;
      const keyText = msg.result.key ? ` · key ${msg.result.key}` : ' · key unclear';
      show(`Browser preview (experimental, not written to file): ${bpmText}${keyText}`);
    } catch (error) {
      show('Browser preview failed: ' + (error && error.message ? error.message : error));
    } finally {
      if (worker) worker.terminate();
      sync();
    }
  });
})();

// BMD 3.0 mini player (Prompt 6): mirrors the shared playback state; the popup
// only owns the <audio> element if the user presses play here (closing the
// popup then stops playback — the dashboard is the persistent surface).
(function initMiniPlayer() {
  const box = el('miniPlayer'), titleEl = el('miniTitle'), toggleBtn = el('miniToggle'), nextBtn = el('miniNext');
  if (!box || !titleEl || !toggleBtn || !nextBtn || typeof createPlayer !== 'function') return;
  const player = createPlayer({
    onMessage: (fn) => { try { chrome.runtime.onMessage?.addListener?.(fn); } catch { /* mirrors via storage only */ } },
    onState: (state) => {
      box.hidden = !state.track_id;
      if (state.track_id) {
        titleEl.textContent = `${state.title || 'Unknown'} — ${state.artist || ''}`;
        toggleBtn.textContent = state.playing ? '❚❚ Pause' : '▶ Play';
      }
    },
    onError: (error) => { titleEl.textContent = error.message; },
  });
  toggleBtn.addEventListener('click', () => player.toggle().catch(() => {}));
  nextBtn.addEventListener('click', () => player.next().catch(() => {}));
  player.init().catch(() => {});
})();
