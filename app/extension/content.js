'use strict';
// The content script, running in YouTube pages' isolated world. It adds one "↓ Save" button to a
// watch, a Shorts or a YouTube Music page and sends an intent (BMD_ENQUEUE_CURRENT) when that
// button is clicked. It holds no secret and cannot reach the helper: the service worker checks
// the page again and queues the track.
//
// On YouTube Music the button is NOT a child of the player bar. The bar's right-controls cluster
// is a fixed-size flex row (volume slider, transport buttons, expand toggle); appending another
// flex item there widened the cluster and crushed the volume slider (100px -> 32px, value forced
// to 0, its centre covered by the middle controls) — and a squeezed or covered button is a dead
// button. Music instead gets a small shadow-DOM host fixed to the body just above the player bar:
// page styles cannot reach in, our styles cannot leak out, the host itself takes no pointer
// events, and only the button captures clicks within its own box. Watch and Shorts pages keep the
// inline button in the actions row, where nothing is sized against it.
(() => {
  const ID = 'brave-music-download-wav';
  const HOST_ID = 'brave-music-download-wav-host';
  // Longer than the background's constructible worst case (its 45s rescue deadline only gates
  // starting an attempt; a back-off pause up to ~30s plus a final 20s send can follow), short
  // enough that a background which died mid-request cannot leave the button saying "Queuing…"
  // forever: the reset timer is only armed once the reply settles, so an unsettled await needs
  // its own end.
  const SEND_TIMEOUT_MS = 120000;
  const SHADOW_CSS =
    'button{font:700 12px/1.15 Arial,sans-serif;color:#f0f6ff;' +
    'background:linear-gradient(120deg,#2868d5,#6235ac);border:1px solid #7f97e6;' +
    'border-radius:22px;padding:9px 13px;min-width:76px;min-height:30px;cursor:pointer;' +
    'margin:0;white-space:nowrap;pointer-events:auto;display:block}' +
    'button:hover{filter:brightness(1.13)}' +
    'button[aria-disabled="true"]{opacity:.7;cursor:wait}' +
    'button:focus-visible{outline:2px solid #fff;outline-offset:2px}';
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
  const isMusic = () => location.hostname === 'music.youtube.com';
  let previousUrl = '';
  let buttonUrl = '';
  let timer = null;
  function host() {
    return document.querySelector('ytd-watch-metadata #top-level-buttons-computed') ||
      document.querySelector('ytd-watch-metadata #actions') ||
      document.querySelector('ytd-watch-flexy #top-level-buttons-computed');
  }
  // The Music button lives in the host's shadow root, so document.getElementById cannot see it;
  // every lookup goes through here so both placements answer the same way. A light-DOM button (the
  // watch/shorts placement, or a leftover of an older copy) is found by the plain id lookup.
  function existingButton() {
    try {
      const hostEl = document.getElementById(HOST_ID);
      const inShadow = hostEl?.shadowRoot?.getElementById(ID);
      if (inShadow) return inShadow;
    } catch { /* a host without a readable shadow root simply has no shadow button */ }
    return document.getElementById(ID);
  }
  function removeAll() {
    document.getElementById(HOST_ID)?.remove();
    document.getElementById(ID)?.remove();
  }
  // The floating Music host: fixed just above the 72px player bar, at the right edge where the
  // button was always seen. pointer-events:none on the host means the page underneath — the
  // player bar included — keeps every click that is not squarely on the button.
  function musicMount() {
    let hostEl = document.getElementById(HOST_ID);
    // Self-repair: a stale or foreign element wearing our host id (no readable shadow root, or
    // moved off the body by a page re-stamp) is replaced, never trusted or retried forever.
    if (hostEl && (!hostEl.shadowRoot || (document.body && hostEl.parentElement !== document.body))) {
      hostEl.remove();
      hostEl = null;
    }
    if (!hostEl) {
      if (!document.body) return null;
      hostEl = document.createElement('div');
      hostEl.id = HOST_ID;
      hostEl.style.cssText = 'position:fixed;right:16px;bottom:88px;z-index:2147483647;pointer-events:none';
      let root = null;
      try { root = hostEl.attachShadow({mode: 'open'}); } catch { return null; }
      const style = document.createElement('style');
      style.textContent = SHADOW_CSS;
      root.appendChild(style);
      document.body.appendChild(hostEl);
    }
    return hostEl.shadowRoot || null;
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
  function makeButton() {
    const button = document.createElement('button');
    button.id = ID;
    button.type = 'button';
    setBusy(button, false);
    setLabel(button, '↓ Save', IDLE_LABEL);
    button.addEventListener('click', async (event) => {
      event.preventDefault(); event.stopPropagation();
      if (button.getAttribute('aria-disabled') === 'true' || !valid()) return;
      const clickUrl = location.href;
      setBusy(button, true);
      setLabel(button, 'Queuing…', BUSY_LABEL);
      let failed = false;
      try {
        let timeoutId = null;
        const response = await Promise.race([
          chrome.runtime.sendMessage({type: 'BMD_ENQUEUE_CURRENT', title: document.title}),
          new Promise((_, reject) => { timeoutId = setTimeout(() => reject(new Error(NO_REPLY_LABEL)), SEND_TIMEOUT_MS); }),
        ]).finally(() => { if (timeoutId !== null) clearTimeout(timeoutId); });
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
          const detail = /extension context invalidated/i.test(err?.message) ? RELOAD_LABEL : err?.message || 'Could not queue track';
          showError(button, detail);
        }
      }
      // The result stays on the button long enough to be read and heard; an error stays longer,
      // long enough to hover for the full reason in the tooltip.
      setTimeout(() => {
        if (button.isConnected && buttonUrl === clickUrl) resetButton(button);
      }, failed ? 12000 : 5000);
    });
    return button;
  }
  function refresh() {
    timer = null;
    previousUrl = location.href;
    const old = existingButton();
    // This copy outlived its extension: it can paint a button but never queue anything. Say so on
    // the button itself instead of waiting for a click to discover it.
    if (orphaned()) {
      if (old && old.getAttribute('aria-disabled') !== 'true') showError(old, RELOAD_LABEL);
      return;
    }
    if (!valid()) { removeAll(); buttonUrl = ''; return; }
    const music = isMusic();
    let mount = null;
    if (music) {
      // Drop any light-DOM button an older placement left behind: on Music the shadow button is
      // the only one, and a stray light button would sit in the player bar again.
      document.getElementById(ID)?.remove();
      mount = musicMount();
      if (!mount) return;   // no body yet; the observer/interval retries
    } else {
      document.getElementById(HOST_ID)?.remove();
      mount = host();
      if (!mount) { removeAll(); buttonUrl = ''; return; }
    }
    const existing = existingButton();
    if (existing) {
      // Watch/Shorts: YouTube rebuilding the actions row takes the button with it, so a button
      // whose parent is no longer the mount is stale and is replaced below. The Music host is
      // ours and is never rebuilt by YouTube, so its button is simply kept and reset per track.
      if (!music && existing.parentElement !== mount) { existing.remove(); buttonUrl = ''; }
      else {
        if (buttonUrl !== location.href) { resetButton(existing); buttonUrl = location.href; }
        return;
      }
    }
    const button = makeButton();
    buttonUrl = location.href;
    mount.appendChild(button);
  }
  function schedule() {
    if (timer !== null && previousUrl === location.href) return;
    if (timer !== null) clearTimeout(timer);
    timer = setTimeout(refresh, 280);
  }
  function onMutation() {
    const existing = existingButton();
    // YouTube changes its page hundreds of times a second. Unless the address changed or the button
    // went missing, there is nothing to do; in particular the address is not parsed again.
    if (previousUrl === location.href && existing?.parentNode) return;
    if (!valid()) {
      if (existing) { removeAll(); buttonUrl = ''; }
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
      const b = existingButton();
      if (b && b.getAttribute('aria-disabled') !== 'true' && b.textContent === '↓ Save') showError(b, RELOAD_LABEL);
      return;
    }
    if (previousUrl !== location.href || (valid() && !existingButton())) {
      schedule();
    }
  },2500);
  schedule();
})();
