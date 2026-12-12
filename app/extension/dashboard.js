'use strict';
// The options page: queue, playlist import, settings and diagnostics. It never talks to the native
// helper itself: common.js sends every request through the service worker's BMD_RPC bridge.
const E = id => document.getElementById(id);
const pageNames = {overview:'Overview',downloads:'Download queue',import:'Playlist import',settings:'Audio settings',diagnostics:'Diagnostics'};
const PAGE_SIZE = 50;
let jobs = [], recent = [], counts = {}, selection = [], filter = 'all', queueInFlight = false;
let nextCursor = null, extraPages = [], pagingGeneration = 0, refreshAgain = false;
let mutationInFlight = false;
// Whether a jobs read has ever succeeded, and whether the helper is currently unreachable.
// Until the first success the lists must say Loading…/unavailable, never a confident "0 jobs".
let jobsLoaded = false, connectionDown = false;

function setText(id, value) { E(id).textContent = String(value); }
function page(name) {
  if (!pageNames[name]) return;
  document.querySelectorAll('.nav').forEach(button => {
    button.classList.toggle('active',button.dataset.page === name);
    button.setAttribute('aria-current', button.dataset.page === name ? 'page' : 'false');
  });
  for (const item of Object.keys(pageNames)) E('page-' + item).hidden = item !== name;
  setText('heading',pageNames[name]);
  // Move keyboard focus to the new page's heading, so it is not left on a nav button whose page
  // is now hidden behind a different section.
  const heading = E('heading');
  if (heading && typeof heading.focus === 'function') heading.focus();
  if (name === 'overview' && filter !== 'all') refresh();
  if (name === 'diagnostics') checkDiagnostics(false);
  if (name === 'downloads') renderJobs();
}
// The shared card builder lives in common.js; the dashboard passes its presentation choices.
function displayStatus(job) {
  return jobCard(job, {titleFallback:'Track',
    classes:{top:'jobhead', title:'jobtitle', state:'state', desc:'jobmeta', actions:'actions'},
    onAction:(method, id, button) => jobAction(method, id, button)});
}
function hint(container, text) {
  container.replaceChildren();
  const p=document.createElement('p');p.textContent=text;container.append(p);
}
function fill(container, listed, emptyText = 'No matching jobs.') {
  if (!listed.length) return hint(container, emptyText);
  // A card is rebuilt only when what it says has changed; a running job's progress bar is updated in
  // place, so a button the keyboard is on keeps its focus through the two-second refresh.
  syncList(container, listed, job => job.id, jobStamp, displayStatus,
    (card, job) => { card.querySelector('progress').value = percentOf(job); });
}
function renderJobs() {
  if (!jobsLoaded) {
    // No successful read yet: stats stay "—" and both lists show the settled state (loading, or
    // unavailable while disconnected) instead of an empty-array "0 / No matching jobs." verdict.
    E('loadMore').hidden = true;
    hint(E('downloadList'), connectionDown
      ? 'Queue unavailable while the helper is disconnected. See Diagnostics, or run setup if the helper is not installed.'
      : 'Loading…');
    hint(E('recent'), connectionDown ? 'Nothing to show while the helper is disconnected.' : 'Loading…');
    return;
  }
  setText('statActive',activeCount(counts));setText('statDone',counts.done || 0);
  setText('statError',counts.error || 0);setText('statCanceled',counts.canceled || 0);
  fill(E('recent'),recent.slice(0,6),'No downloads yet.');
  fill(E('downloadList'),jobs);
  E('loadMore').hidden = !nextCursor;
}
function serverFilter() { return filter === 'all' ? undefined : filter; }
function merge(first, extras) {
  const seen = new Set(first.map(job => job.id));
  return first.concat(extras.filter(job => !seen.has(job.id)));
}
async function refresh() {
  // A refresh requested while one is in flight is not dropped: it runs again afterwards.
  // Results captured before a filter change (a new paging generation) are discarded, so a
  // stale reply can never overwrite the new filter's list.
  if (queueInFlight) { refreshAgain = true; return; }
  queueInFlight = true;
  try {
    do {
      refreshAgain = false;
      const generation = pagingGeneration;
      try {
        const data = await rpc('jobs',{limit:PAGE_SIZE,state:serverFilter()});
        if (generation !== pagingGeneration) continue;
        counts = data.counts || {};
        // Active jobs always sort first, so refreshing page one keeps progress live;
        // pages the person already loaded are kept underneath it.
        jobs = merge(data.jobs || [], extraPages);
        if (!extraPages.length) nextCursor = data.next_cursor || null;
        if (filter === 'all') recent = jobs;
        else if (!E('page-overview').hidden || !recent.length) recent = (await rpc('jobs',{limit:6})).jobs || [];
        if (generation !== pagingGeneration) continue;
        jobsLoaded = true; connectionDown = false;
        E('signal').classList.add('online');
        setText('connection','Connected');
        const overviewStatus = E('overviewStatus'); if (overviewStatus) overviewStatus.textContent = '';
        renderJobs();
      } catch (error) {
        if (generation !== pagingGeneration) continue;
        connectionDown = true;
        E('signal').classList.remove('online');
        setText('connection','Disconnected');
        setText('queueStatus',error.message);
        // queueStatus lives on the Download queue page; the Overview is where a disconnected
        // helper is first noticed, so it gets its own visible line there.
        const overviewStatus = E('overviewStatus'); if (overviewStatus) overviewStatus.textContent = error.message;
        // The Overview is the first page a new user sees: say why "Recent activity" is empty.
        if (!recent.length) hint(E('recent'),'Nothing to show while the helper is disconnected.');
        if (!jobs.length) hint(E('downloadList'),'Queue unavailable while the helper is disconnected. See Diagnostics, or run setup if the helper is not installed.');
      }
    } while (refreshAgain);
  } finally {queueInFlight=false;}
}
async function loadMore() {
  if (!nextCursor) return;
  // Capture the paging generation: if the filter changes or finished jobs are
  // cleared (resetPaging) while this page is in flight, the late reply belongs
  // to the old list and must not be merged into the new one.
  const generation = pagingGeneration;
  const cursor = nextCursor;
  const restoreFocus = focusKept(E('loadMore'));
  E('loadMore').disabled = true;
  try {
    const data = await rpc('jobs',{limit:PAGE_SIZE,cursor,state:serverFilter()});
    if (generation !== pagingGeneration) return;
    extraPages = merge(extraPages, data.jobs || []);
    nextCursor = data.next_cursor || null;
    jobs = merge(jobs, extraPages);
    renderJobs();
  } catch (error) { if (generation === pagingGeneration) setText('queueStatus',error.message); } finally {E('loadMore').disabled = false;restoreFocus();}
}
function resetPaging() { pagingGeneration++; extraPages = []; nextCursor = null; jobs = []; }
async function jobAction(method,id,button) {
  if (mutationInFlight) { if (button) button.disabled = false; return; }
  mutationInFlight = true;
  try {await rpc(method,{id});await refresh();setText('queueStatus',method === 'cancel' ? 'Canceled job.' : 'Job returned to queue.');}
  // After an ambiguous failure the queue is read again at once, so the list below shows what did
  // happen (the error message itself says to check the queue).
  catch (error) {setText('queueStatus',error.message);if (error.ambiguous) await refresh();}
  finally {mutationInFlight = false; if (button && button.isConnected !== false) button.disabled = false;}
}
async function quickDownload() {
  const url = videoUrl(E('singleUrl').value.trim());
  if (!url) { E('singleUrl').setAttribute('aria-invalid','true'); setText('singleStatus','Paste a supported YouTube video URL.'); return; }
  E('singleUrl').removeAttribute('aria-invalid');
  const restoreFocus = focusKept(E('singleAdd'));
  E('singleAdd').disabled=true;
  setText('singleStatus','Adding track…');
  try {
    const result=await rpc('enqueue',{...enqueueOptions(),url,title:'YouTube track'});
    setText('singleStatus',enqueueSummary(enqueueCounts(result)));
    await refresh();
  } catch (error) {setText('singleStatus',error.message);if (error.ambiguous) await refresh();} finally {E('singleAdd').disabled=false;restoreFocus();}
}
async function preview() {
  const url = playlistUrl(E('playlistUrl').value.trim());
  if (!url) { E('playlistUrl').setAttribute('aria-invalid','true'); setText('importStatus','Paste a supported YouTube playlist URL.'); return; }
  E('playlistUrl').removeAttribute('aria-invalid');
  const restoreFocus = focusKept(E('preview'));
  E('preview').disabled = true;
  E('playlistPreview').hidden = true;
  setText('importStatus','Reading playlist…');
  try {
    const data = await rpc('preview',{url});
    if (!Array.isArray(data.items) || !data.items.length) {
      setText('importStatus','This playlist has no tracks to import.');
      return;
    }
    selection = data.items.map(track=>({...track,selected:true}));
    setText('playlistName',data.title);
    const container = E('previewItems');container.replaceChildren();
    selection.forEach((track,i) => {
      container.append(previewRow(track, i, {rowClass:'previewitem',
        onToggle:(t, checked) => { t.selected = checked; updateSelection(); }}));
    });
    E('playlistPreview').hidden=false;
    updateSelection();
    setText('importStatus',data.count+' tracks loaded' + (data.truncated ? ' · first 200 only' : ''));
  } catch (error) {setText('importStatus',error.message);} finally {E('preview').disabled=false;restoreFocus();}
}
function updateSelection() {
  const selected = selection.filter(x=>x.selected).length;
  setText('selectedCount',selected+' / '+selection.length+' selected');
  E('selectAll').checked = selected > 0 && selected === selection.length;
  E('selectAll').indeterminate = selected > 0 && selected < selection.length;
  E('importSelected').disabled = selected === 0;
}
async function importSelected() {
  const items=selection.filter(x=>x.selected).map(({id,title})=>({id,title}));
  if (!items.length) return;
  const restoreFocus = focusKept(E('importSelected'));
  E('importSelected').disabled=true;
  setText('importStatus','Adding selected tracks…');
  let navigated = false;
  try {
    const res=await rpc('enqueue',{items,...enqueueOptions()});
    const counts=enqueueCounts(res);
    const summary=enqueueSummary(counts);
    setText('importStatus',summary);
    // Keep the result visible wherever the user lands: on the queue page when anything was
    // actually added, here when everything was already queued/downloaded.
    setText('queueStatus',summary);
    await refresh();
    if (counts.added) { page('downloads'); navigated = true; }
  } catch(error){setText('importStatus',error.message);if (error.ambiguous) await refresh();}finally{E('importSelected').disabled=false;if (!navigated) restoreFocus();}
}
function formatBytes(value) {
  if (!Number.isFinite(value)) return 'unknown';
  const units = ['B','KB','MB','GB','TB'];
  let size = value, unit = 0;
  while (size >= 1024 && unit < units.length - 1) { size /= 1024; unit++; }
  return size.toFixed(unit ? 1 : 0) + ' ' + units[unit];
}
function explainConnection(message) {
  const id = chrome.runtime.id;
  let help = message;
  if (/forbidden/i.test(message)) {
    // lliokng… is not a typo: it is this extension's pinned ID (derived from the manifest
    // "key", see extension_id.txt), the only origin the installed helper accepts.
    help = `Brave blocked this extension (its ID is ${id}). The helper only accepts lliokngbogdlnnjffdfgdjabpmjpobab; load the folder setup showed, not a copy without the manifest key.`;
  }
  else if (/not found/i.test(message)) help = 'Brave cannot find the helper registration. Run setup again, then reload the extension.';
  else if (/timed out/i.test(message)) help = 'The helper started but never answered. Run setup again (it now tests this) or run the hostcheck command from the README.';
  else if (/exited/i.test(message)) help = 'The helper stopped right after starting. See %LOCALAPPDATA%\\BraveMusicDownloader\\logs\\helper.log.';
  return help === message ? message : `${help} (${message})`;
}
async function checkDiagnostics(forceReconnect = false, deep = false) {
  setText('diagnosticConnection','Checking helper…');
  try {
    let health;
    if (forceReconnect) { try { health = await rpc('reconnect'); } catch { health = await rpc('health'); } }
    else health = await rpc('health');
    setText('diagnosticConnection', hostAcceptable(health)
      ? 'Connected · v'+health.version+' · '+health.transport
      : 'Incompatible helper v'+(health.version||'unknown')+' — run setup to update the helper');
    setText('outputPath',health.output);
    // Page opens are shallow (cached); the explicit Run checks button asks for deep,
    // which also verifies each app-owned tool's file hash against the install record.
    const report=await rpc('diagnostics', deep ? {deep:true} : {});
    const root=E('tools');root.replaceChildren();
    // The helper lists every tool it looked for; a report without that list still renders the rest.
    Object.entries(report?.tools || {}).forEach(([name,item])=>{
      const card=document.createElement('div');card.className='tool';
      const title=document.createElement('strong');title.textContent=(item.installed?'✓ ':'✕ ')+name;
      const version=document.createElement('small');version.textContent=item.version || 'Not found';
      const location=document.createElement('small');location.textContent=item.path || '';
      const owner=document.createElement('small');
      owner.textContent=item.source === 'missing' ? 'missing'
        : (item.source === 'app' ? 'private copy' : 'system copy') + (item.owned ? ' · installed by this app' : ' · not managed by this app');
      card.append(title,version,location,owner);
      if ('hash_matches_install' in item) {
        const integrity=document.createElement('small');
        integrity.textContent=item.hash_matches_install === null ? 'Integrity: not recorded at install'
          : item.hash_matches_install ? 'Integrity: matches installation record'
          : 'Integrity: MISMATCH — file differs from what setup installed; run Repair';
        card.append(integrity);
      }
      root.append(card);
    });
    const store=document.createElement('div');store.className='tool';
    const heading=document.createElement('strong');heading.textContent='Library & cache';
    const line1=document.createElement('small');
    line1.textContent='Queue database: '+(report.database ? 'schema '+report.database.schema+' · '+report.database.integrity+' · DB '+formatBytes(report.database.db_bytes||0)+' (WAL '+formatBytes(report.database.wal_bytes||0)+')' : 'unavailable');
    const line2=document.createElement('small');
    line2.textContent='Cache: '+formatBytes(report.cache_bytes)+' · Free space: '+formatBytes(report.free_bytes);
    const line3=document.createElement('small');
    line3.textContent='Helper log: '+(report.log_file || 'unavailable');
    store.append(heading,line1,line2,line3);root.append(store);
    setText('diagStatus',report.requirements_ok ? 'All required executables detected. Full YouTube support also needs yt-dlp\'s challenge solver and Deno.' : 'Problems: '+(report.issues || []).join('; ')+'. Run the setup again to repair.');
    // Notify-only update check (Stage F): only when the user enabled it on this page.
    // The helper asks GitHub, caches for a day, and never downloads anything itself.
    let updateEnabled = false;
    try { ({checkForUpdates: updateEnabled} = await chrome.storage.local.get('checkForUpdates')); } catch { }
    const toggle = E('checkForUpdates');
    if (toggle) toggle.checked = updateEnabled === true;
    if (updateEnabled) {
      try {
        const update = await rpc('updatecheck', {enabled:true});
        setText('updateStatus', update.state === 'available'
          ? `Update available: v${update.latest}. Download the new setup from ${update.url || 'the BMD GitHub releases page'} and compare its SHA-256 with the release's published SHA256SUMS.txt before running it. Nothing was downloaded automatically.`
          : update.state === 'current' ? 'This release is up to date.'
          : 'Update check unavailable right now (network or GitHub); this does not affect downloads.');
      } catch {
        setText('updateStatus', 'Update check unavailable right now (network or GitHub); this does not affect downloads.');
      }
    } else setText('updateStatus', '');
  } catch (error) {
    setText('diagnosticConnection','Disconnected');
    setText('diagStatus',explainConnection(error.message) + retryHint(error));
  }
}
// What the Overview says about the output follows the chosen format, as the files do.
const PROFILES = {
  wav: ['24', '24-bit PCM WAV', 'Uncompressed and lossless: the largest files. Tags, BPM, key and cover are embedded in the file.'],
  flac: ['24', '24-bit FLAC', 'Lossless at about half the size of WAV, with tags, BPM, key and cover embedded.'],
  mp3: ['320', 'MP3 · 320 kbps', 'Lossy, but plays everywhere; tags, BPM, key and cover are embedded.'],
};
function showProfile(format) {
  const [bits, name, note] = PROFILES[format] || PROFILES.wav;
  setText('profileBits',bits); setText('profileFormat',name); setText('profileNote',note);
}
async function init() {
  // Settings load here and stay in step with the popup, which shows the same controls.
  const saved = await bindSettings({
    onSaved: (name) => {
      if (name === 'format') showProfile(E('format').value);
      E('settingsStatus').classList.remove('err');
      setText('settingsStatus', name === 'format' ? 'Output format saved.' : 'Preferences saved.');
    },
    onChanged: () => showProfile(E('format').value),
    onError: (error) => { E('settingsStatus').classList.add('err'); setText('settingsStatus', 'The setting was not saved: ' + error.message); },
  });
  showProfile(E('format').value);
  bindAdvancedToggle(saved);
  document.querySelectorAll('.nav').forEach(button=>button.addEventListener('click',()=>page(button.dataset.page)));
  document.querySelectorAll('.filter').forEach(button=>button.addEventListener('click',()=>{
    filter=button.dataset.filter;
    document.querySelectorAll('.filter').forEach(x=>{
      x.classList.toggle('active',x===button);
      x.setAttribute('aria-pressed',String(x===button));
    });
    resetPaging();
    renderJobs();
    refresh();
  }));
  E('refresh').addEventListener('click',refresh);
  E('goSettings').addEventListener('click',()=>page('settings'));
  E('goQueue').addEventListener('click',()=>page('downloads'));
  E('singleAdd').addEventListener('click',quickDownload);
  E('preview').addEventListener('click',preview);
  for (const [input, action] of [[E('singleUrl'), quickDownload], [E('playlistUrl'), preview]])
    input.addEventListener('keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); action(); } });
  for (const input of [E('singleUrl'), E('playlistUrl')])
    input.addEventListener('input', () => input.removeAttribute('aria-invalid'));
  E('selectAll').addEventListener('change',event=>{
    selection.forEach(x=>x.selected=event.target.checked);
    E('previewItems').querySelectorAll('input[type=checkbox]').forEach(input=>input.checked=event.target.checked);
    updateSelection();
  });
  E('importSelected').addEventListener('click',importSelected);
  // Two-step confirm (same pattern as the popup): first click arms, a second click within four
  // seconds clears history rows only; downloaded files are never touched.
  let clearArmedAt = 0;
  const armClear = () => {
    const button = E('clearFinished'), now = Date.now();
    if (now - clearArmedAt < 4000 && button.textContent === 'Confirm clear?') return false;
    clearArmedAt = now;
    button.textContent = 'Confirm clear?';
    button.classList.add('arm');
    setTimeout(() => { if (Date.now() - clearArmedAt >= 4000) { button.textContent = 'Clear finished'; button.classList.remove('arm'); } }, 4000);
    return true;
  };
  E('clearFinished').addEventListener('click',async()=>{
    if (mutationInFlight) return;
    if (armClear()) return;
    clearArmedAt = 0;
    E('clearFinished').textContent = 'Clear finished';
    E('clearFinished').classList.remove('arm');
    mutationInFlight = true;
    const restoreFocus = focusKept(E('clearFinished'));
    E('clearFinished').disabled = true;
    try {
      const x=await rpc('clear');
      resetPaging();
      setText('queueStatus',x.removed+' finished jobs cleared from history. Downloaded files were not changed.');
      await refresh();
    }
    catch(error){setText('queueStatus',error.message);}
    finally{E('clearFinished').disabled = false;mutationInFlight = false;restoreFocus();}
  });
  E('checkDependencies').addEventListener('click',() => checkDiagnostics(true, true));
  const updateToggle = E('checkForUpdates');
  if (updateToggle) updateToggle.addEventListener('change', async () => {
    try { await chrome.storage.local.set({checkForUpdates: updateToggle.checked}); } catch { }
    checkDiagnostics(false);
  });
  E('loadMore').addEventListener('click',loadMore);
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    // Prefill only from a tab whose URL is a video or a playlist. The YouTube host permissions
    // expose the URL of YouTube tabs; any other tab reports none.
    const tabUrl = tab?.url || '';
    if (videoUrl(tabUrl)) E('singleUrl').value = tabUrl;
    if (playlistUrl(tabUrl)) E('playlistUrl').value = tabUrl;
  } catch { /* The active tab could not be read: nothing to prefill. */ }
  await refresh();
  createPoller(refresh,2200,document);
}
// The version shown is the installed package's own, read from the manifest. A literal in the
// page went stale in every release before this one (it still said v2.0 at 2.3).
setText('appVersion','v'+chrome.runtime.getManifest().version);
init().catch(error=>setText('connection',error.message));
