'use strict';
// The options page: queue, playlist import, settings and diagnostics. It never talks to the native
// helper itself: common.js sends every request through the service worker's BMD_RPC bridge.
const E = id => document.getElementById(id);
const pageNames = {overview:'Overview',downloads:'Download queue',library:'Music library',analytics:'Analytics',assistant:'AI assistant',import:'Playlist import',settings:'Audio settings',diagnostics:'Diagnostics'};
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
        const gd = E('goDiagnostics2'); if (gd) gd.hidden = true;
        E('signal').classList.add('online');
        setText('connection','Connected');
        const overviewStatus = E('overviewStatus'); if (overviewStatus) overviewStatus.textContent = '';
        renderJobs();
      } catch (error) {
        if (generation !== pagingGeneration) continue;
        connectionDown = true;
        const gd2 = E('goDiagnostics2'); if (gd2) gd2.hidden = false;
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
    const main = document.createElement('span');
    const title = document.createElement('strong'); title.textContent = track.title || 'Unknown title';
    const sub = document.createElement('small'); sub.className = 'jobmeta';
    sub.textContent = [track.artist || 'Unknown artist', track.album || '', track.format?.toUpperCase() || '',
      fmtDuration(track.duration_sec), track.bpm ? `${track.bpm} BPM` : '', track.camelot || track.key_sig || '',
      track.file_present === false ? 'File missing' : '']
      .filter(Boolean).join(' · ');
    main.append(title, sub);
    row.append(main);
    row.addEventListener('click', () => selectTrack(track));
    wrap.append(check, row);
    box.append(wrap);
  }
  const more = E('libMore'); if (more) more.hidden = !libCursor;
}
async function refreshLibrary(reset = false) {
  if (!E('libList')) return;
  if (reset) { libCursor = null; }
  try {
    if (reset) setText('libStatus', 'Searching…');
    const data = await rpc('library.search', libParams(reset ? null : libCursor));
    const tracks = Array.isArray(data?.tracks) ? data.tracks : [];
    libTracks = reset ? tracks : libTracks.concat(tracks);
    libCursor = data?.next_cursor || null;
    renderLibrary();
    setText('libStatus', libTracks.length ? '' : 'No tracks in the library yet — download something first.');
  } catch (error) { setText('libStatus', error.message); }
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
async function selectTrack(track) {
  libSelected = track;
  renderLibrary();
  const detail = E('libDetail'); if (!detail) return;
  try {
    const full = await rpc('library.get', {id: track.id});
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
    fillStudioFields(full);
    E('libDetailTitle')?.focus?.();
    try {
      const validation = await rpc('metadata.validate', {id: full.id});
      setText('mdIssues', validation?.issues?.length ? 'Metadata issues: ' + validation.issues.join('; ') : 'Metadata looks complete.');
    } catch { setText('mdIssues', ''); }
    try { renderIntel(await rpc('intelligence.report', {id: full.id})); }
    catch { renderIntel(null); }
    renderLibrary();
  } catch (error) { setText('libDetailStatus', error.message); }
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
function renderIntel(report) {
  const body = E('libIntelBody');
  if (!body) return;
  body.replaceChildren();
  if (!report) {
    const p = document.createElement('p');
    p.textContent = 'Not analysed yet — run deep analysis for loudness, clipping, spectral and fingerprint measurements.';
    body.append(p);
    return;
  }
  const pct = (v) => v == null ? null : `${(Number(v) * 100).toFixed(1)}%`;
  const bands = [[63,125],[125,250],[250,500],[500,1000],[1000,2000],[2000,4000],[4000,8000],[8000,10000],[10000,11025]];
  const fields = [
    ['Loudness', report.loudness_lufs != null ? `${Number(report.loudness_lufs).toFixed(1)} LUFS (BS.1770)` : null],
    ['True peak', report.true_peak_dbtp != null ? `${Number(report.true_peak_dbtp).toFixed(1)} dBTP` : null],
    ['Clipping', report.clipping?.classification],
    ['Dynamic range', report.dynamic_range_db != null ? `${report.dynamic_range_db} dB` : null],
    ['Silence', pct(report.silence?.silence_ratio)],
    ['Leading silence', report.silence?.leading_silence_sec != null ? `${report.silence.leading_silence_sec}s` : null],
    ['Spectral centroid', report.spectral?.centroid_hz != null ? `${report.spectral.centroid_hz} Hz (22.05 kHz band approx.)` : null],
    ['Spectral rolloff 85%', report.spectral?.rolloff_hz != null ? `${report.spectral.rolloff_hz} Hz` : null],
    ['HF energy >8 kHz', pct(report.spectral?.hf_energy_ratio)],
    ['Frequency bands', Array.isArray(report.spectral?.band_energies)
      ? report.spectral.band_energies.map((v, i) => `${bands[i][0]}–${bands[i][1]} Hz ${pct(v)}`).join(' · ') : null],
    ['Source', report.source?.codec ? `${report.source.codec}${report.source.bit_rate_kbps ? ` · ${report.source.bit_rate_kbps} kbps measured` : ''}` : null],
    ['Fingerprint blocks', report.fingerprint?.blocks?.length ?? null],
    ['Analysis', report.algo_version ? `${report.algo_version} · ${report.bpm_key_algo || ''}` : null],
    ['Notes', Array.isArray(report.indicators) && report.indicators.length ? report.indicators.join('; ') : null],
    ['Section errors', Object.entries(report).filter(([k]) => k.endsWith('_error'))
      .map(([k, v]) => `${k.replace(/_error$/, '')}: ${v}`).join('; ') || null],
  ];
  for (const [label, value] of fields) {
    if (value === null || value === undefined || value === '') continue;
    const dt = document.createElement('div'); dt.textContent = label;
    const dd = document.createElement('strong'); dd.textContent = String(value);
    body.append(dt, dd);
  }
  if (!body.children.length) {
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
  let done = 0;
  try {
    for (const job of targets) { await rpc(method, {id: job.id}); done++; }
    setText('queueStatus', `${done} job(s) ${method === 'cancel' ? 'canceled' : 'returned to the queue'}.`);
  } catch (error) { setText('queueStatus', error.message); }
  finally { mutationInFlight = false; await refresh(); }
}
// ---- BMD 3.0 analytics + assistant + DJ (Prompt 9) -------------------------
function barRows(el, items, suffix = '') {
  if (!el) return;
  el.replaceChildren();
  const max = Math.max(1, ...items.map((i) => Number(i.value) || 0));
  for (const item of items) {
    const row = document.createElement('div'); row.className = 'barrow';
    const label = document.createElement('span'); label.className = 'barbar-label'; label.textContent = item.label;
    const bar = document.createElement('div'); bar.className = 'barbar';
    bar.style.width = `${Math.max(2, Math.round(((Number(item.value) || 0) / max) * 100))}%`;
    const val = document.createElement('span'); val.textContent = `${item.value}${suffix}`;
    row.append(label, bar, val);
    el.append(row);
  }
  if (!items.length) { const p = document.createElement('p'); p.textContent = 'No data yet.'; el.append(p); }
}
async function refreshAnalytics() {
  if (!E('anCards')) return;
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
    const lastDays = [...byDay.entries()].slice(-14).map(([day, count]) => ({label: day, value: count}));
    barRows(E('anDownloads'), lastDays);
    setText('anStatus', '');
  } catch (error) { setText('anStatus', error.message); }
}
let asMessages = [], asConversationId = null;
function asAppend(role, text, actions) {
  const thread = E('asThread'); if (!thread) return;
  const box = document.createElement('div'); box.className = 'chatmsg ' + role;
  const p = document.createElement('p'); p.textContent = text; box.append(p);
  for (const action of (actions || [])) {
    const card = document.createElement('div'); card.className = 'actioncard';
    const label = document.createElement('strong'); label.textContent = action.label || action.type;
    const detail = document.createElement('small');
    detail.textContent = ' ' + JSON.stringify(action.params || {}).slice(0, 160);
    const apply = document.createElement('button'); apply.className = 'subtle'; apply.textContent = 'Apply (confirm)';
    apply.addEventListener('click', async () => {
      apply.disabled = true;
      const applied = await applyAction(action);
      if (applied) { apply.textContent = 'Applied ✓'; }
      else { apply.disabled = false; apply.textContent = 'Apply (confirm)'; }
    });
    card.append(label, detail, apply);
    box.append(card);
  }
  thread.append(box);
}
async function applyAction(action) {
  try {
    if (action.type === 'enqueue_track') {
      const result = await rpc('enqueue', {...enqueueOptions(), url: action.params.url, title: 'Suggested track'});
      setText('asChatStatus', enqueueSummary(enqueueCounts(result)));
      await refresh();
    } else if (action.type === 'retag_suggest') {
      await rpc('metadata.update', {id: action.params.track_id, fields: action.params.fields || {}});
      setText('asChatStatus', 'Tag suggestion queued — watch the Download queue.');
      await refresh();
    } else if (action.type === 'reanalyse') {
      await rpc('intelligence.analyse', {id: action.params.track_id});
      setText('asChatStatus', 'Analysis complete.');
      await refreshLibrary(true);
    } else if (action.type === 'open_library_search') {
      page('library');
      const searchEl = E('libSearch'); if (searchEl) searchEl.value = action.params.q || '';
      await refreshLibrary(true);
    } else {
      setText('asChatStatus', 'Unknown suggested action; nothing was applied.');
      return false;
    }
    return true;
  } catch (error) { setText('asChatStatus', error.message); return false; }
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
    setText('asStatus', status.enabled ? `Assistant enabled (${status.provider}).` : 'Assistant is off — core BMD features work without it.');
  } catch (error) { setText('asStatus', error.message); }
}
async function sendAssistant() {
  const input = E('asInput');
  const text = input?.value.trim();
  if (!text) return;
  input.value = '';
  asMessages.push({role: 'user', content: text});
  asAppend('user', text);
  setText('asChatStatus', 'Thinking…');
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
    setText('asChatStatus', result.dropped_actions ? `${result.dropped_actions} invalid suggestion(s) were discarded.` : '');
  } catch (error) {
    asMessages.pop();
    setText('asChatStatus', error.message);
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
      const row = document.createElement('div'); row.className = 'plrow';
      const label = document.createElement('span');
      label.textContent = `${rec.track.title || 'Unknown'} — ${rec.track.artist || ''} · score ${rec.score} · ${(rec.explanation || []).join('; ')}`;
      const play = document.createElement('button'); play.className = 'subtle'; play.textContent = '▶ Play queue';
      play.addEventListener('click', async () => {
        if (!player) return;
        try { await player.play(rec.track, recs.map((r) => r.track), i, 'DJ recommendations'); }
        catch (error) { setText('djStatus', error.message); }
      });
      row.append(label, play);
      box.append(row);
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
    (data.tracks || []).forEach((track) => {
      const row = document.createElement('div'); row.className = 'plrow';
      const tr = (data.transitions || []).find((t) => t.to_id === track.id);
      const label = document.createElement('span');
      label.textContent = `${track.title || 'Unknown'} — ${track.artist || ''}` +
        (tr ? ` · transition ${tr.score}: ${(tr.explanation || []).join('; ')}` : ' · seed');
      row.append(label);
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
  if (!state.track_id) return;
  setText('pbTitle', state.title || 'Unknown title');
  setText('pbArtist', state.artist || '');
  setText('pbContext', state.context_label || '');
  setText('pbToggle', state.playing ? '❚❚' : '▶');
  E('pbToggle')?.setAttribute('aria-label', state.playing ? 'Pause' : 'Play');
  const duration = state.queue?.[state.index]?.duration_sec || 0;
  setText('pbTime', `${fmtClock(state.position)} / ${fmtClock(duration)}`);
  const seekEl = E('pbSeek');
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
    onError: (error) => setText('libStatus', error.message),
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
  on('libCloseDetail', 'click', () => { const d = E('libDetail'); if (d) d.hidden = true; E('libSearch')?.focus?.(); });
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
      renderIntel(report);
      setText('libIntelStatus', report.cached ? 'Already analysed (unchanged file).' : 'Analysis complete.');
      await refreshLibrary(true);
      if (libSelected) await selectTrack(libSelected).catch(() => {});
    } catch (error) { setText('libIntelStatus', error.message); }
  });
  on('mdApply', 'click', async () => {
    if (!libSelected) return;
    const fields = collectChangedFields(libSelected);
    if (!Object.keys(fields).length) { setText('mdStatus', 'No changes to save.'); return; }
    const applyButton = E('mdApply'); if (applyButton) applyButton.disabled = true;
    try {
      const {job} = await rpc('metadata.update', {id: libSelected.id, fields});
      if (!job) { setText('mdStatus', 'Library tags updated.'); await refreshLibrary(true); return; }
      setText('mdStatus', 'Saving tags…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
      setText('mdStatus', 'Tags saved.');
    } catch (error) { setText('mdStatus', error.message); }
    finally { if (applyButton) applyButton.disabled = false; }
  });
  on('mdUndo', 'click', async () => {
    if (!libSelected) return;
    try {
      const {job} = await rpc('metadata.undo', {id: libSelected.id});
      setText('mdStatus', 'Undoing…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      const fresh = libTracks.find((t) => t.id === libSelected.id);
      if (fresh) await selectTrack(fresh);
      setText('mdStatus', 'Change undone.');
    } catch (error) { setText('mdStatus', error.message); }
  });
  const artworkAction = async (artwork) => {
    if (!libSelected) return;
    try {
      const {job} = await rpc('metadata.artwork', {id: libSelected.id, artwork});
      setText('mdStatus', 'Updating artwork…');
      await pollJob(job.id, 'mdStatus');
      await refreshLibrary(true);
      setText('mdStatus', 'Artwork updated.');
    } catch (error) { setText('mdStatus', error.message); }
  };
  on('mdArtRemove', 'click', (event) => { if (!armButton(event.currentTarget || event.target)) artworkAction({action: 'remove'}); });
  on('mdArtMb', 'click', () => artworkAction({action: 'musicbrainz'}));
  on('mdArtUrlBtn', 'click', () => artworkAction({action: 'url', url: E('mdArtUrl')?.value.trim() || ''}));
  on('fnParse', 'click', async () => {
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
  const audioJob = async (method, params, statusId, button) => {
    if (!libSelected) return;
    if (button) button.disabled = true;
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
    finally { if (button) button.disabled = false; }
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
  on('asSave', 'click', async () => {
    try {
      const params = {enabled: !!E('asEnabled')?.checked, provider: E('asProvider')?.value || 'none',
        endpoint: E('asEndpoint')?.value.trim() || '', model: E('asModel')?.value.trim() || ''};
      const key = E('asKey')?.value || '';
      if (key) params.api_key = key;
      const status = await rpc('assistant.configure', params);
      const keyEl = E('asKey'); if (keyEl) keyEl.value = '';
      setText('asKeyState', status.key_set ? 'API key saved on this computer' : 'No API key saved');
      setText('asStatus', status.enabled ? `Assistant enabled (${status.provider}).` : 'Assistant is off.');
    } catch (error) { setText('asStatus', error.message); }
  });
  on('asSend', 'click', sendAssistant);
  on('asInput', 'keydown', (event) => { if (event.key === 'Enter') { event.preventDefault(); sendAssistant(); } });
  on('asNewConv', 'click', () => { asMessages = []; asConversationId = null; const th = E('asThread'); if (th) th.replaceChildren(); });
  on('asDeleteConv', 'click', async (event) => {
    if (armButton(event.currentTarget || event.target, 'Confirm delete?')) return;
    const id = asConversationId || E('asConvSelect')?.value;
    if (!id) { setText('asChatStatus', 'No conversation to delete.'); return; }
    try {
      await rpc('assistant.delete_conversation', {id});
      asMessages = []; asConversationId = null;
      const th = E('asThread'); if (th) th.replaceChildren();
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
        const apply = document.createElement('button'); apply.className = 'subtle'; apply.textContent = 'Apply (confirm)';
        apply.addEventListener('click', () => applyAction(action));
        row.append(label, apply);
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
  on('cancelQueued', 'click', () => bulkJobAction('cancel', ['queued'], 'queued'));
  on('retryLoaded', 'click', () => bulkJobAction('retry', ['error', 'canceled'], 'failed'));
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
