'use strict';
// The options page: queue, playlist import, settings and diagnostics. It never talks to the native
// helper itself: common.js sends every request through the service worker's BMD_RPC bridge.
const E = id => document.getElementById(id);
const pageNames = {overview:'Overview',downloads:'Download queue',library:'Music library',analytics:'Analytics',assistant:'AI assistant',settings:'Audio settings',diagnostics:'Diagnostics'};
const PAGE_DESCRIPTIONS = {
  overview:'Helper connection, recent activity and a quick way to add a track.',
  downloads:'Your queue, retries and playlist imports.',
  library:'Browse, play and manage your local music collection.',
  analytics:'Library and download statistics, computed locally on this computer.',
  assistant:'Optional AI help over your library — off by default; you confirm every suggested action.',
  settings:'Output format and audio preferences, shared with the popup and page button.',
  diagnostics:'Connection and installation health checks.'};
const PAGE_SIZE = 50;
let jobs = [], recent = [], counts = {}, selection = [], filter = 'all', queueInFlight = false;
let nextCursor = null, extraPages = [], pagingGeneration = 0, refreshAgain = false;
let mutationInFlight = false;
// Whether a jobs read has ever succeeded, and whether the helper is currently unreachable.
// Until the first success the lists must say Loading…/unavailable, never a confident "0 jobs".
let jobsLoaded = false, connectionDown = false;

function setText(id, value) { E(id).textContent = String(value); }
// Two-step confirm for destructive actions (same pattern as Clear finished):
// first click arms (visible state), a second click within 4 s executes.
function armButton(button, label = 'Confirm?') {
  if (!button) return false;
  const now = Date.now();
  if (button.dataset.armedAt && now - Number(button.dataset.armedAt) < 4000) return false;
  button.dataset.armedAt = String(now);
  const original = button.textContent;
  button.textContent = label;
  button.classList.add('arm');
  setTimeout(() => {
    if (Date.now() - Number(button.dataset.armedAt) >= 4000) {
      button.textContent = original; button.classList.remove('arm'); delete button.dataset.armedAt;
    }
  }, 4000);
  return true;
}
function page(name) {
  if (!pageNames[name]) return;
  document.querySelectorAll('.nav').forEach(button => {
    button.classList.toggle('active',button.dataset.page === name);
    button.setAttribute('aria-current', button.dataset.page === name ? 'page' : 'false');
  });
  for (const item of Object.keys(pageNames)) E('page-' + item).hidden = item !== name;
  setText('heading',pageNames[name]);
  const desc = E('pageDesc'); if (desc) desc.textContent = PAGE_DESCRIPTIONS[name] || '';
  // Move keyboard focus to the new page's heading, so it is not left on a nav button whose page
  // is now hidden behind a different section.
  const heading = E('heading');
  if (heading && typeof heading.focus === 'function') heading.focus();
  if (name === 'overview' && filter !== 'all') refresh();
  if (name === 'diagnostics') checkDiagnostics(false);
  if (name === 'downloads') renderJobs();
  if (name === 'library') { refreshLibrary(true); refreshPlaylists(); refreshLibStats(); refreshFacets(); }
  if (name === 'analytics') refreshAnalytics();
  if (name === 'assistant') refreshAssistant();
}
// Downloads tabs: Queue | Import playlist (playlist import moved here in the Phase 03 shell).
function dlTab(name) {
  const queue = name === 'queue';
  const q = E('dlTabQueue'), i = E('dlTabImport'), qb = E('dlTabQueueBtn'), ib = E('dlTabImportBtn');
  if (!q || !i) return;
  q.hidden = !queue; i.hidden = queue;
  qb?.setAttribute('aria-selected', String(queue)); ib?.setAttribute('aria-selected', String(!queue));
  if (qb) qb.tabIndex = queue ? 0 : -1;
  if (ib) ib.tabIndex = queue ? -1 : 0;
}
const DTABS = [['overview', 'dtOverviewBtn', 'detailTabOverview'], ['intelligence', 'dtIntelligenceBtn', 'detailTabIntelligence'],
  ['metadata', 'dtMetadataBtn', 'detailTabMetadata'], ['audio', 'dtAudioBtn', 'detailTabAudio'], ['dj', 'dtDjBtn', 'detailTabDj']];
function dtab(name) {
  for (const [n, btn, panel] of DTABS) {
    const on = n === name;
    const b = E(btn), p = E(panel);
    if (b) { b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; }
    if (p) p.hidden = !on;
  }
}
// The shared card builder lives in common.js; the dashboard passes its presentation choices.
function displayStatus(job) {
  const card = jobCard(job, {titleFallback:'Track',
    classes:{top:'jobhead', title:'jobtitle', state:'state', desc:'jobmeta', actions:'actions'},
    onAction:(method, id, button) => jobAction(method, id, button)});
  // Fallback artwork tile: jobs carry no library track id, so per-track artwork
  // cannot be resolved truthfully here (media artwork is keyed by track id).
  const art = document.createElement('div'); art.className = 'jobart'; art.setAttribute('aria-hidden', 'true');
  art.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>';
  card.prepend(art);
  const pct = document.createElement('span'); pct.className = 'jobpct'; pct.textContent = percentOf(job) + '%';
  card.querySelector('progress')?.after(pct);
  if (job.state === 'error' && job.last_error) {
    const err = document.createElement('div'); err.className = 'jobmeta joberror'; err.textContent = job.last_error;
    card.querySelector('.actions')?.before(err);
  }
  return card;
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
    (card, job) => { card.querySelector('progress').value = percentOf(job);
      const t = card.querySelector('.jobpct'); if (t) t.textContent = percentOf(job) + '%'; });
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
        const gd = E('goDiagnostics2'); if (gd) gd.hidden = true;
        E('signal').classList.add('online');
        setText('connection','Connected');
        const ovT = E('ovConnText'); if (ovT) ovT.textContent = 'Connected';
        const ovS = E('ovSignal'); if (ovS) ovS.classList.add('online');
        const ovH = E('ovConnHint'); if (ovH) ovH.textContent = 'Helper is answering locally.';
        const overviewStatus = E('overviewStatus'); if (overviewStatus) overviewStatus.textContent = '';
        renderJobs();
      } catch (error) {
        if (generation !== pagingGeneration) continue;
        connectionDown = true;
        const gd2 = E('goDiagnostics2'); if (gd2) gd2.hidden = false;
        E('signal').classList.remove('online');
        setText('connection','Disconnected');
        const ovT2 = E('ovConnText'); if (ovT2) ovT2.textContent = 'Disconnected';
        const ovS2 = E('ovSignal'); if (ovS2) ovS2.classList.remove('online');
        const ovH2 = E('ovConnHint'); if (ovH2) ovH2.textContent = 'Open Diagnostics, or run setup again to repair the helper.';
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
  try {await rpc(method, method === 'priority' ? {id, priority: 2} : {id});await refresh();setText('queueStatus',method === 'cancel' ? 'Canceled job.' : method === 'priority' ? 'Job moved to high priority.' : 'Job returned to queue.');}
  // After an ambiguous failure the queue is read again at once, so the list below shows what did
  // happen (the error message itself says to check the queue).
  catch (error) {setText('queueStatus',error.message);if (error.ambiguous) await refresh();}
  finally {mutationInFlight = false; if (button && button.isConnected !== false) button.disabled = false;}
}
// ---- BMD 3.0 music library -------------------------------------------------
// Read/write through the same SW RPC bridge as everything else; the host owns
// the tracks index. Removing a track from the library never deletes its file.
let libTracks = [], libCursor = null, libSelected = null, libBusy = false;
let pendingTrack = null;
let libGeneration = 0, selectGeneration = 0;
let libChecked = new Set(), lastBatchId = null;
function updateBatchCount() { const el = E('batchCount'); if (el) el.textContent = `${libChecked.size} selected`; }
let libPlaylists = [], libOpenPlaylist = null;
function libParams(cursor) {
  const filters = {};
  const format = E('libFormat')?.value;
  if (format) filters.format = format;
  const artist = E('libArtist')?.value;
  if (artist) filters.artist = artist;
  return {q: E('libSearch')?.value.trim() || '', filters, sort: E('libSort')?.value || 'added',
          limit: 50, ...(cursor ? {cursor} : {})};
}
function fmtDuration(seconds) {
  if (!Number.isFinite(seconds)) return '';
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`;
}
function renderLibrary() {
  const box = E('libList'); if (!box) return;
  box.replaceChildren();
  if (!libTracks.length) {
    const searching = E('libSearch')?.value.trim() || E('libFormat')?.value || E('libArtist')?.value;
    hint(box, searching ? 'No tracks match this search — clear the search or filters to see the whole library.'
                        : 'No tracks yet — download something first, or queue a track from the popup.');
  }
  for (const track of libTracks) {
    const wrap = document.createElement('div'); wrap.className = 'trackwrap';
    const check = document.createElement('input'); check.type = 'checkbox'; check.className = 'libcheck';
    check.checked = libChecked.has(track.id);
    check.setAttribute('aria-label', 'Select for batch edits: ' + (track.title || 'track'));
    check.addEventListener('change', () => {
      if (check.checked) libChecked.add(track.id); else libChecked.delete(track.id);
      updateBatchCount();
    });
    const row = document.createElement('button');
    row.type = 'button';
    row.className = 'trackrow' + (libSelected?.id === track.id ? ' selected' : '');
    row.setAttribute('aria-current', libSelected?.id === track.id ? 'true' : 'false');
    const thumb = document.createElement('span'); thumb.className = 'libthumb'; thumb.setAttribute('aria-hidden', 'true');
    thumb.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>';
    const thumbImg = document.createElement('img'); thumbImg.className = 'libthumb-img'; thumbImg.alt = ''; thumbImg.hidden = true;
    thumbImg.dataset.trackId = track.id;
    thumbImg.onerror = () => { thumbImg.hidden = true; };
    thumb.append(thumbImg);
    if (player?.artworkUrlFor) player.artworkUrlFor(track.id).then((url) => { thumbImg.src = url; thumbImg.hidden = false; }).catch(() => {});
    const main = document.createElement('span');
    const title = document.createElement('strong'); title.textContent = track.title || 'Unknown title';
    const sub = document.createElement('small'); sub.className = 'jobmeta';
    sub.textContent = [track.artist || 'Unknown artist', track.album || '', track.format?.toUpperCase() || '',
      fmtDuration(track.duration_sec), track.bpm ? `${track.bpm} BPM` : '', track.camelot || track.key_sig || '',
      track.file_present === false ? 'File missing' : '']
      .filter(Boolean).join(' · ');
    main.append(title, sub);
    row.append(thumb, main);
    row.addEventListener('click', () => selectTrack(track));
    wrap.append(check, row);
    box.append(wrap);
  }
  const more = E('libMore'); if (more) more.hidden = !libCursor;
}
async function refreshLibrary(reset = false) {
  if (!E('libList')) return;
  if (reset) { libGeneration++; libCursor = null; }
  const generation = libGeneration;
  try {
    if (reset) setText('libStatus', 'Searching…');
    const data = await rpc('library.search', libParams(reset ? null : libCursor));
    if (generation !== libGeneration) return; // a newer search superseded this one
    const tracks = Array.isArray(data?.tracks) ? data.tracks : [];
    libTracks = reset ? tracks : libTracks.concat(tracks);
    libCursor = data?.next_cursor || null;
    renderLibrary();
    setText('libStatus', libTracks.length ? '' : 'No tracks in the library yet — download something first.');
  } catch (error) {
    if (generation !== libGeneration) return;
    setText('libStatus', error.message);
    if (!libTracks.length) hint(E('libList'), 'Library unavailable while the helper is disconnected. See Diagnostics, or run setup if the helper is not installed.');
  }
}
async function refreshFacets() {
  const select = E('libArtist');
  if (!select) return;
  try {
    const facets = await rpc('library.facets');
    const current = select.value;
    select.replaceChildren();
    const all = document.createElement('option'); all.value = ''; all.textContent = 'All artists';
    select.append(all);
    for (const artist of (facets.artists || [])) {
      const opt = document.createElement('option');
      opt.value = artist.name; opt.textContent = artist.name;
      select.append(opt);
    }
    select.value = current;
  } catch { /* facets are an enhancement; search still works unfiltered */ }
}
async function refreshLibStats() {
  if (!E('libStats')) return;
  try {
    const stats = await rpc('library.stats');
    if (stats && Number.isFinite(stats.tracks))
      setText('libStats', `${stats.tracks} tracks · ${formatBytes(stats.bytes || 0)}` +
        (stats.missing_files ? ` · ${stats.missing_files} missing file(s)` : ''));
  } catch { setText('libStats', 'Library statistics unavailable while the helper is disconnected.'); }
}
async function selectTrack(track, force = false) {
  if (!force && libSelected && libSelected.id !== track.id && Object.keys(collectChangedFields(libSelected)).length) {
    pendingTrack = track;
    const bar = E('dirtyBar'); if (bar) bar.hidden = false;
    return;
  }
  const bar0 = E('dirtyBar'); if (bar0) bar0.hidden = true;
  const selectGen = ++selectGeneration;
  libSelected = track;
  renderLibrary();
  const detail = E('libDetail'); if (!detail) return;
  try {
    const full = await rpc('library.get', {id: track.id});
    if (selectGen !== selectGeneration) return; // a newer selection superseded this one
    libSelected = full;
    setText('libDetailTitle', full.title || 'Unknown title');
    const fields = [['Artist', full.artist], ['Album', full.album], ['Album artist', full.album_artist],
      ['Genre', full.genre], ['Year', full.year], ['Track', full.track_no], ['Disc', full.disc_no],
      ['Composer', full.composer], ['ISRC', full.isrc], ['Format', full.format?.toUpperCase()],
      ['Duration', fmtDuration(full.duration_sec)], ['Size', full.size ? formatBytes(full.size) : null],
      ['Tempo', full.bpm ? `${full.bpm} BPM` : null], ['Tempo (alt)', full.bpm_alt],
      ['Tempo confidence (score)', full.bpm_confidence], ['Ambiguity', full.bpm_ambiguity],
      ['Key', full.key_sig], ['Camelot', full.camelot], ['Loudness', full.loudness_lufs != null ? `${Number(full.loudness_lufs).toFixed(1)} LUFS` : null],
      ['File', full.path], ['File present', full.file_present === false ? 'No — file is missing' : 'Yes'],
      ['Artwork', full.artwork_source], ['Source', full.source_url]];
    const body = E('libDetailBody'); body.replaceChildren();
    for (const [label, value] of fields) {
      if (value === null || value === undefined || value === '') continue;
      const dt = document.createElement('div'); dt.textContent = label;
      const dd = document.createElement('strong'); dd.textContent = String(value);
      body.append(dt, dd);
    }
    detail.hidden = false;
    const subEl = E('libDetailSub'); if (subEl) subEl.textContent = [full.artist, full.album, full.format?.toUpperCase()].filter(Boolean).join(' · ');
    dtab('overview');
    const dim = E('libDetailArtImg'), prev = E('mdArtPreview');
    if (player?.artworkUrlFor) {
      const hideArt = () => { if (dim) dim.hidden = true; const u = E('mdArtUrl')?.value.trim() || ''; if (prev && !/^https:\/\//i.test(u)) prev.hidden = true; };
      if (dim) dim.onerror = hideArt;
      if (prev) prev.onerror = () => { prev.hidden = true; };
      player.artworkUrlFor(full.id).then((url) => {
        if (dim) { dim.src = url; dim.hidden = false; }
        if (prev) { prev.src = url; prev.hidden = false; }
      }).catch(hideArt);
    }
    const auIn = E('auInput'); if (auIn) auIn.textContent = full.path ? String(full.path).split(/[\\/]/).pop() : '—';
    fillStudioFields(full);
    E('libDetailTitle')?.focus?.();
    try {
      const validation = await rpc('metadata.validate', {id: full.id});
      setText('mdIssues', validation?.issues?.length ? 'Metadata issues: ' + validation.issues.join('; ') : 'Metadata looks complete.');
    } catch { setText('mdIssues', ''); }
    try { renderIntel(await rpc('intelligence.report', {id: full.id}), full); }
    catch { renderIntel(null); }
    renderLibrary();
  } catch (error) { if (selectGen === selectGeneration) { setText('libDetailStatus', error.message); setText('libStatus', error.message); } }
}
// ---- BMD 3.0 studios (Prompt 8) --------------------------------------------
const MD_FIELDS = [['mdTitle', 'title'], ['mdArtist', 'artist'], ['mdAlbum', 'album'],
  ['mdAlbumArtist', 'album_artist'], ['mdGenre', 'genre'], ['mdYear', 'date'],
  ['mdTrackNo', 'track_number'], ['mdComposer', 'composer'], ['mdIsrc', 'isrc'],
  ['mdBpm', 'bpm'], ['mdKey', 'key'], ['mdUserTags', 'user_tags'],
  ['mdPublisher', 'publisher'], ['mdDiscNo', 'disc_number']];
function fillStudioFields(track) {
  for (const [id, key] of MD_FIELDS) {
    const el = E(id); if (!el) continue;
    const column = {date: 'year', track_number: 'track_no', disc_number: 'disc_no', key: 'key_sig'}[key] || key;
    const value = track[column];
    el.value = value == null ? '' : String(value);
  }
  const fnName = E('fnName');
  if (fnName && track.path) fnName.value = String(track.path).split(/[\\/]/).pop();
  updateRnPreview();
}
function setMdStatus(text, kind = '') {
  const el = E('mdStatus'); if (!el) return;
  el.textContent = text;
  el.className = 'status' + (kind ? ' ' + kind : '');
}
function mdFieldError(msg, id) {
  setMdStatus(msg, 'err');
  const el = E(id); if (el) el.setAttribute('aria-invalid', 'true');
}
const RN_TOKENS = ['artist', 'album', 'album_artist', 'title', 'genre', 'year', 'track', 'track_no', 'disc_no', 'bpm', 'key', 'camelot', 'format'];
function updateRnPreview() {
  const out = E('rnPreview'); if (!out) return;
  const hint = E('rnHint');
  const val = (id) => E(id)?.value.trim() || '';
  const values = {artist: val('mdArtist'), album: val('mdAlbum'), album_artist: val('mdAlbumArtist'), title: val('mdTitle'),
    genre: val('mdGenre'), year: val('mdYear'), track_no: val('mdTrackNo'), track: val('mdTrackNo'),
    disc_no: val('mdDiscNo'), bpm: val('mdBpm'), key: val('mdKey'), camelot: libSelected?.camelot || '', format: libSelected?.format || ''};
  const tpl = E('rnTemplate')?.value || '';
  const unknown = [...tpl.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).filter((t) => !RN_TOKENS.includes(t));
  if (unknown.length) {
    out.textContent = `Unknown variable {${unknown[0]}} — the helper will reject this template.`;
    hint?.classList.add('warn-text');
    return;
  }
  hint?.classList.remove('warn-text');
  const rendered = tpl.replace(/\{(\w+)\}/g, (m, t) => String(values[t] ?? ''));
  const joined = rendered.split('/').map((s) => s.trim().replace(/^\.+|\.+$/g, '')).filter(Boolean).join('/');
  out.textContent = joined || '— (renders empty; the helper will reject it)';
}
function collectChangedFields(track) {
  const fields = {};
  for (const [id, key] of MD_FIELDS) {
    const el = E(id); if (!el) continue;
    const raw = el.value.trim();
    const column = {date: 'year', track_number: 'track_no', disc_number: 'disc_no', key: 'key_sig'}[key] || key;
    const current = track[column];
    const currentText = current == null ? '' : String(current);
    if (raw === currentText) continue;
    if (raw === '') fields[key] = null;
    else if (key === 'date') fields[key] = raw;
    else if (key === 'track_number' || key === 'disc_number') fields[key] = Number(raw);
    else if (key === 'bpm') fields[key] = Number(raw);
    else fields[key] = raw;
  }
  return fields;
}
async function pollJob(jobId, statusEl) {
  for (let i = 0; i < 120; i++) {
    const job = await rpc('status', {id: jobId});
    if (job.state === 'done') return job;
    if (['error', 'canceled'].includes(job.state)) throw new Error(job.last_error || job.message || 'Job failed');
    if (statusEl) setText(statusEl, job.message || 'Working…');
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error('Timed out waiting for the job; check the Download queue.');
}
function renderCompare(result) {
  const box = E('auCompare'); if (!box || !result) return;
  box.replaceChildren();
  const fmt = (v) => v == null ? '—' : String(v);
  const rows = [['Operation', result.op], ['Before format', result.before?.format],
    ['After format', result.after?.format], ['Before size', result.before?.size_bytes != null ? formatBytes(result.before.size_bytes) : null],
    ['After size', result.after?.size_bytes != null ? formatBytes(result.after.size_bytes) : null],
    ['Loudness before', result.before?.loudness_lufs != null ? `${Number(result.before.loudness_lufs).toFixed(1)} LUFS` : null],
    ['Loudness after', result.after?.loudness_lufs != null ? `${Number(result.after.loudness_lufs).toFixed(1)} LUFS` : null],
    ['True peak after', result.after?.true_peak_dbtp != null ? `${Number(result.after.true_peak_dbtp).toFixed(1)} dBTP` : null],
    ['Output file', result.after?.path ? String(result.after.path).split(/[\\/]/).pop() : null]];
  for (const [label, value] of rows) {
    if (value == null || value === '') continue;
    const dt = document.createElement('div'); dt.textContent = label;
    const dd = document.createElement('strong'); dd.textContent = fmt(value);
    box.append(dt, dd);
  }
}
function renderIntel(report, track) {
  const body = E('libIntelBody');
  if (!body) return;
  body.replaceChildren();
  let rendered = 0;
  const sectionRows = (title, rows) => {
    const useful = rows.filter(([, v]) => v !== null && v !== undefined && v !== '');
    if (!useful.length) return;
    const h = document.createElement('h4'); h.className = 'intel-h'; h.textContent = title; body.append(h);
    for (const [label, value] of useful) {
      const dt = document.createElement('div'); dt.textContent = label;
      const dd = document.createElement('strong'); dd.textContent = String(value);
      body.append(dt, dd);
      rendered += 1;
    }
  };
  const detectionRows = () => track ? [
    ['BPM', track.bpm], ['BPM (alternative)', track.bpm_alt], ['Tempo confidence (score)', track.bpm_confidence],
    ['Tempo ambiguity', track.bpm_ambiguity], ['Key', track.key_sig], ['Camelot', track.camelot]] : [];
  if (!report) {
    const p = document.createElement('p');
    p.textContent = 'Not analysed yet — run deep analysis for loudness, clipping, spectral and fingerprint measurements.';
    p.className = 'intel-note';
    body.append(p);
    sectionRows('Detection (measured estimates)', detectionRows());
    return;
  }
  const note = document.createElement('p');
  note.className = 'intel-note';
  note.textContent = 'BPM and key are measured estimates, not guaranteed facts. Confidence is a score, not a probability.';
  body.append(note);
  const pct = (v) => v == null ? null : `${(Number(v) * 100).toFixed(1)}%`;
  const bands = [[63,125],[125,250],[250,500],[500,1000],[1000,2000],[2000,4000],[4000,8000],[8000,10000],[10000,11025]];
  sectionRows('Loudness', [
    ['Loudness', report.loudness_lufs != null ? `${Number(report.loudness_lufs).toFixed(1)} LUFS (BS.1770)` : null],
    ['True peak', report.true_peak_dbtp != null ? `${Number(report.true_peak_dbtp).toFixed(1)} dBTP` : null],
    ['Dynamic range', report.dynamic_range_db != null ? `${report.dynamic_range_db} dB` : null]]);
  sectionRows('Clipping & silence', [
    ['Clipping', report.clipping?.classification],
    ['Silence', pct(report.silence?.silence_ratio)],
    ['Leading silence', report.silence?.leading_silence_sec != null ? `${report.silence.leading_silence_sec}s` : null]]);
  sectionRows('Spectrum', [
    ['Spectral centroid', report.spectral?.centroid_hz != null ? `${report.spectral.centroid_hz} Hz (22.05 kHz band approx.)` : null],
    ['Spectral rolloff 85%', report.spectral?.rolloff_hz != null ? `${report.spectral.rolloff_hz} Hz` : null],
    ['HF energy >8 kHz', pct(report.spectral?.hf_energy_ratio)],
    ['Frequency bands', Array.isArray(report.spectral?.band_energies)
      ? report.spectral.band_energies.map((v, i) => `${bands[i][0]}–${bands[i][1]} Hz ${pct(v)}`).join(' · ') : null],
    ['Source', report.source?.codec ? `${report.source.codec}${report.source.bit_rate_kbps ? ` · ${report.source.bit_rate_kbps} kbps measured` : ''}` : null]]);
  sectionRows('Acoustic fingerprint', [
    ['Fingerprint blocks', report.fingerprint?.blocks?.length ?? null]]);
  sectionRows('Detection (measured estimates)', detectionRows());
  sectionRows('Analysis', [
    ['Analysis', report.algo_version ? `${report.algo_version} · ${report.bpm_key_algo || ''}` : null],
    ['Notes', Array.isArray(report.indicators) && report.indicators.length ? report.indicators.join('; ') : null]]);
  const sectionErrors = Object.entries(report).filter(([k]) => k.endsWith('_error'))
    .map(([k, v]) => [`Section ${k.replace(/_error$/, '')}`, v]);
  sectionRows('Section errors', sectionErrors);
  if (!rendered) {
    const p = document.createElement('p'); p.textContent = 'Analysis returned no measurements (see Run deep analysis).';
    body.append(p);
  }
}
async function refreshPlaylists() {
  if (!E('plList')) return;
  try {
    const data = await rpc('playlists.list');
    libPlaylists = Array.isArray(data?.playlists) ? data.playlists : [];
    const box = E('plList'); box.replaceChildren();
    const select = E('libPlaylistSelect'); if (select) select.replaceChildren();
    if (!libPlaylists.length) hint(box, 'No playlists yet. Create one above, then add tracks from their details.');
    for (const pl of libPlaylists) {
      const row = document.createElement('div'); row.className = 'plrow';
      const label = document.createElement('span');
      label.textContent = `${pl.name} (${pl.kind}${pl.kind === 'manual' ? ` · ${pl.manual_count || 0} tracks` : ' · smart'})`;
      const open = document.createElement('button'); open.className = 'subtle'; open.textContent = 'Open';
      open.addEventListener('click', () => openPlaylist(pl.id));
      const del = document.createElement('button'); del.className = 'subtle'; del.textContent = 'Delete';
      del.setAttribute('aria-label', 'Delete playlist ' + pl.name);
      del.addEventListener('click', async () => {
        if (armButton(del, 'Confirm delete?')) return;
        try { await rpc('playlists.delete', {id: pl.id}); await refreshPlaylists(); }
        catch (error) { setText('plStatus', error.message); }
      });
      row.append(label, open, del);
      box.append(row);
      if (select) {
        const opt = document.createElement('option'); opt.value = pl.id; opt.textContent = pl.name;
        select.append(opt);
      }
    }
  } catch (error) { setText('plStatus', error.message); }
}
async function openPlaylist(id) {
  try {
    const pl = await rpc('playlists.get', {id});
    libOpenPlaylist = pl;
    const box = E('plList'); box.replaceChildren();
    const head = document.createElement('p');
    head.textContent = `${pl.name} — ${Array.isArray(pl.tracks) ? pl.tracks.length : 0} tracks` +
      (pl.truncated ? ' (first 200)' : '');
    box.append(head);
    (pl.tracks || []).forEach((track, trackIndex) => {
      const row = document.createElement('div'); row.className = 'plrow';
      const label = document.createElement('span');
      label.textContent = `${track.title || 'Unknown'} — ${track.artist || ''}`;
      const playBtn = document.createElement('button'); playBtn.className = 'subtle'; playBtn.textContent = '▶ Play';
      playBtn.addEventListener('click', async () => {
        if (!player) return;
        try { await player.play(track, pl.tracks, trackIndex, pl.name); }
        catch (error) { setText('plStatus', error.message); }
      });
      row.append(label, playBtn);
      if (pl.kind === 'manual') {
        const remove = document.createElement('button'); remove.className = 'subtle'; remove.textContent = 'Remove';
        remove.addEventListener('click', async () => {
          try { await rpc('playlists.remove', {id: pl.id, track_id: track.id}); await openPlaylist(pl.id); await refreshPlaylists(); }
          catch (error) { setText('plStatus', error.message); }
        });
        row.append(remove);
      }
      box.append(row);
    });
    const back = document.createElement('button'); back.className = 'subtle'; back.textContent = 'All playlists';
    back.addEventListener('click', refreshPlaylists);
    box.append(back);
  } catch (error) { setText('plStatus', error.message); }
}
async function runLibChecks() {
  const out = E('libCheckOut'); if (!out) return;
  setText('libCheckOut', 'Checking…');
  try {
    const [consistency, duplicates] = await Promise.all([
      rpc('library.consistency'), rpc('library.duplicates')]);
    const lines = [
      `Tracks checked: ${consistency?.total ?? '?'}`,
      `Missing files: ${consistency?.missing_files?.length ?? 0}`,
      `Size drift: ${consistency?.size_drift?.length ?? 0}`,
      `Untagged: ${consistency?.untagged?.length ?? 0}`,
    ];
    for (const group of (duplicates?.groups || [])) {
      const kind = group.class === 'exact_file_duplicate' ? 'Exact duplicate files'
        : group.class === 'same_isrc' ? 'Same ISRC (same recording)'
        : group.class === 'acoustic_match' ? `Acoustic fingerprint match (similarity ${group.similarity ?? '?'})`
        : 'Possibly the same recording (title/artist/duration match — not proof)';
      lines.push(`${kind}: ${group.track_ids?.length || 0} tracks`);
    }
    setText('libCheckOut', lines.join(' · ') + '. Reporting only — nothing was deleted or changed.');
  } catch (error) { setText('libCheckOut', error.message); }
}
async function bulkJobAction(method, states, label) {
  if (mutationInFlight) return;
  const targets = jobs.filter((job) => states.includes(job.state));
  if (!targets.length) { setText('queueStatus', `No ${label} jobs in the loaded list.`); return; }
  mutationInFlight = true;
  const bulkButtons = [E('cancelQueued'), E('retryLoaded')].filter(Boolean);
  bulkButtons.forEach((b) => { b.disabled = true; });
  let done = 0;
  try {
    for (const job of targets) { await rpc(method, {id: job.id}); done++; }
    setText('queueStatus', `${done} job(s) ${method === 'cancel' ? 'canceled' : 'returned to the queue'}.`);
  } catch (error) { setText('queueStatus', error.message); }
  finally { mutationInFlight = false; bulkButtons.forEach((b) => { b.disabled = false; }); await refresh(); }
}
// ---- BMD 3.0 analytics + assistant + DJ (Prompt 9) -------------------------
function barRows(el, items, suffix = '') {
  if (!el) return;
  el.replaceChildren();
  const max = Math.max(1, ...items.map((i) => Number(i.value) || 0));
  for (const item of items) {
    const row = document.createElement('div'); row.className = 'barrow';
    const label = document.createElement('span'); label.className = 'barbar-label'; label.textContent = item.label; label.title = item.label;
    const bar = document.createElement('div'); bar.className = 'barbar';
    bar.title = `${item.label}: ${item.value}${suffix}`;
    bar.style.width = `${Math.max(2, Math.round(((Number(item.value) || 0) / max) * 100))}%`;
    const val = document.createElement('span'); val.textContent = `${item.value}${suffix}`;
    row.append(label, bar, val);
    el.append(row);
  }
  if (!items.length) { const p = document.createElement('p'); p.className = 'state-empty'; p.textContent = 'No data yet.'; el.append(p); }
}
let analyticsInFlight = false;
async function refreshAnalytics() {
  if (!E('anCards') || analyticsInFlight) return;
  analyticsInFlight = true;
  try {
    const days = Number(E('anDays')?.value || 30);
    const data = await rpc('stats.overview', {days});
    const lib = data.library || {};
    const cards = E('anCards'); cards.replaceChildren();
    const rows = [['Tracks', lib.tracks ?? '—'], ['Storage', lib.bytes != null ? formatBytes(lib.bytes) : '—'],
      ['Artists', lib.artists ?? '—'], ['Albums', lib.albums ?? '—'],
      ['Download success', data.downloads?.success_rate != null ? `${Math.round(data.downloads.success_rate * 100)}%` : '—'],
      ['With BPM', data.analysis ? `${data.analysis.has_bpm_pct}%` : '—'],
      ['With key', data.analysis ? `${data.analysis.has_key_pct}%` : '—'],
      ['Fully analysed', data.analysis ? `${data.analysis.analysed_pct}%` : '—'],
      ['Title present', data.metadata_completeness ? `${data.metadata_completeness.title_pct}%` : '—'],
      ['Artist present', data.metadata_completeness ? `${data.metadata_completeness.artist_pct}%` : '—'],
      ['Album present', data.metadata_completeness ? `${data.metadata_completeness.album_pct}%` : '—'],
      ['Duplicate candidates (same size)', data.duplicate_candidates?.same_size_groups ?? '—'],
      ['Duplicate candidates (same title+artist)', data.duplicate_candidates?.same_title_artist_groups ?? '—']];
    for (const [label, value] of rows) {
      const dt = document.createElement('div'); dt.textContent = label;
      const dd = document.createElement('strong'); dd.textContent = String(value);
      cards.append(dt, dd);
    }
    barRows(E('anFormats'), (lib.by_format || []).map((f) => ({label: String(f.format).toUpperCase(), value: f.bytes})), '');
    barRows(E('anBpm'), (data.bpm_distribution || []).map((b) => ({label: b.range, value: b.count})));
    barRows(E('anKeys'), Object.entries(data.keys || {}).map(([k, v]) => ({label: k, value: v})));
    barRows(E('anTopArtists'), (data.top_artists || []).map((a) => ({label: a.artist, value: a.count})));
    const byDay = new Map();
    for (const row of (data.downloads?.by_day || [])) byDay.set(row.day, (byDay.get(row.day) || 0) + (row.count || 0));
    let points = [...byDay.entries()].map(([day, count]) => ({label: day, value: count}));
    if (points.length > 31) {
      // Honest aggregation for long ranges: weekly buckets instead of a truncated tail.
      const t0 = Date.parse(points[0].label + 'T00:00:00Z');
      const buckets = new Map();
      for (const p of points) {
        const w = Math.max(0, Math.floor((Date.parse(p.label + 'T00:00:00Z') - t0) / 604800000));
        const key = new Date(t0 + w * 604800000).toISOString().slice(0, 10);
        buckets.set(key, (buckets.get(key) || 0) + p.value);
      }
      points = [...buckets.entries()].map(([label, value]) => ({label: 'Week of ' + label, value}));
    }
    barRows(E('anDownloads'), points);
    const dlTitle = E('anDownloadsTitle');
    if (dlTitle) dlTitle.textContent = days === 0 ? 'Downloads (all time)' : `Downloads (last ${days} days)`;
    if (!lib.tracks) setAnStatus('No tracks yet — analytics will appear after downloads.');
    else if (data.analysis && data.analysis.analysed_pct === 0 && data.analysis.has_bpm_pct === 0)
      setAnStatus('No tracks have been analysed yet — run deep analysis from a track in the Library.');
    else setAnStatus('');
  } catch (error) {
    setAnStatus(error.message, 'err');
    hint(E('anCards'), 'Analytics unavailable while the helper is disconnected.');
    for (const id of ['anFormats', 'anBpm', 'anKeys', 'anTopArtists', 'anDownloads']) barRows(E(id), []);
  } finally { analyticsInFlight = false; }
}
function setAnStatus(text, kind = '') {
  const el = E('anStatus'); if (!el) return;
  el.textContent = text;
  el.className = 'status' + (kind ? ' ' + kind : '');
}
let asMessages = [], asConversationId = null, asBusy = false;
function setAsStatus(text, kind = '') {
  const el = E('asStatus'); if (!el) return;
  el.textContent = text;
  el.className = 'status' + (kind ? ' ' + kind : '');
}
function setAsChat(text, kind = '') {
  const el = E('asChatStatus'); if (!el) return;
  el.textContent = text;
  el.className = 'status' + (kind ? ' ' + kind : '');
}
const AS_HINT = 'Ask about your library — e.g. “find 128 BPM tracks in 8A”, “which tracks are missing metadata?”, “explain this track’s key”. Suggestions appear as cards you confirm yourself; nothing runs automatically.';
function asShowHint() {
  const th = E('asThread'); if (!th) return;
  th.replaceChildren();
  const p = document.createElement('p'); p.className = 'hint'; p.textContent = AS_HINT;
  th.append(p);
}
const ACTION_INFO = {
  enqueue_track: 'Queues this track for download. Nothing is downloaded until you confirm.',
  retag_suggest: 'Updates this track’s tags via a background job. Review the values first.',
  reanalyse: 'Runs deep audio analysis on this track in the background.',
  open_library_search: 'Opens the library with this search. Changes nothing.'};
function asAppend(role, text, actions) {
  const thread = E('asThread'); if (!thread) return;
  for (const child of [...thread.children]) if (child.className === 'hint') child.remove();
  const box = document.createElement('div'); box.className = 'chatmsg ' + role;
  const p = document.createElement('p'); p.textContent = text; box.append(p);
  for (const action of (actions || [])) {
    const card = document.createElement('div'); card.className = 'actioncard';
    const label = document.createElement('strong'); label.textContent = action.label || action.type;
    const detail = document.createElement('small');
    detail.textContent = ' ' + Object.entries(action.params || {})
      .map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join(' · ').slice(0, 200);
    const note = document.createElement('small'); note.className = 'action-note';
    note.textContent = ' ' + (ACTION_INFO[action.type] || 'Review before applying — nothing runs until you press Apply.');
    const apply = document.createElement('button'); apply.className = 'subtle inline'; apply.textContent = 'Apply (confirm)';
    const dismiss = document.createElement('button'); dismiss.className = 'subtle inline'; dismiss.textContent = 'Dismiss';
    apply.addEventListener('click', async () => {
      apply.disabled = true; dismiss.disabled = true;
      const applied = await applyAction(action);
      if (applied) { apply.textContent = 'Applied ✓'; }
      else { apply.disabled = false; dismiss.disabled = false; apply.textContent = 'Apply (confirm)'; }
    });
    dismiss.addEventListener('click', () => {
      card.classList.add('dismissed');
      apply.disabled = true; dismiss.disabled = true; dismiss.textContent = 'Dismissed';
    });
    card.append(label, document.createElement('br'), detail, note, document.createElement('br'), apply, dismiss);
    box.append(card);
  }
  thread.append(box);
  while (thread.children.length > 60) thread.children[0].remove();
  thread.scrollTop = thread.scrollHeight;
}
async function applyAction(action) {
  try {
    if (action.type === 'enqueue_track') {
      const result = await rpc('enqueue', {...enqueueOptions(), url: action.params.url, title: 'Suggested track'});
      setAsChat(enqueueSummary(enqueueCounts(result)), 'ok');
      await refresh();
    } else if (action.type === 'retag_suggest') {
      await rpc('metadata.update', {id: action.params.track_id, fields: action.params.fields || {}});
      setAsChat('Tag suggestion queued — watch the Download queue.', 'ok');
      await refresh();
    } else if (action.type === 'reanalyse') {
      await rpc('intelligence.analyse', {id: action.params.track_id});
      setAsChat('Analysis complete.', 'ok');
      await refreshLibrary(true);
    } else if (action.type === 'open_library_search') {
      page('library');
      const searchEl = E('libSearch'); if (searchEl) searchEl.value = action.params.q || '';
      await refreshLibrary(true);
    } else {
      setAsChat('Unknown suggested action; nothing was applied.', 'err');
      return false;
    }
    return true;
  } catch (error) { setAsChat(error.message, 'err'); return false; }
}
async function refreshAssistant() {
  try {
    const status = await rpc('assistant.status');
    const enabledEl = E('asEnabled'); if (enabledEl) enabledEl.checked = !!status.enabled;
    const providerEl = E('asProvider'); if (providerEl) providerEl.value = status.provider || 'none';
    const modelEl = E('asModel'); if (modelEl) modelEl.value = status.model || '';
    setText('asKeyState', status.key_set ? 'API key saved on this computer' : 'No API key saved');
    if (status.endpoint_host) setText('asEndpointHint', `Stored endpoint host: ${status.endpoint_host} (blank keeps it)`);
    const convs = await rpc('assistant.conversations').catch(() => ({conversations: []}));
    const select = E('asConvSelect');
    if (select) {
      select.replaceChildren();
      for (const conv of (convs.conversations || [])) {
        const opt = document.createElement('option');
        opt.value = conv.id;
        opt.textContent = conv.title || 'Conversation';
        select.append(opt);
      }
    }
    refreshAssistantControls();
    setAsStatus(status.enabled ? `Assistant enabled (${status.provider}).` : 'Assistant is off — core BMD features work without it.', status.enabled ? 'ok' : '');
  } catch (error) { setAsStatus(error.message, 'err'); }
}
function refreshAssistantControls() {
  const provider = E('asProvider')?.value || 'none';
  const grid = E('asConfigGrid'); if (grid) grid.disabled = provider === 'none';
  const key = E('asKey'); if (key) key.disabled = provider !== 'openai-compatible';
}
async function sendAssistant() {
  if (asBusy) return;
  const input = E('asInput');
  const text = input?.value.trim();
  if (!text) return;
  asBusy = true;
  input.value = '';
  const sendBtn = E('asSend'); if (sendBtn) sendBtn.disabled = true;
  input.disabled = true;
  const mine = {role: 'user', content: text};
  asMessages.push(mine);
  asAppend('user', text);
  setAsChat('Thinking…');
  try {
    const context = {};
    if (E('asAttachTrack')?.checked && libSelected) context.track_id = libSelected.id;
    if (E('asAttachSearch')?.checked) context.search = {q: E('libSearch')?.value.trim() || ''};
    const result = await rpc('assistant.chat', {messages: asMessages.slice(-10),
      ...(Object.keys(context).length ? {context} : {}),
      ...(asConversationId ? {conversation_id: asConversationId} : {})});
    asConversationId = result.conversation_id || asConversationId;
    asMessages.push({role: 'assistant', content: result.reply || ''});
    asAppend('assistant', result.reply || '(no reply)', result.actions);
    setAsChat(result.dropped_actions ? `${result.dropped_actions} invalid suggestion(s) were discarded.` : '', result.dropped_actions ? 'warn' : '');
  } catch (error) {
    const ix = asMessages.indexOf(mine);
    if (ix >= 0) asMessages.splice(ix, 1);
    setAsChat(error.message, 'err');
  } finally {
    asBusy = false;
    if (sendBtn) sendBtn.disabled = false;
    input.disabled = false;
  }
}
async function runDjRecommend() {
  if (!libSelected) return;
  setText('djStatus', 'Scoring compatibility…');
  try {
    const data = await rpc('dj.recommend', {id: libSelected.id, limit: 10});
    const box = E('djResults'); box.replaceChildren();
    const recs = data.recommendations || [];
    if (!recs.length) { hint(box, 'No other tracks to recommend from yet.'); }
    recs.forEach((rec, i) => {
      const card = document.createElement('div'); card.className = 'djcard';
      const head = document.createElement('div');
      const strong = document.createElement('strong'); strong.textContent = rec.track.title || 'Unknown';
      const score = document.createElement('span'); score.className = 'djscore'; score.textContent = 'score ' + rec.score;
      head.append(strong, score);
      const meta = document.createElement('small'); meta.className = 'djmeta';
      meta.textContent = `${rec.track.artist || ''} — ${((rec.explanation || []).join('; ')) || 'compatible estimate'}`;
      const play = document.createElement('button'); play.className = 'subtle inline'; play.textContent = '▶ Play queue';
      play.addEventListener('click', async () => {
        if (!player) return;
        try { await player.play(rec.track, recs.map((r) => r.track), i, 'DJ recommendations'); }
        catch (error) { setText('djStatus', error.message); }
      });
      card.append(head, meta, play);
      box.append(card);
    });
    setText('djStatus', `Top seed-relative matches for “${data.seed?.title || 'track'}” (heuristic — review by ear).`);
  } catch (error) { setText('djStatus', error.message); }
}
async function runDjPlaylist() {
  if (!libSelected) return;
  setText('djStatus', 'Building playlist…');
  try {
    const data = await rpc('dj.playlist', {id: libSelected.id, length: 12});
    const box = E('djResults'); box.replaceChildren();
    (data.tracks || []).forEach((track, ti) => {
      const row = document.createElement('div'); row.className = 'plrow';
      const tr = (data.transitions || []).find((t) => t.to_id === track.id);
      const label = document.createElement('span');
      label.textContent = `${track.title || 'Unknown'} — ${track.artist || ''}` +
        (tr ? ` · transition ${tr.score}: ${(tr.explanation || []).join('; ')}` : ' · seed');
      const play = document.createElement('button'); play.className = 'subtle inline'; play.textContent = '▶ Play';
      play.addEventListener('click', async () => {
        if (!player || !data.tracks?.length) return;
        try { await player.play(track, data.tracks, ti, 'DJ playlist'); }
        catch (error) { setText('djStatus', error.message); }
      });
      row.append(label, play);
      box.append(row);
    });
    const playAll = document.createElement('button'); playAll.className = 'primary'; playAll.textContent = '▶ Play playlist';
    playAll.addEventListener('click', async () => {
      if (!player || !data.tracks?.length) return;
      try { await player.play(data.tracks[0], data.tracks, 0, 'DJ playlist'); }
      catch (error) { setText('djStatus', error.message); }
    });
    box.append(playAll);
    setText('djStatus', 'Heuristic sequence — compatibility is estimated, not guaranteed.');
  } catch (error) { setText('djStatus', error.message); }
}

// ---- BMD 3.0 playback bar (Prompt 6) ---------------------------------------
let player = null, pbPeaks = null, pbPeakTrack = null, pbShownTrack = null;
function drawWave(state) {
  const canvas = E('pbWave');
  const ctx = canvas?.getContext?.('2d');
  if (!canvas || !ctx || !pbPeaks?.length) return;
  const {width, height} = canvas;
  ctx.clearRect(0, 0, width, height);
  const duration = state.queue?.[state.index]?.duration_sec || 0;
  const played = duration > 0 ? Math.min(1, (state.position || 0) / duration) : 0;
  const barW = width / pbPeaks.length;
  pbPeaks.forEach((peak, i) => {
    const h = Math.max(2, Math.round(peak * height));
    ctx.fillStyle = (i / pbPeaks.length) <= played ? '#7aa8ff' : '#42557a';
    ctx.fillRect(i * barW, (height - h) / 2, Math.max(1, barW - 0.5), h);
  });
}
async function renderPlayer(state) {
  const bar = E('playbackBar');
  if (!bar || !state) return;
  bar.hidden = !state.track_id;
  document.body?.classList?.toggle('has-player', !!state.track_id);
  const pbErr = E('pbError'); if (pbErr && state.playing) pbErr.hidden = true;
  if (!state.track_id) return;
  setText('pbTitle', state.title || 'Unknown title');
  setText('pbArtist', state.artist || '');
  setText('pbContext', state.context_label || '');
  setText('pbToggle', state.playing ? '❚❚' : '▶');
  E('pbToggle')?.setAttribute('aria-label', state.playing ? 'Pause' : 'Play');
  const duration = state.queue?.[state.index]?.duration_sec || 0;
  setText('pbTime', `${fmtClock(state.position)} / ${fmtClock(duration)}`);
  E('pbToggle')?.setAttribute('aria-busy', String(!!state.loading));
  const seekEl = E('pbSeek');
  if (seekEl) seekEl.setAttribute('aria-valuetext', `${fmtClock(state.position)} of ${fmtClock(duration)}`);
  if (seekEl && document.activeElement !== seekEl)
    seekEl.value = duration > 0 ? String(Math.round((state.position / duration) * 1000)) : '0';
  const vol = E('pbVolume');
  if (vol && document.activeElement !== vol) vol.value = String(state.volume ?? 1);
  const repeat = E('pbRepeat');
  if (repeat) { repeat.setAttribute('aria-pressed', String(state.repeat !== 'off'));
    repeat.title = 'Repeat: ' + (state.repeat || 'off'); }
  const shuffle = E('pbShuffle');
  if (shuffle) shuffle.setAttribute('aria-pressed', String(!!state.shuffle));
  if (pbShownTrack !== state.track_id) {
    pbShownTrack = state.track_id;
    pbPeaks = null;
    const art = E('pbArt');
    if (art && player) {
      try { art.src = await player.artworkUrlFor(state.track_id); } catch { art.src = ''; }
      art.onerror = () => { art.src = ''; };
    }
    rpc('media.peaks', {id: state.track_id})
      .then((data) => { if (pbShownTrack === state.track_id) { pbPeaks = data?.peaks || null; drawWave(state); } })
      .catch(() => {});
  }
  drawWave(state);
}
function wirePlayer() {
  if (!E('playbackBar') || typeof createPlayer !== 'function') return;
  player = createPlayer({
    onState: (state) => { renderPlayer(state).catch(() => {}); },
    onError: (error) => { const pe = E('pbError'); if (pe) { pe.textContent = error.message; pe.hidden = false; } else setText('libStatus', error.message); },
    onMessage: (fn) => { try { chrome.runtime.onMessage?.addListener?.(fn); } catch { /* mirrors via storage only */ } },
  });
  const on = (id, event, fn) => { const el = E(id); if (el) el.addEventListener(event, fn); };
  on('pbToggle', 'click', () => player.toggle().catch(() => {}));
  on('pbNext', 'click', () => player.next().catch(() => {}));
  on('pbPrev', 'click', () => player.prev().catch(() => {}));
  on('pbShuffle', 'click', () => player.setShuffle(!player.getState().shuffle).catch(() => {}));
  on('pbRepeat', 'click', () => {
    const mode = player.getState().repeat;
    player.setRepeat(mode === 'off' ? 'all' : mode === 'all' ? 'one' : 'off').catch(() => {});
  });
  on('pbVolume', 'input', (event) => { player.setVolume(Number(event.target.value)).catch(() => {}); });
  let seekTimer = null;
  on('pbSeek', 'input', (event) => {
    const st = player.getState();
    const duration = st.queue?.[st.index]?.duration_sec || 0;
    if (!(duration > 0)) return;
    const seconds = (Number(event.target.value) / 1000) * duration;
    setText('pbTime', `${fmtClock(seconds)} / ${fmtClock(duration)}`);
    clearTimeout(seekTimer);
    seekTimer = setTimeout(() => player.seek(seconds).catch(() => {}), 120);
  });
  on('pbSeek', 'change', (event) => {
    const st = player.getState();
    const duration = st.queue?.[st.index]?.duration_sec || 0;
    if (duration > 0) player.seek((Number(event.target.value) / 1000) * duration).catch(() => {});
  });
  const bar = E('playbackBar');
  bar.addEventListener('keydown', (event) => {
    const tag = event.target?.tagName || '';
    if (event.ctrlKey && event.key === 'ArrowRight') { event.preventDefault(); player.next().catch(() => {}); }
    else if (event.ctrlKey && event.key === 'ArrowLeft') { event.preventDefault(); player.prev().catch(() => {}); }
    else if (event.key === ' ' && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(tag)) {
      event.preventDefault(); player.toggle().catch(() => {});
    }
  });
  on('libPlay', 'click', async () => {
    if (!libSelected) return;
    try { await player.play(libSelected, libTracks, libTracks.findIndex((t) => t.id === libSelected.id), 'Library'); }
    catch (error) { setText('libStatus', error.message); }
  });
  // Keep page bottom padding matched to the real (possibly wrapped) bar height.
  try {
    const barH = E('playbackBar');
    const applyBarH = () => { document.documentElement?.style?.setProperty('--player-h', Math.ceil(barH.getBoundingClientRect().height) + 'px'); };
    if (barH && typeof ResizeObserver === 'function') new ResizeObserver(applyBarH).observe(barH);
    applyBarH();
  } catch { /* cosmetic only; CSS fallback height applies */ }
  player.init().catch(() => {});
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
let previewRowBadges = new Map();
let importInFlight = false;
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
    previewRowBadges = new Map();
    const queuedIds = new Set([...jobs, ...extraPages].filter((j) => ['queued', 'running'].includes(j.state)).map((j) => j.video_id).filter(Boolean));
    selection.forEach((track,i) => {
      const row = previewRow(track, i, {rowClass:'previewitem',
        onToggle:(t, checked) => { t.selected = checked; updateSelection(); }});
      if (track.duration) { const d = document.createElement('small'); d.textContent = fmtDuration(track.duration); row.append(d); }
      const badge = document.createElement('span'); badge.className = 'badge badge-queued'; badge.hidden = true;
      if (queuedIds.has(track.id)) { badge.textContent = 'In queue'; badge.hidden = false; }
      previewRowBadges.set(track.id, badge);
      row.append(badge);
      container.append(row);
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
  if (importInFlight) return;
  const items=selection.filter(x=>x.selected).map(({id,title})=>({id,title}));
  if (!items.length) return;
  importInFlight = true;
  const restoreFocus = focusKept(E('importSelected'));
  E('importSelected').disabled=true;
  E('preview').disabled = true;
  const sa = E('selectAll'); if (sa) sa.disabled = true;
  setText('importStatus','Adding selected tracks…');
  let navigated = false;
  try {
    const res=await rpc('enqueue',{items,...enqueueOptions()});
    const counts=enqueueCounts(res);
    const summary=enqueueSummary(counts);
    const dup = new Set(res?.duplicate || []), exist = new Set(res?.existing || []);
    for (const it of items) {
      const b = previewRowBadges.get(it.id); if (!b) continue;
      if (exist.has(it.id)) { b.textContent = 'Already downloaded'; b.className = 'badge badge-exists'; }
      else if (dup.has(it.id)) { b.textContent = 'Already queued'; b.className = 'badge badge-queued'; }
      else { b.textContent = 'Queued'; b.className = 'badge badge-added'; }
      b.hidden = false;
    }
    setText('importStatus',summary);
    // Keep the result visible wherever the user lands: on the queue page when anything was
    // actually added, here when everything was already queued/downloaded.
    setText('queueStatus',summary);
    await refresh();
    if (counts.added) { page('downloads'); navigated = true; }
  } catch(error){setText('importStatus',error.message);if (error.ambiguous) await refresh();}finally{importInFlight=false;const pv=E('preview');if(pv)pv.disabled=false;const sa2=E('selectAll');if(sa2)sa2.disabled=false;updateSelection();if (!navigated) restoreFocus();}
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
function setDiagSummary(state, pill, text, next) {
  const box = E('diagSummary'); if (box) box.dataset.state = state;
  const p = E('diagPill'); if (p) p.textContent = pill;
  const t = E('diagSummaryText'); if (t) t.textContent = text;
  const n = E('diagNextStep'); if (n) n.textContent = next || '';
}
let diagRunning = false;
async function checkDiagnostics(forceReconnect = false, deep = false) {
  if (diagRunning) return; // re-entry guard (button stays clickable; a running check owns the panel)
  diagRunning = true;
  setDiagSummary('checking', 'Running check…', 'Checking the helper connection…', '');
  setText('diagnosticConnection', 'Checking helper…');
  try {
    let health;
    try {
      if (forceReconnect) { try { health = await rpc('reconnect'); if (!health || typeof health.version !== 'string') health = await rpc('health'); } catch { health = await rpc('health'); } }
      else health = await rpc('health');
    } catch (error) {
      setText('diagnosticConnection', 'Disconnected');
      const msg = error.message || '';
      if (/forbidden/i.test(msg))
        setDiagSummary('incompatible', 'Incompatible', 'The helper was found, but it only accepts the pinned extension ID — this copy is not registered for it.', 'Load the extension folder setup opened for you (check the Extension ID below), then reload the extension in brave://extensions. Reinstalling from a copy will not fix a wrong-folder load.');
      else if (/not found/i.test(msg))
        setDiagSummary('missing', 'Missing', 'No helper registration was found on this PC.', 'Run the Brave Music Downloader setup to install the helper, then reload the extension.');
      else
        setDiagSummary('unknown', 'Unknown', 'The helper could not be verified right now.', 'Wait a moment and run the checks again; if it persists, reload the extension, then run setup Repair.');
      setText('diagStatus', explainConnection(msg) + retryHint(error));
      return;
    }
    const acceptable = hostAcceptable(health);
    setText('diagnosticConnection', acceptable
      ? 'Connected · v' + health.version + ' · ' + health.transport
      : 'Incompatible helper v' + (health.version || 'unknown') + ' — run setup to update the helper');
    setText('outputPath', health.output);
    const hv = E('helperVersion'); if (hv) hv.textContent = health.version || '—';
    const pr = E('diagProtocol');
    if (pr) pr.textContent = [health.protocol !== undefined ? `Protocol ${health.protocol} negotiated` : '',
      Array.isArray(health.protocols_supported) ? `supported ${health.protocols_supported.join(', ')}` : ''].filter(Boolean).join(' · ') || '—';
    const eid = E('extensionId');
    if (eid) { try { eid.textContent = chrome.runtime.id || '—'; } catch { eid.textContent = '—'; } }
    let report;
    try {
      report = await rpc('diagnostics', deep ? {deep: true} : {});
    } catch (error) {
      if (!acceptable)
        setDiagSummary('incompatible', 'Incompatible', `Helper v${health.version || '?'} is too old for this extension.`, 'Run setup to update the helper (your music, settings and history are kept), then reload the extension.');
      else
        setDiagSummary('unknown', 'Unknown', 'Connected, but diagnostics could not be completed.', 'Run the checks again; if it persists, reload the extension, then run setup Repair.');
      setText('diagStatus', `Diagnostics could not be completed: ${error.message} Connection: ${acceptable ? 'Connected' : 'Incompatible helper'}.`);
      return;
    }
    const root = E('tools'); root.replaceChildren();
    Object.entries(report?.tools || {}).forEach(([name, item]) => {
      const card = document.createElement('div'); card.className = 'tool';
      const title = document.createElement('strong'); title.textContent = (item.installed ? '✓ ' : '✕ ') + name;
      const pillKind = !item.installed ? ['missing', 'Missing']
        : item.hash_matches_install === false ? ['attention', 'Attention required']
        : item.hash_matches_install === null ? ['unknown', 'Unknown']
        : item.source === 'app' ? ['healthy', 'Healthy']
        : ['attention', 'Attention required'];
      const pill = document.createElement('small'); pill.className = 'tool-pill tool-pill-' + pillKind[0]; pill.textContent = pillKind[1];
      const version = document.createElement('small'); version.textContent = item.version || 'Not found';
      const location = document.createElement('small'); location.textContent = item.path || '';
      const owner = document.createElement('small');
      owner.textContent = item.source === 'missing' ? 'missing'
        : (item.source === 'app' ? 'private copy' : 'system copy') + (item.owned ? ' · installed by this app' : ' · not managed by this app');
      card.append(title, pill, version, location, owner);
      if ('hash_matches_install' in item) {
        const integrity = document.createElement('small');
        integrity.textContent = item.hash_matches_install === null ? 'Integrity: not recorded at install'
          : item.hash_matches_install ? 'Integrity: matches installation record'
          : 'Integrity: MISMATCH — file differs from what setup installed; run Repair';
        card.append(integrity);
      }
      root.append(card);
    });
    const store = document.createElement('div'); store.className = 'tool';
    const heading = document.createElement('strong'); heading.textContent = 'Library & cache';
    const line1 = document.createElement('small');
    line1.textContent = 'Queue database: ' + (report.database ? 'schema ' + report.database.schema + ' · ' + report.database.integrity + ' · DB ' + formatBytes(report.database.db_bytes || 0) + ' (WAL ' + formatBytes(report.database.wal_bytes || 0) + ')' : 'unavailable');
    const line2 = document.createElement('small');
    line2.textContent = 'Cache: ' + formatBytes(report.cache_bytes) + ' · Free space: ' + formatBytes(report.free_bytes);
    const line3 = document.createElement('small');
    line3.textContent = 'Helper log: ' + (report.log_file || 'unavailable');
    store.append(heading, line1, line2, line3); root.append(store);
    setText('diagStatus', report.requirements_ok ? 'All required executables detected. Full YouTube support also needs yt-dlp\'s challenge solver and Deno.' : 'Problems: ' + (report.issues || []).join('; ') + '. Run the setup again to repair.');
    if (!acceptable)
      setDiagSummary('incompatible', 'Incompatible', `Helper v${health.version || '?'} is too old for this extension.`, 'Run setup to update the helper (your music, settings and history are kept), then reload the extension.');
    else if (report.requirements_ok)
      setDiagSummary('healthy', 'Healthy', 'Helper connected and all required tools verified.', 'No action needed.');
    else
      setDiagSummary('attention', 'Attention required', 'Some tools are missing or differ from the installation record (see below).', 'Run setup → Repair: it fixes only the marked components and keeps your music, settings and history. Then reload the extension.');
    let updateEnabled = false;
    try { ({checkForUpdates: updateEnabled} = await chrome.storage.local.get('checkForUpdates')); } catch { }
    const toggle = E('checkForUpdates');
    if (toggle) toggle.checked = updateEnabled === true;
    if (updateEnabled) {
      try {
        const update = await rpc('updatecheck', {enabled: true});
        setText('updateStatus', update.state === 'available'
          ? `Update available: v${update.latest}. Download the new setup from ${update.url || 'the BMD GitHub releases page'} and compare its SHA-256 with the release's published SHA256SUMS.txt before running it. Nothing was downloaded automatically.`
          : update.state === 'current' ? 'This release is up to date.'
          : 'Update check unavailable right now (network or GitHub); this does not affect downloads.');
      } catch {
        setText('updateStatus', 'Update check unavailable right now (network or GitHub); this does not affect downloads.');
      }
    } else setText('updateStatus', '');
  } catch (error) {
    setText('diagnosticConnection', 'Disconnected');
    setDiagSummary('unknown', 'Unknown', 'The helper could not be verified right now.', 'Wait a moment and run the checks again; if it persists, reload the extension, then run setup Repair.');
    setText('diagStatus', explainConnection(error.message) + retryHint(error));
  } finally {
    diagRunning = false;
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
  let settingsLoadFailed = false;
  try { await chrome.storage.local.get(['format']); } catch { settingsLoadFailed = true; }
  const saved = await bindSettings({
    onSaved: (name) => {
      if (name === 'format') showProfile(E('format').value);
      const ssEl = E('settingsStatus'); if (ssEl) ssEl.className = 'status ok';
      setText('settingsStatus', name === 'format' ? 'Output format saved.' : 'Preferences saved.');
    },
    onChanged: () => showProfile(E('format').value),
    onError: (error) => { E('settingsStatus').classList.add('err'); setText('settingsStatus', 'The setting was not saved: ' + error.message); },
  });
  showProfile(E('format').value);
  bindAdvancedToggle(saved);
  if (settingsLoadFailed) {
    const ss = E('settingsStatus');
    if (ss) { ss.className = 'status err'; ss.textContent = 'Saved settings could not be loaded — showing defaults. Changes may overwrite saved preferences.'; }
  }
  document.querySelectorAll('.nav').forEach(button=>button.addEventListener('click',()=>page(button.dataset.page)));
  dlTab('queue');
  const dlTabsKey = (event) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
    const next = event.currentTarget.id === 'dlTabQueueBtn' ? 'import' : 'queue';
    dlTab(next); E(next === 'queue' ? 'dlTabQueueBtn' : 'dlTabImportBtn')?.focus?.();
  };
  E('dlTabQueueBtn')?.addEventListener('click',()=>dlTab('queue'));
  E('dlTabImportBtn')?.addEventListener('click',()=>dlTab('import'));
  E('dlTabQueueBtn')?.addEventListener('keydown',dlTabsKey);
  E('dlTabImportBtn')?.addEventListener('keydown',dlTabsKey);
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
  wirePlayer();
  // BMD 3.0 library + bulk actions (guarded: older cached pages without these ids must not brick init).
  const on = (id, event, fn) => { const el = E(id); if (el) el.addEventListener(event, fn); };
  on('libSearchBtn', 'click', () => refreshLibrary(true));
  let libSearchTimer = null;
  on('libSearch', 'input', () => {
    clearTimeout(libSearchTimer);
    libSearchTimer = setTimeout(() => refreshLibrary(true), 300);
  });
  on('libRefresh', 'click', () => { refreshLibrary(true); refreshLibStats(); });
  on('libMore', 'click', () => refreshLibrary(false));
  on('libSearch', 'keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); refreshLibrary(true); } });
  on('libFormat', 'change', () => refreshLibrary(true));
  on('libArtist', 'change', () => refreshLibrary(true));
  on('libSort', 'change', () => refreshLibrary(true));
  for (const [n, btn] of DTABS) {
    E(btn)?.addEventListener('click', () => dtab(n));
    E(btn)?.addEventListener('keydown', (event) => {
      if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
      const idx = DTABS.findIndex(([, b]) => b === btn);
      const next = DTABS[(idx + (event.key === 'ArrowRight' ? 1 : DTABS.length - 1)) % DTABS.length];
      dtab(next[0]); E(next[1])?.focus?.();
    });
  }
  dtab('overview');
  on('dirtyDiscard', 'click', () => {
    const bar = E('dirtyBar'); if (bar) bar.hidden = true;
    const pending = pendingTrack; pendingTrack = null;
    if (pending) selectTrack(pending, true);
    else { const d = E('libDetail'); if (d) d.hidden = true; E('libSearch')?.focus?.(); }
  });
  on('dirtyKeep', 'click', () => {
    const bar = E('dirtyBar'); if (bar) bar.hidden = true;
    pendingTrack = null;
    E('mdTitle')?.focus?.();
  });
  on('libCloseDetail', 'click', () => {
    if (libSelected && Object.keys(collectChangedFields(libSelected)).length) {
      pendingTrack = null;
      const bar = E('dirtyBar'); if (bar) bar.hidden = false;
      return;
    }
    const d = E('libDetail'); if (d) d.hidden = true; E('libSearch')?.focus?.();
  });
  E('detailTabMetadata')?.addEventListener('input', (event) => {
    const t = event.target;
    if (t?.id?.startsWith('md')) t.removeAttribute?.('aria-invalid');
    if (t?.id === 'mdArtUrl') {
      const prev = E('mdArtPreview'); const u = t.value.trim();
      if (prev) { if (/^https:\/\//i.test(u)) { prev.src = u; prev.hidden = false; } else prev.hidden = true; }
    }
    updateRnPreview();
    if (libSelected && !E('mdApply')?.disabled) {
      const dirty = Object.keys(collectChangedFields(libSelected)).length > 0;
      const st = E('mdStatus');
      if (st) {
        if (dirty) { st.textContent = 'Unsaved changes — Save tags to apply.'; st.className = 'status warn'; }
        else if (st.classList.contains('warn')) { st.textContent = ''; st.className = 'status'; }
      }
    }
  });
  on('libAddToPlaylist', 'click', async () => {
    if (!libSelected) return;
    const pid = E('libPlaylistSelect')?.value;
    if (!pid) { setText('libDetailStatus', 'Create a playlist first.'); return; }
    try { await rpc('playlists.add', {id: pid, track_id: libSelected.id}); setText('libDetailStatus', 'Added to playlist.'); await refreshPlaylists(); }
    catch (error) { setText('libDetailStatus', error.message); }
  });
  let removeArmedAt = 0;
  on('libRemove', 'click', async () => {
    if (!libSelected) return;
    const button = E('libRemove'), now = Date.now();
    if (!(now - removeArmedAt < 4000 && button.textContent === 'Confirm remove?')) {
      removeArmedAt = now; button.textContent = 'Confirm remove?'; button.classList.add('arm');
      setTimeout(() => { if (Date.now() - removeArmedAt >= 4000) { button.textContent = 'Remove from library'; button.classList.remove('arm'); } }, 4000);
      setText('libDetailStatus', 'Removes the library entry only — the audio file stays on disk.');
      return;
    }
    removeArmedAt = 0; button.textContent = 'Remove from library'; button.classList.remove('arm');
    try {
      await rpc('library.remove', {id: libSelected.id});
      libSelected = null;
      const d = E('libDetail'); if (d) d.hidden = true;
      E('libSearch')?.focus?.();
      await refreshLibrary(true); await refreshLibStats();
      setText('libStatus', 'Removed from library. The audio file was not deleted.');
    } catch (error) { setText('libDetailStatus', error.message); }
  });
  on('plCreate', 'click', async () => {
    const name = E('plName')?.value.trim();
    if (!name) { setText('plStatus', 'Give the playlist a name first.'); return; }
    try { await rpc('playlists.create', {name}); E('plName').value = ''; await refreshPlaylists(); }
    catch (error) { setText('plStatus', error.message); }
  });
  on('libCheck', 'click', runLibChecks);
  on('libAnalyse', 'click', async () => {
    if (!libSelected) return;
    setText('libIntelStatus', 'Analysing…');
    try {
      const report = await rpc('intelligence.analyse', {id: libSelected.id});
      renderIntel(report, libSelected);
      setText('libIntelStatus', report.cached ? 'Already analysed (unchanged file).' : 'Analysis complete.');
      await refreshLibrary(true);
      if (libSelected) await selectTrack(libSelected).catch(() => {});
    } catch (error) { setText('libIntelStatus', error.message); }
  });
  on('mdApply', 'click', async () => {
    if (!libSelected) return;
    const bpmRaw = E('mdBpm')?.value.trim() ?? '';
    if (bpmRaw !== '' && (!Number.isFinite(Number(bpmRaw)) || Number(bpmRaw) < 30 || Number(bpmRaw) > 300))
      return mdFieldError('BPM must be between 30 and 300 (or empty to clear).', 'mdBpm');
    const yearRaw = E('mdYear')?.value.trim() ?? '';
    if (yearRaw !== '' && (!Number.isFinite(Number(yearRaw)) || Number(yearRaw) < 1000 || Number(yearRaw) > 2999))
      return mdFieldError('Year must be between 1000 and 2999 (or empty to clear).', 'mdYear');
    const keyRaw = E('mdKey')?.value.trim() ?? '';
    if (keyRaw !== '' && !/^[A-G](#|b)?m?$/.test(keyRaw))
      return mdFieldError('Key must look like Am, C or F#m (or empty to clear).', 'mdKey');
    const fields = collectChangedFields(libSelected);
    if (!Object.keys(fields).length) { setMdStatus('No changes to save.'); return; }
    const applyButton = E('mdApply'); if (applyButton) applyButton.disabled = true;
    try {
      const {job} = await rpc('metadata.update', {id: libSelected.id, fields});
      if (!job) { setMdStatus('Library tags updated.', 'ok'); await refreshLibrary(true); return; }
      setMdStatus('Saving tags…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
      setMdStatus('Tags saved.', 'ok');
    } catch (error) { setMdStatus(error.message, 'err'); }
    finally { if (applyButton) applyButton.disabled = false; }
  });
  on('mdUndo', 'click', async () => {
    if (!libSelected) return;
    try {
      const {job} = await rpc('metadata.undo', {id: libSelected.id});
      setMdStatus('Undoing…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
      setMdStatus('Change undone.', 'ok');
    } catch (error) { setMdStatus(error.message, 'err'); }
  });
  const artworkAction = async (artwork) => {
    if (!libSelected) return;
    try {
      const {job} = await rpc('metadata.artwork', {id: libSelected.id, artwork});
      setMdStatus('Updating artwork…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      const freshA = libTracks.find((t) => t.id === libSelected.id);
      if (freshA && !Object.keys(collectChangedFields(libSelected)).length) await selectTrack(freshA, true);
      setMdStatus('Artwork updated.', 'ok');
    } catch (error) { setMdStatus(error.message, 'err'); }
  };
  on('mdArtRemove', 'click', (event) => { if (!armButton(event.currentTarget || event.target)) artworkAction({action: 'remove'}); });
  on('mdArtMb', 'click', () => artworkAction({action: 'musicbrainz'}));
  on('mdArtUrlBtn', 'click', () => artworkAction({action: 'url', url: E('mdArtUrl')?.value.trim() || ''}));
  on('fnParse', 'click', async (event) => {
    if (libSelected && Object.keys(collectChangedFields(libSelected)).length
        && armButton(event.currentTarget || event.target, 'Confirm replace edits?')) return;
    try {
      const {fields} = await rpc('metadata.parse_filename', {filename: E('fnName')?.value || '', pattern: E('fnPattern')?.value || ''});
      for (const [id, key] of MD_FIELDS) {
        const el = E(id);
        if (el && fields[key] !== undefined) el.value = String(fields[key]);
      }
      setText('fnStatus', 'Parsed into the fields above — review, then Save tags.');
    } catch (error) { setText('fnStatus', error.message); }
  });
  on('rnApply', 'click', async (event) => {
    if (!libSelected) return;
    if (armButton(event.currentTarget || event.target, 'Confirm rename?')) return;
    try {
      const {job} = await rpc('tracks.rename', {id: libSelected.id, template: E('rnTemplate')?.value || ''});
      setText('fnStatus', 'Renaming…');
      await pollJob(job.id, 'fnStatus');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
      setText('fnStatus', 'File renamed.');
    } catch (error) { setText('fnStatus', error.message); }
  });
  on('batchApply', 'click', async () => {
    const fields = {};
    const artist = E('batchArtist')?.value.trim(), album = E('batchAlbum')?.value.trim();
    if (artist) fields.artist = artist;
    if (album) fields.album = album;
    if (!libChecked.size || !Object.keys(fields).length) { setText('batchCount', 'Select tracks and enter a value first.'); return; }
    try {
      const result = await rpc('metadata.batch', {ids: [...libChecked], fields});
      lastBatchId = result.batch_id || null;
      setText('batchCount', `${libChecked.size} selected · batch queued (${result.jobs?.length || 0} jobs)`);
      await refresh();
    } catch (error) { setText('batchCount', error.message); }
  });
  on('batchUndo', 'click', async () => {
    if (!lastBatchId) { setText('batchCount', 'No batch to undo in this session.'); return; }
    try {
      const result = await rpc('metadata.undo_batch', {batch_id: lastBatchId});
      setText('batchCount', `Undo queued (${result.jobs?.length || 0} jobs).`);
      lastBatchId = null;
      await refresh();
    } catch (error) { setText('batchCount', error.message); }
  });
  const AU_OP_HELP = {
    normalize: 'Normalize loudness to −16 LUFS (EBU R128, two-pass). The original is backed up first.',
    limit: 'True-peak limiting only — loudness is unchanged. The original is backed up first.',
    trim: 'Trim leading/trailing silence, per the checkboxes. The original is backed up first.',
    cleanup: 'Experimental cleanup operation. The original is backed up first.'};
  function auOpUi() {
    const op = E('auOp')?.value || 'normalize';
    const tp = E('auTp'); if (tp) tp.disabled = op !== 'limit';
    const lead = E('auTrimLead'), trail = E('auTrimTrail');
    if (lead) lead.disabled = op !== 'trim';
    if (trail) trail.disabled = op !== 'trim';
    const h = E('auOpHelp'); if (h) h.textContent = AU_OP_HELP[op] || '';
  }
  E('auOp')?.addEventListener('change', auOpUi);
  auOpUi();
  const audioJob = async (method, params, statusId, button) => {
    if (!libSelected) return;
    if (button) { button.disabled = true; button.setAttribute('aria-busy', 'true'); }
    try {
      const {job} = await rpc(method, {id: libSelected.id, ...params});
      setText(statusId, 'Working…');
      const done = await pollJob(job.id, statusId);
      renderCompare(done.result);
      setText(statusId, done.message || 'Done.');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
    } catch (error) { setText(statusId, error.message); }
    finally { if (button) { button.disabled = false; button.removeAttribute('aria-busy'); } }
  };
  on('auApplyProcess', 'click', (event) => {
    const op = E('auOp')?.value || 'normalize';
    const params = {};
    if (op === 'limit') params.true_peak_dbtp = Number(E('auTp')?.value || -1.5);
    if (op === 'trim') { params.leading = !!E('auTrimLead')?.checked; params.trailing = !!E('auTrimTrail')?.checked; }
    audioJob('audio.process', {op, params}, 'auStatus', event.currentTarget || event.target);
  });
  on('auConvert', 'click', (event) => {
    const format = E('auFormat')?.value || 'mp3';
    const params = {format};
    if (format === 'mp3') params.bitrate_kbps = Number(E('auBitrate')?.value || 320);
    audioJob('audio.convert', params, 'auStatus', event.currentTarget || event.target);
  });
  on('auRestore', 'click', (event) => { if (!armButton(event.currentTarget || event.target, 'Confirm restore?')) audioJob('audio.restore_backup', {}, 'auStatus', event.currentTarget || event.target); });
  on('anRefresh', 'click', refreshAnalytics);
  on('anDays', 'change', refreshAnalytics);
  E('asProvider')?.addEventListener('change', () => { E('asEndpoint')?.removeAttribute('aria-invalid'); refreshAssistantControls(); });
  E('asEndpoint')?.addEventListener('input', () => E('asEndpoint')?.removeAttribute('aria-invalid'));
  on('asSave', 'click', async () => {
    const endpointRaw = E('asEndpoint')?.value.trim() || '';
    if (endpointRaw) {
      if (!providerEndpointOk(endpointRaw)) {
        E('asEndpoint')?.setAttribute('aria-invalid', 'true');
        setAsStatus('Endpoint must be an https URL (http is loopback-only).', 'err');
        return;
      }
    }
    try {
      const params = {enabled: !!E('asEnabled')?.checked, provider: E('asProvider')?.value || 'none',
        endpoint: endpointRaw, model: E('asModel')?.value.trim() || ''};
      const key = E('asKey')?.value || '';
      if (key) params.api_key = key;
      const status = await rpc('assistant.configure', params);
      const keyEl = E('asKey'); if (keyEl) keyEl.value = '';
      setText('asKeyState', status.key_set ? 'API key saved on this computer' : 'No API key saved');
      refreshAssistantControls();
      if (status.enabled && status.provider === 'openai-compatible' && !status.key_set && !key)
        setAsStatus(`Assistant enabled (${status.provider}). No API key saved — chat requests will fail until you add one.`, 'warn');
      else
        setAsStatus(status.enabled ? `Assistant enabled (${status.provider}).` : 'Assistant is off.', status.enabled ? 'ok' : '');
    } catch (error) { setAsStatus(error.message, 'err'); }
  });
  on('asSend', 'click', sendAssistant);
  on('asInput', 'keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); sendAssistant(); } });
  on('asNewConv', 'click', () => { asMessages = []; asConversationId = null; asShowHint(); });
  on('asDeleteConv', 'click', async (event) => {
    if (armButton(event.currentTarget || event.target, 'Confirm delete?')) return;
    const id = asConversationId || E('asConvSelect')?.value;
    if (!id) { setText('asChatStatus', 'No conversation to delete.'); return; }
    try {
      await rpc('assistant.delete_conversation', {id});
      asMessages = []; asConversationId = null;
      asShowHint();
      await refreshAssistant();
      setText('asChatStatus', 'Conversation deleted.');
    } catch (error) { setText('asChatStatus', error.message); }
  });
  on('libSuggest', 'click', async () => {
    if (!libSelected) return;
    try {
      const result = await rpc('assistant.suggest', {id: libSelected.id});
      const box = E('djResults'); box.replaceChildren();
      for (const action of (result.suggestions || [])) {
        const row = document.createElement('div'); row.className = 'plrow';
        const label = document.createElement('span'); label.textContent = action.label;
        const apply = document.createElement('button'); apply.className = 'subtle inline'; apply.textContent = 'Apply (confirm)';
        apply.addEventListener('click', async () => { apply.disabled = true; const ok = await applyAction(action); if (!ok) apply.disabled = false; else apply.textContent = 'Applied ✓'; });
        const dismiss = document.createElement('button'); dismiss.className = 'subtle inline'; dismiss.textContent = 'Dismiss';
        dismiss.addEventListener('click', () => row.remove());
        row.append(label, apply, dismiss);
        box.append(row);
      }
      if (!result.suggestions?.length) hint(box, 'No suggestions for this track.');
      setText('djStatus', 'Local suggestions (no AI provider involved).');
    } catch (error) { setText('djStatus', error.message); }
  });
  on('asConvSelect', 'change', async () => {
    const id = E('asConvSelect')?.value;
    if (!id) return;
    try {
      const conv = await rpc('assistant.conversation', {id});
      asConversationId = id;
      asMessages = (conv.messages || []).map((m) => ({role: m.role, content: m.content}));
      const th = E('asThread'); if (th) th.replaceChildren();
      for (const m of asMessages) asAppend(m.role, m.content);
    } catch (error) { setText('asChatStatus', error.message); }
  });
  on('djRecommendBtn', 'click', runDjRecommend);
  on('djPlaylistBtn', 'click', runDjPlaylist);
  on('goDiagnostics2', 'click', () => page('diagnostics'));
  on('cancelQueued', 'click', (event) => { if (armButton(event.currentTarget || event.target, 'Confirm cancel?')) return; bulkJobAction('cancel', ['queued'], 'queued'); });
  on('retryLoaded', 'click', () => bulkJobAction('retry', ['error', 'canceled'], 'failed'));
  await refresh();
  try {
    const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
    // Prefill only from a tab whose URL is a video or a playlist. The YouTube host permissions
    // expose the URL of YouTube tabs; any other tab reports none.
    const tabUrl = tab?.url || '';
    if (videoUrl(tabUrl)) E('singleUrl').value = tabUrl;
    if (playlistUrl(tabUrl)) E('playlistUrl').value = tabUrl;
  } catch { /* The active tab could not be read: nothing to prefill. */ }
  createPoller(refresh,2200,document);
}
// The version shown is the installed package's own, read from the manifest. A literal in the
// page went stale in every release before this one (it still said v2.0 at 2.3).
setText('appVersion','v'+chrome.runtime.getManifest().version);
init().catch(error=>setText('connection',error.message));
