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
  const NO_REPLY_LABEL = 'The extension background did not answer. Reload this YouTube tab, then try again.';
  // The button shows only "! Error" unless the reason is also on its face: the full detail stays in
  // the tooltip and accessible name, but the short reason is what a person clicking needs to see.
  function shortError(detail) {
    if (/extension context invalidated|reload this youtube tab|did not answer/i.test(detail)) return 'reload tab';
    if (/before confirming|disconnected/i.test(detail)) return 'helper lost';
    if (/retrying in|unavailable/i.test(detail)) return 'helper unavailable';
    if (/not found|forbidden/i.test(detail)) return 'helper missing';
    if (/setup again|repair it/i.test(detail)) return 'run setup repair';
    if (/timed out/i.test(detail)) return 'timed out';
    if (/supported youtube (video|track)/i.test(detail)) return 'not a video page';
    return detail.length <= 24 ? detail : 'details on hover';
  }
  function showError(button, detail) {
    setLabel(button, `! Error — ${shortError(detail)}`, `! Error. ${detail}`);
  }
  // An orphaned copy (its extension was reloaded) betrays itself by losing its runtime id.
  const orphaned = () => { try { return !chrome.runtime?.id; } catch { return true; } };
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
    // This copy outlived its extension: it can paint a button but never queue anything. Say so on
    // the button itself instead of waiting for a click to discover it.
    if (orphaned()) {
      if (old && old.getAttribute('aria-disabled') !== 'true') showError(old, RELOAD_LABEL);
      return;
    }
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
      let failed = false;
      try {
        const response = await chrome.runtime.sendMessage({type:'BMD_ENQUEUE_CURRENT',title:document.title});
        // No reply at all (the background ignored the sender, or went away) is a failure, not the
        // "already exists" the falsy added count would otherwise be read as.
        if (!response) throw new Error(NO_REPLY_LABEL);
        if (response?.error) throw new Error(response.error);
        // The accessible name starts with the visible words (label-in-name) and then says why.
        if (buttonUrl === clickUrl) {
          const text = response?.added ? '✓ Queued' : '✓ Exists';
          setLabel(button, text, `${text}. ${response?.message || 'Queued'}`);
        }
      } catch (err) {
        failed = true;
        if (buttonUrl === clickUrl) {
          const detail = /extension context invalidated/i.test(err.message) ? RELOAD_LABEL : err.message || 'Could not queue track';
          showError(button, detail);
        }
      }
      // The result stays on the button long enough to be read and heard; an error stays longer,
      // long enough to hover for the full reason in the tooltip.
      setTimeout(() => {
        if (button.isConnected && buttonUrl === clickUrl) resetButton(button);
      }, failed ? 12000 : 5000);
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
    if (orphaned()) {
      const b = document.getElementById(ID);
      if (b && b.getAttribute('aria-disabled') !== 'true' && b.textContent === '↓ Save') showError(b, RELOAD_LABEL);
      return;
    }
    if (previousUrl !== location.href || (valid() && !document.getElementById(ID))) {
      schedule();
    }
  },2500);
  schedule();
})();
