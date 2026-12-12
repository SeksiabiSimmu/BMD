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
    button.setAttribute('aria-pressed', String(active));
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
  try {
    const request = isSingle ? {url: currentVideo, title: el('track').textContent} : {items};
    const counts = enqueueCounts(await rpc('enqueue', {...enqueueOptions(), ...request}));
    setText(status, enqueueSummary(counts));
    await refreshQueue();
    if (counts.added) openTab('queue');
  } catch (error) {
    setText(status, error.message);
    // The action may have happened after all: show the queue as it is now.
    if (error.ambiguous) await refreshQueue();
  } finally { busyAdd = false; updateButtons(); restoreFocus(); }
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
    const label=document.createElement('label'); label.className='playlist-row';
    const checkbox=document.createElement('input'); checkbox.type='checkbox'; checkbox.checked=true;
    checkbox.addEventListener('change',()=>{entry.selected=checkbox.checked;updateSelected();});
    const info=document.createElement('span'); info.className='playlist-info';
    const title=document.createElement('strong'); title.textContent=`${index+1}. ${entry.title}`;
    const by=document.createElement('small'); by.textContent=entry.artist || entry.id;
    info.append(title,by); label.append(checkbox,info); container.append(label);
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
  if (!url) { setText('playlistStatus','Paste a supported YouTube playlist URL.'); return; }
  const restoreFocus = focusKept(el('preview'));
  busyPreview=true; updateButtons();
  setText('playlistStatus','Reading playlist track list…');
  el('previewArea').hidden=true;
  try {
    const data=await rpc('preview',{url});
    renderPreview(data);
    setText('playlistStatus',`${data.count} tracks listed${data.truncated?' (first 200 only)':''}. Choose tracks below.`);
  } catch (error) { setText('playlistStatus',error.message); }
  finally {busyPreview=false;updateButtons();restoreFocus();}
});
el('enqueueSelected').addEventListener('click', () => {
  const selected=playlistPreview.filter((x)=>x.selected).map(({id,title})=>({id,title}));
  if (selected.length) enqueue(selected);
});

async function act(method,id) {
  if (requestBusy) return;
  requestBusy=true;
  try {
    await rpc(method,{id});
    await refreshQueue();
  } catch (error) {
    setText('queueStatus',error.message);
    if (error.ambiguous) await refreshQueue();
  } finally {requestBusy=false;}
}
function jobCard(job) {
  const box=document.createElement('article');box.className='job';
  const top=document.createElement('div');top.className='job-top';
  const title=document.createElement('div');title.className='job-title';title.textContent=job.title || job.filename || job.video_id;
  const state=document.createElement('span');state.className='job-state '+job.state;
  state.textContent=(job.state || '?').toUpperCase();top.append(title,state);
  const desc=document.createElement('div');desc.className='job-desc';
  desc.textContent=(job.message||'')+(job.state==='done' && job.filename?` · ${job.artist||''} / ${job.album||'Singles'} / ${job.filename}`:'')+
    (job.state==='done' && job.artwork_source && job.artwork_source!=='none'?` · Art: ${job.artwork_source}`:'');
  const progress=document.createElement('progress');progress.className='job-progress';progress.max=100;progress.value=percentOf(job);
  progress.setAttribute('aria-label','Progress for '+(title.textContent||'track'));
  const actions=document.createElement('div');actions.className='job-actions';
  if (['queued','running'].includes(job.state)) {
    const cancel=document.createElement('button');cancel.textContent='Cancel';
    cancel.setAttribute('aria-label','Cancel '+(title.textContent||'track'));
    cancel.addEventListener('click',()=>act('cancel',job.id));actions.append(cancel);
  } else if (['error','canceled'].includes(job.state)) {
    const retry=document.createElement('button');retry.textContent='↻ Retry';
    retry.setAttribute('aria-label','Retry '+(title.textContent||'track'));
    retry.addEventListener('click',()=>act('retry',job.id));actions.append(retry);
  }
  box.append(top,desc,progress,actions);
  return box;
}
function hint(text) {
  const empty=document.createElement('div'); empty.className='hint'; empty.textContent=text;
  el('jobList').replaceChildren(empty);
}
// "Loading…" ends only with a first successful read. Until then a failed request has to say that the
// queue is not available, or that word stays on screen for as long as the helper is unreachable. The
// reason itself is shown once, by the Native connection panel.
function queueUnavailable() {
  if (!lastQueuePayload) setText('counts','Queue unavailable. The Native connection panel below has the reason.');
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
  syncList(el('jobList'), jobs, (job) => job.id, jobStamp, jobCard,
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
el('clear').addEventListener('click', async () => {
  if (requestBusy) return;
  const restoreFocus = focusKept(el('clear'));
  requestBusy = true;
  el('clear').disabled = true;
  try {
    const result = await rpc('clear');
    setText('queueStatus', `${result.removed} finished jobs cleared from history.`);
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
// The helper reports its real VERSION over native messaging. The manifest pins the allowed extension
// id, so the host is trusted once it answers; the popup only rejects a host that is genuinely too old
// for the current RPC contract. The floor is 2.3.0: the first helper that accepts the `format`
// enqueue parameter (WAV/FLAC/MP3). An older helper would fail those requests.
function hostAcceptable(h) {
  if (!h || typeof h.version !== 'string' || !h.transport) return false;
  const [major, minor] = h.version.split('.').map((n) => Number(n));
  if (!Number.isInteger(major) || !Number.isInteger(minor)) return false;
  return major > 2 || (major === 2 && minor >= 3);
}
el('checkHost').addEventListener('click', async () => {
  setText('hostStatus', 'Checking local host…');
  try {
    const h = await rpc('health');
    helperConnected = hostAcceptable(h);
    if (!helperConnected) throw new Error('The installed host is incompatible: ' + (h && h.version ? h.version : 'no version'));
    setText('hostStatus', 'Connected via Native Messaging · v' + h.version);
    setOnline(true);
    updateButtons();
    await refreshQueue();
  } catch (error) {
    helperConnected = false;
    setOnline(false);
    queueUnavailable();
    setText('hostStatus', error.message);
    updateButtons();
  }
});
for (const button of document.querySelectorAll('.tab')) button.addEventListener('click', () => openTab(button.dataset.tab));

(async function init() {
  // The version shown is the installed package's own, read from the manifest. A literal in the
  // page went stale in every release before this one (it still said v2.0 at 2.3).
  setText('appVersion', 'v' + chrome.runtime.getManifest().version);
  const saved = await bindSettings({onError: (error) => setText('trackStatus', 'The setting was not saved: ' + error.message)});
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
  const sync = () => {
    controls.hidden = !flag.checked;
    runBtn.disabled = !(flag.checked && fileInput.files && fileInput.files.length);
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
      const buf = await file.arrayBuffer();
      const ctx = new OfflineAudioContext(1, 1, 48000);
      const decoded = await ctx.decodeAudioData(buf.slice(0));
      const channels = [];
      for (let c = 0; c < decoded.numberOfChannels; c++) channels.push(decoded.getChannelData(c).slice());
      show('Browser preview: analysing in Worker…');
      worker = new Worker(chrome.runtime.getURL('audio/audio_core_worker.js'));
      const msg = await new Promise((resolve, reject) => {
        worker.onmessage = (e) => resolve(e.data);
        worker.onerror = (e) => reject(new Error(e.message || 'worker error'));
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
