'use strict';
// The content script, running in YouTube pages' isolated world. It adds one "↓ Save" button to a
// watch or a Shorts page and sends an intent (BMD_ENQUEUE_CURRENT) when that button is clicked. It
// holds no secret and cannot reach the helper: the service worker checks the page again and queues
// the track.
(() => {
  const ID = 'brave-music-download-wav';
  const valid = () => {
    try {
      const u = new URL(location.href);
      return (u.pathname === '/watch' && /^[a-zA-Z0-9_-]{11}$/.test(u.searchParams.get('v') || '')) ||
        /^\/shorts\/[a-zA-Z0-9_-]{11}\/?$/.test(u.pathname);
    } catch { return false; }
  };
  const IDLE_LABEL = 'Add this track to your Brave Music download queue';
  const BUSY_LABEL = 'Adding this track to your Brave Music download queue';
  // After the extension is reloaded or updated, a tab that was already open still runs this old copy
  // of the script, whose connection to the extension is gone; only reloading the tab restores it.
  const RELOAD_LABEL = 'The extension was reloaded or updated. Reload this YouTube tab, then try again.';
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
  // The text on the button, and with it the tooltip and the name a screen reader announces, always
  // say the same thing.
  function setLabel(button, text, label) {
    button.textContent = text;
    button.title = label;
    button.setAttribute('aria-label', label);
  }
  // The button is not disabled while a request is in flight: a disabled button loses the keyboard
  // focus, so the result would never be announced. aria-disabled says the same to assistive
  // technology, and the click handler refuses a second request.
  function setBusy(button, busy) { button.setAttribute('aria-disabled', String(busy)); }
  function resetButton(btn) {
    setBusy(btn, false);
    setLabel(btn, '↓ Save', IDLE_LABEL);
  }
  function refresh() {
    timer = null;
    previousUrl = location.href;
    const old = document.getElementById(ID);
    if (!valid()) { if (old) old.remove(); buttonUrl = ''; return; }
    const target = host();
    if (!target) { if (old) old.remove(); buttonUrl = ''; return; }
    if (old && old.parentElement !== target) { old.remove(); buttonUrl = ''; }
    const existing = document.getElementById(ID);
    if (existing) {
      if (buttonUrl !== location.href) { resetButton(existing); buttonUrl = location.href; }
      return;
    }
    const button = document.createElement('button');
    button.id = ID;
    button.type = 'button';
    setBusy(button, false);
    setLabel(button, '↓ Save', IDLE_LABEL);
    buttonUrl = location.href;
    button.addEventListener('click', async (event) => {
      event.preventDefault(); event.stopPropagation();
      if (button.getAttribute('aria-disabled') === 'true' || !valid()) return;
      const clickUrl = location.href;
      setBusy(button, true);
      setLabel(button, 'Queuing…', BUSY_LABEL);
      try {
        const response = await chrome.runtime.sendMessage({type:'BMD_ENQUEUE_CURRENT',title:document.title});
        if (response?.error) throw new Error(response.error);
        // The accessible name starts with the visible words (label-in-name) and then says why.
        if (buttonUrl === clickUrl) {
          const text = response?.added ? '✓ Queued' : '✓ Exists';
          setLabel(button, text, `${text}. ${response?.message || 'Queued'}`);
        }
      } catch (err) {
        if (buttonUrl === clickUrl) {
          const detail = /extension context invalidated/i.test(err.message) ? RELOAD_LABEL : err.message || 'Could not queue track';
          setLabel(button, '! Error', `! Error. ${detail}`);
        }
      }
      // The result stays on the button long enough to be read and heard.
      setTimeout(() => {
        if (button.isConnected && buttonUrl === clickUrl) resetButton(button);
      }, 5000);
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
    // YouTube changes its page hundreds of times a second. Unless the address changed or the button
    // went missing, there is nothing to do; in particular the address is not parsed again.
    if (previousUrl === location.href && existing?.parentNode) return;
    if (!valid()) {
      if (existing) { existing.remove(); buttonUrl = ''; }
      return;
    }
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
