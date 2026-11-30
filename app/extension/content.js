'use strict';
// Runs in the isolated content-script world. No local-helper tokens or API keys.
(() => {
  const ID = 'brave-music-download-wav';
  const valid = () => {
    try {
      const u = new URL(location.href);
      return (u.pathname === '/watch' && /^[a-zA-Z0-9_-]{11}$/.test(u.searchParams.get('v') || '')) ||
        /^\/shorts\/[a-zA-Z0-9_-]{11}\/?$/.test(u.pathname);
    } catch { return false; }
  };
  const DEFAULT_TITLE = 'Add this track to your Brave Music download queue';
  let previousUrl = '';
  let buttonUrl = '';
  let timer = null;
  function host() {
    if (location.hostname === 'music.youtube.com')
      return document.querySelector('ytmusic-player-bar .right-controls') || document.querySelector('ytmusic-player-bar');
    return document.querySelector('ytd-watch-metadata #top-level-buttons-computed') ||
      document.querySelector('ytd-watch-metadata #actions') ||
      document.querySelector('ytd-watch-flexy #top-level-buttons-computed');
  }
  function resetButton(btn) {
    btn.disabled = false;
    btn.textContent = '↓ Save';
    btn.title = DEFAULT_TITLE;
  }
  function refresh() {
    timer = null;
    previousUrl = location.href;
    const old = document.getElementById(ID);
    if (!valid()) { if (old) old.remove(); buttonUrl = ''; return; }
    const target = host();
    if (!target) { if (old) old.remove(); buttonUrl = ''; return; }
    if (old && (old.parentElement || old.parentNode) !== target) { old.remove(); buttonUrl = ''; }
    const existing = document.getElementById(ID);
    if (existing) {
      if (buttonUrl !== location.href) { resetButton(existing); buttonUrl = location.href; }
      return;
    }
    const button = document.createElement('button');
    button.id = ID;
    button.type = 'button';
    button.textContent = '↓ Save';
    button.title = DEFAULT_TITLE;
    button.setAttribute('aria-label','Queue track for download');
    buttonUrl = location.href;
    button.addEventListener('click', async (event) => {
      event.preventDefault(); event.stopPropagation();
      if (!valid()) return;
      const clickUrl = location.href;
      button.disabled = true;
      button.textContent = 'Queuing…';
      try {
        const response = await chrome.runtime.sendMessage({type:'BMD_ENQUEUE_CURRENT',title:document.title});
        if (response?.error) throw new Error(response.error);
        if (buttonUrl === clickUrl) {
          button.title = response?.message || 'Queued';
          button.textContent = response?.added ? '✓ Queued' : '✓ Exists';
        }
      } catch (err) {
        if (buttonUrl === clickUrl) {
          button.title = err.message || 'Could not queue track';
          button.textContent = '! Error';
        }
      }
      setTimeout(() => {
        if (button.isConnected && buttonUrl === clickUrl) resetButton(button);
      }, 2400);
    });
    target.appendChild(button);
  }
  function schedule() {
    if (timer !== null && previousUrl === location.href) return;
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(refresh, 280);
  }
  function onMutation() {
    const existing = document.getElementById(ID);
    if (!valid()) {
      if (existing) { existing.remove(); buttonUrl = ''; }
      return;
    }
    if (existing && existing.parentNode && previousUrl === location.href) return;
    schedule();
  }
  const observer = new MutationObserver(onMutation);
  observer.observe(document.documentElement,{childList:true,subtree:true});
  window.addEventListener('yt-navigate-finish',schedule);
  window.addEventListener('yt-page-data-updated',schedule);
  window.addEventListener('popstate',schedule);
  // MutationObserver covers YouTube SPA navigation; a URL check also covers
  // player bar re-creation without assuming YouTube's internal components.
  setInterval(() => {
    if (previousUrl !== location.href || (valid() && !document.getElementById(ID))) {
      schedule();
    }
  },2500);
  schedule();
})();
