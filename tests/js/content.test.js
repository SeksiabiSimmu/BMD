'use strict';
// Behavioural tests for app/extension/content.js. The script is an IIFE that injects a "↓ Save"
// button into YouTube's watch/shorts pages and drives it from a MutationObserver plus SPA
// navigation events. We load it in a vm with a faked location, a stub MutationObserver and a
// scripted chrome.runtime so we exercise the real validity gating, button lifecycle and the
// BMD_ENQUEUE_CURRENT message contract the background service worker relies on.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { makeElement } = require('./dom-shim');

const SOURCE = fs.readFileSync(path.join(__dirname, '..', '..', 'app', 'extension', 'content.js'), 'utf8');

// A minimal MutationObserver: records the callback and the observed root, and exposes a fire()
// so tests can drive the observer the way YouTube's DOM mutations would.
class FakeObserver {
  constructor(fn) { this.fn = fn; this.root = null; }
  observe(root, _opts) { this.root = root; }
  disconnect() { this.fn = null; this.root = null; }
  fire() { if (this.fn) this.fn(); }
}

function makeLocation(href) {
  const u = new URL(href);
  // content.js reads location.href, .hostname and .pathname directly off window.location.
  return { href, hostname: u.hostname, pathname: u.pathname, searchParams: u.searchParams,
    toString: () => href };
}

function harness(opts = {}) {
  const href = opts.href ?? 'https://www.youtube.com/watch?v=dQw4w9WgXcQ';
  const documentEl = makeElement('html');
  documentEl.children = [];
  let titleVal = '';
  // The "host" is the YouTube actions container the script appends the button into. It is a
  // detached element we hand back through document.querySelector(); tests inspect it via h.host.
  const host = makeElement('div');
  const target = opts.target ?? (() => host);
  const sent = [];
  const messageResponder = opts.onMessage ?? (() => ({ added: true, message: 'Queued' }));
  const chrome = {
    runtime: {
      id: opts.runtimeId === undefined ? 'ext-id' : opts.runtimeId,
      sendMessage: (message) => { sent.push(message); return Promise.resolve(messageResponder(message)); },
    },
  };
  const location = makeLocation(href);
  // The script reads location.href / hostname / pathname. We expose `location` both as a global
  // and on window; the IIFE references bare `location`.
  let observer = null;
  const MutationObserver = class extends FakeObserver { constructor(fn) { super(fn); observer = this; } };
  const window = {
    location,
    addEventListener: (type, fn) => { (window._listeners[type] = window._listeners[type] || []).push(fn); },
    _listeners: {},
  };
  const body = makeElement('body');
  const document = {
    documentElement: documentEl,
    body,
    // getElementById must find the injected button so refresh() can detect an existing button and
    // remove it when the page becomes invalid. The (watch/shorts) button lives in the host target;
    // the Music shadow host lives on the body, and its shadow button is deliberately invisible
    // here, exactly as in a real document.
    getElementById: (id) => {
      if (body.id === id) return body;
      return findById(host, id) || findById(body, id) || null;
    },
    createElement: makeElement,
    querySelector: (sel) => target(),
    get title() { return titleVal; }, set title(v) { titleVal = v; },
  };
  // setInterval: store the callback so we can fire it to simulate the periodic URL re-check.
  let intervalFn = null;
  const setInterval = (fn) => { intervalFn = fn; return 1; };
  const clearInterval = () => { intervalFn = null; };
  // setTimeout: the IIFE's debounced refresh() uses 280ms and must run so the button gets injected.
  // The click handler's long text-reset timer must NOT fire during a test (it would clobber the
  // ✓ Queued/✓ Exists/! Error state the test asserts). So auto-run only short timers (<= 350ms) and
  // record long ones so a test can inspect/flush them explicitly if needed.
  const longTimers = [];
  let nextTimer = 2;
  const setTimeout = (fn, ms = 0) => {
    const id = nextTimer++;
    if (Number(ms) <= 350) Promise.resolve().then(() => { try { fn(); } catch (e) { /* swallow */ } });
    else longTimers.push({ id, fn });
    return id;
  };
  const clearTimeout = (id) => {
    const i = longTimers.findIndex((t) => t.id === id);
    if (i !== -1) longTimers.splice(i, 1);
  };
  const context = vm.createContext({
    chrome, document, window, location, MutationObserver, URL,
    setTimeout, clearTimeout, setInterval, clearInterval,
    Date, console, queueMicrotask, Promise,
  });
  vm.runInContext(SOURCE, context);
  // The Music button lives in a shadow root on the body; find it through the host's shadowRoot
  // the way the script itself does. The watch/shorts button is the host target's light child.
  const shadowButton = () => {
    const hostEl = findById(body, 'brave-music-download-wav-host');
    return hostEl?.shadowRoot?.getElementById('brave-music-download-wav') || null;
  };
  return {
    chrome, document, sent, observer, host, longTimers, body, shadowButton,
    musicHost: () => findById(body, 'brave-music-download-wav-host'),
    // Find the injected button wherever it currently lives (host target or Music shadow).
    button: () => host.children.find((c) => c.id === 'brave-music-download-wav') || shadowButton() || null,
    fireObserver: () => observer && observer.fire(),
    fireInterval: () => intervalFn && intervalFn(),
    fireWindowEvent: (type) => (window._listeners[type] || []).forEach((fn) => fn()),
    setHref: (newHref) => {
      const u = new URL(newHref);
      location.href = newHref; location.hostname = u.hostname;
      location.pathname = u.pathname; location.searchParams = u.searchParams;
    },
    // Resolve the pending setTimeout queued by a button click (the script uses a plain setTimeout
    // to reset the button text after 2.4s). We run it on the next microtask.
    flush: () => new Promise((r) => setImmediate(r)),
  };
}

function findById(root, id) {
  for (const child of root.children || []) {
    if (child.id === id) return child;
    const deeper = findById(child, id);
    if (deeper) return deeper;
  }
  return null;
}

test('on a valid watch page with a host target, the script injects exactly one ↓ Save button', async () => {
  const h = harness();
  await h.flush();
  const btn = h.button();
  assert.ok(btn, 'button was injected into the host target');
  assert.equal(btn.textContent, '↓ Save');
  assert.equal(h.host.children.length, 1, 'exactly one button appended');
});

test('on a non-YouTube URL with no video id, no button is ever injected', async () => {
  // content.js's valid() only checks pathname+v or /shorts/<11>; it does NOT check the hostname
  // (the background's canonicalVideo re-validates the host before downloading). So a URL must
  // lack a /watch?v= or /shorts/<id> path entirely to be invalid here.
  const h = harness({ href: 'https://example.com/feed/trending' });
  await h.flush();
  h.fireObserver(); await h.flush();
  assert.equal(h.host.children.length, 0);
  assert.equal(h.button(), null);
});

test('a watch page is valid only with an 11-char v= id; bad ids never inject', async () => {
  const h = harness({ href: 'https://www.youtube.com/watch?v=short' });
  await h.flush();
  assert.equal(h.host.children.length, 0, 'too-short v= id → no button');
  h.setHref('https://www.youtube.com/watch?v=dQw4w9WgXcQ');
  h.fireObserver(); await h.flush();
  assert.equal(h.host.children.length, 1, 'once the URL becomes valid, the button appears');
});

test('shorts URLs (/shorts/<11>) are valid; other paths are not', async () => {
  const h = harness({ href: 'https://www.youtube.com/shorts/abcdefghijk' });
  await h.flush();
  assert.equal(h.host.children.length, 1, 'shorts URL injects');
  // Navigating to a non-watch, non-shorts path makes valid() false, so refresh() removes the button.
  h.setHref('https://www.youtube.com/feed/trending');
  h.fireObserver(); await h.flush();
  assert.equal(h.host.children.length, 0, 'non-watch, non-shorts path removes the button');
});

test('clicking the button sends BMD_ENQUEUE_CURRENT with the page title and shows ✓ Queued', async () => {
  const h = harness({ onMessage: () => ({ added: true, message: 'Queued for FLAC download.' }) });
  await h.flush();
  const btn = h.button();
  // content.js reads document.title when it builds the message.
  h.document.title = 'Rick Astley - Never Gonna Give You Up';
  await btn.click();
  await h.flush();
  const sent = h.sent[h.sent.length - 1];
  assert.equal(sent.type, 'BMD_ENQUEUE_CURRENT');
  assert.equal(sent.title, 'Rick Astley - Never Gonna Give You Up');
  assert.match(btn.textContent, /Queued/);
});

test('an already-queued track (added:false, existing) shows ✓ Exists', async () => {
  const h = harness({ onMessage: () => ({ added: false, message: 'Already saved in your library.' }) });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /Exists/);
});

test('a rejected enqueue (host error) shows ! Error and keeps the title helpful', async () => {
  const h = harness({ onMessage: () => ({ error: 'Open a supported YouTube video before downloading.' }) });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /Error/);
  assert.match(btn.title, /supported YouTube video/);
});

test('if sendMessage throws, the button shows ! Error without crashing the page', async () => {
  const h = harness({ onMessage: () => { throw new Error('Extension context invalidated'); } });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /Error/);
});

test('a missing reply is an error on the button face, not a false ✓ Exists', async () => {
  // Regression: a reply-less sendMessage (the background ignored the sender or went away)
  // resolved undefined, whose falsy added count read as "already saved".
  const h = harness({ onMessage: () => undefined });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /! Error — reload tab/);
  assert.match(btn.title, /did not answer/);
});

test('the short reason is on the button face and the full detail stays in the title', async () => {
  // Regression: the button showed only "! Error"; the reason was solely in the tooltip, so a
  // person clicking saw an unexplained error.
  for (const [message, short, full] of [
    ['The helper disconnected before confirming this action. Check the queue before trying again.', /helper lost/, /before confirming/],
    ['Native helper unavailable; retrying in 4s. Run the Brave Music Downloader setup again to repair it.', /helper unavailable/, /retrying in/],
    ['Specified native messaging host not found. Run the Brave Music Downloader setup again to repair it.', /helper missing/, /not found/],
  ]) {
    const h = harness({ onMessage: () => ({ error: message }) });
    await h.flush();
    const btn = h.button();
    await btn.click();
    await h.flush();
    assert.match(btn.textContent, short, message);
    assert.match(btn.title, full, message);
  }
});

test('an orphaned copy labels its existing button without a click and injects nothing new', async () => {
  const h = harness();
  await h.flush();
  const btn = h.button();
  assert.ok(btn);
  h.chrome.runtime.id = undefined;   // the extension was reloaded under this tab's old script
  h.fireInterval();
  await h.flush();
  assert.match(btn.textContent, /! Error — reload tab/);
  assert.match(btn.title, /Reload this YouTube tab/);
  const fresh = harness({ runtimeId: null });
  await fresh.flush();
  assert.equal(fresh.button(), null, 'a copy that starts orphaned never paints a working-looking button');
});

test('SPA navigation (yt-navigate-finish) re-runs refresh and re-injects after the host changes', async () => {
  let host = makeElement('div');
  const h = harness({ target: () => host });
  await h.flush();
  assert.equal(host.children.length, 1);
  // Simulate YouTube replacing the actions container: a new host element, old one detached.
  host = makeElement('div');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(host.children.length, 1, 'button was injected into the new host');
});

test('the periodic interval re-injects if YouTube recreates the actions bar without firing events', async () => {
  let host = makeElement('div');
  const h = harness({ target: () => host });
  await h.flush();
  assert.equal(host.children.length, 1);
  host = makeElement('div');   // YouTube rebuilt the DOM; the old button is gone with the old host.
  h.fireInterval();
  await h.flush();
  assert.equal(host.children.length, 1, 'the interval re-injected the button');
});

test('refresh is debounced: many rapid mutations fire refresh only once per tick', async () => {
  const h = harness();
  await h.flush();
  const before = h.host.children.length;
  for (let i = 0; i < 10; i++) h.fireObserver();
  await h.flush();
  assert.equal(h.host.children.length, before, 'coalesced mutations did not duplicate the button');
});

test('SPA navigation to a new video resets stale button status from the previous track', async () => {
  const h = harness({ onMessage: () => ({ added: true, message: 'Queued' }) });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /Queued/);
  assert.equal(btn.getAttribute('aria-disabled'), 'true');
  h.setHref('https://www.youtube.com/watch?v=xyz12345678');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(btn.textContent, '↓ Save');
  assert.equal(btn.getAttribute('aria-disabled'), 'false');
});

test('while a request is in flight the button stays enabled for the keyboard and takes no second click', async () => {
  let answer;
  const h = harness({ onMessage: () => new Promise((resolve) => { answer = resolve; }) });
  await h.flush();
  const btn = h.button();
  const first = btn.click();
  assert.equal(btn.textContent, 'Queuing…');
  // A disabled attribute would move the keyboard focus off the button; aria-disabled does not.
  assert.equal(btn.disabled, false, 'the button is not disabled, so it keeps the focus');
  assert.equal(btn.getAttribute('aria-disabled'), 'true');
  assert.equal(btn.title, 'Adding this track to your Brave Music download queue');
  await btn.click();
  await h.flush();
  assert.equal(h.sent.length, 1, 'no second request while the first is unanswered');
  answer({ added: true, message: 'Queued for WAV download.' });
  await first;
  await h.flush();
  assert.equal(h.sent.length, 1);
});

test('the name announced for the button follows its state', async () => {
  const h = harness({ onMessage: () => ({ added: true, message: 'Queued for FLAC download.' }) });
  await h.flush();
  const btn = h.button();
  assert.equal(btn.getAttribute('aria-label'), 'Add this track to your Brave Music download queue');
  await btn.click();
  await h.flush();
  assert.equal(btn.getAttribute('aria-label'), '✓ Queued. Queued for FLAC download.', 'the name starts with the visible words and announces the result');
  assert.equal(btn.title, '✓ Queued. Queued for FLAC download.');
});

test('after the extension is reloaded, the button says to reload the tab', async () => {
  const h = harness({ onMessage: () => { throw new Error('Extension context invalidated.'); } });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.match(btn.textContent, /Error/);
  assert.match(btn.title, /Reload this YouTube tab/);
  assert.equal(btn.getAttribute('aria-label'), btn.title);
});

test('the result gives way to the idle label after a moment', async () => {
  const h = harness({ onMessage: () => ({ added: false, message: 'Already saved in your library.' }) });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.equal(btn.textContent, '✓ Exists');
  assert.equal(btn.getAttribute('aria-label'), '✓ Exists. Already saved in your library.');
  // The harness holds the script's result timer; run it.
  assert.equal(h.longTimers.length, 1);
  h.longTimers.shift().fn();
  assert.equal(btn.textContent, '↓ Save');
  assert.equal(btn.getAttribute('aria-disabled'), 'false');
  assert.equal(btn.getAttribute('aria-label'), 'Add this track to your Brave Music download queue');
  // The button can be used again.
  await btn.click();
  await h.flush();
  assert.equal(h.sent.length, 2);
});

test('a new page resets the button at once, and a replaced host container gets a fresh button', async () => {
  const h = harness({ onMessage: () => ({ added: false, message: 'Already saved in your library.' }) });
  await h.flush();
  const btn = h.button();
  await btn.click();
  await h.flush();
  assert.equal(btn.textContent, '✓ Exists');
  // Same container, new address: the old result must not be shown for the new track.
  h.setHref('https://www.youtube.com/watch?v=zzz12345678');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(h.button(), btn, 'the button itself is kept');
  assert.equal(btn.textContent, '↓ Save');
  assert.equal(btn.getAttribute('aria-disabled'), 'false');
  // YouTube replaced the container, as it does when the layout changes: the old button goes with it.
  const oldHost = h.host;
  const fresh = makeElement('div');
  h.document.querySelector = () => fresh;
  h.setHref('https://www.youtube.com/watch?v=yyy12345678');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(oldHost.children.length, 0, 'the old button was removed from the old container');
  assert.equal(fresh.children.length, 1);
  assert.equal(fresh.children[0].getAttribute('aria-label'), 'Add this track to your Brave Music download queue');
});

test('on YouTube Music the button floats in a shadow host above the player bar, never inside it', async () => {
  // Regression (volume interference): the Music button used to be appended into
  // ytmusic-player-bar's .right-controls flex cluster, widening it by ~92px and crushing the
  // 100px volume slider to 32px (value forced to 0, centre covered by .middle-controls) on the
  // real site. The fix mounts it on the body in a shadow root, fixed above the bar, taking no
  // pointer events itself.
  const h = harness({ href: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ' });
  await h.flush();
  assert.equal(h.host.children.length, 0, 'nothing was appended into the player-bar cluster');
  const hostEl = h.musicHost();
  assert.ok(hostEl, 'the shadow host exists on the body');
  assert.equal(hostEl.parentNode, h.body, 'the host is a body child, outside the player bar');
  assert.match(hostEl.style.cssText, /position:fixed/, 'the host is fixed-positioned, not in flow');
  assert.match(hostEl.style.cssText, /bottom:88px/, 'the host sits above the 72px player bar');
  assert.match(hostEl.style.cssText, /pointer-events:none/, 'the host never intercepts page clicks');
  const btn = h.button();
  assert.ok(btn, 'the button exists inside the shadow root');
  assert.equal(btn.parentNode, hostEl.shadowRoot, 'the button parent is the shadow root');
  assert.equal(btn.textContent, '↓ Save');
});

test('on YouTube Music a click sends exactly one enqueue and a second click while busy sends none', async () => {
  let answer;
  const h = harness({ href: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ', onMessage: () => new Promise((resolve) => { answer = resolve; }) });
  await h.flush();
  const btn = h.button();
  assert.ok(btn);
  const first = btn.click();
  await btn.click();
  await h.flush();
  assert.equal(h.sent.length, 1, 'exactly one BMD_ENQUEUE_CURRENT while in flight');
  assert.equal(h.sent[0].type, 'BMD_ENQUEUE_CURRENT');
  answer({ added: true, message: 'Queued for WAV download.' });
  await first;
  await h.flush();
  assert.match(btn.textContent, /Queued/);
});

test('repeated Music SPA navigation keeps one host and one button, and leaving /watch removes them', async () => {
  const h = harness({ href: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ' });
  await h.flush();
  for (const v of ['abc12345678', 'def12345678', 'ghi12345678']) {
    h.setHref(`https://music.youtube.com/watch?v=${v}`);
    h.fireWindowEvent('yt-navigate-finish');
    await h.flush();
  }
  assert.equal(h.body.children.filter((c) => c.id === 'brave-music-download-wav-host').length, 1, 'exactly one shadow host');
  assert.ok(h.button(), 'exactly one (live) button still resolves');
  assert.equal(h.host.children.length, 0, 'the player-bar cluster stayed empty throughout');
  h.setHref('https://music.youtube.com/feed/trending');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(h.musicHost(), null, 'the shadow host is removed off /watch');
  assert.equal(h.button(), null);
});

test('a Music shadow host removed by the page is recreated by the recovery check, exactly once', async () => {
  const h = harness({ href: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ' });
  await h.flush();
  assert.ok(h.musicHost());
  h.musicHost().remove();
  assert.equal(h.musicHost(), null);
  h.fireObserver();
  await h.flush();
  assert.ok(h.musicHost(), 'the observer path recreated the host');
  assert.ok(h.button(), 'and its button');
  h.musicHost().remove();
  h.fireInterval();
  await h.flush();
  assert.equal(h.body.children.filter((c) => c.id === 'brave-music-download-wav-host').length, 1, 'the interval path recreated exactly one host');
  assert.ok(h.button());
});

test('a stray light-DOM button in the player bar is removed on Music refresh, not kept', async () => {
  const h = harness({ href: 'https://music.youtube.com/watch?v=dQw4w9WgXcQ' });
  await h.flush();
  const stray = makeElement('button');
  stray.id = 'brave-music-download-wav';
  stray.textContent = '↓ Save';
  h.host.appendChild(stray);
  h.setHref('https://music.youtube.com/watch?v=zzz12345678');
  h.fireWindowEvent('yt-navigate-finish');
  await h.flush();
  assert.equal(h.host.children.length, 0, 'the stray light button was evicted from the player bar');
  assert.ok(h.shadowButton(), 'the shadow button is the one that remains');
});

test('a background that never answers ends as an error face, not a stuck Queuing…', async () => {
  // Regression: the reset timer is armed only after the reply settles, so a background that dies
  // mid-request left the button in "Queuing…" forever. The send now races a timeout.
  const h = harness({ onMessage: () => new Promise(() => {}) });
  await h.flush();
  const btn = h.button();
  const pending = btn.click();
  await h.flush();
  assert.equal(btn.textContent, 'Queuing…');
  assert.equal(h.sent.length, 1);
  assert.ok(h.longTimers.length >= 1, 'the send-timeout timer was armed');
  h.longTimers.shift().fn();
  await pending;
  await h.flush();
  assert.match(btn.textContent, /! Error — reload tab/);
  assert.match(btn.title, /did not answer/);
  assert.equal(h.sent.length, 1, 'still exactly one request was sent');
});

test('ordinary page changes, with the address and the button unchanged, do no work', async () => {
  // YouTube mutates its page constantly; the observer must not look for the host container, or
  // schedule a refresh, on every one of those changes.
  const h = harness();
  await h.flush();
  const btn = h.button();
  let lookups = 0;
  const inner = h.document.querySelector;
  h.document.querySelector = (sel) => { lookups += 1; return inner(sel); };
  for (let i = 0; i < 50; i++) h.fireObserver();
  await h.flush();
  assert.equal(lookups, 0, 'no host lookup, so no refresh, for 50 ordinary mutations');
  assert.equal(h.button(), btn, 'the button is left as it is');
  // A changed address is acted on.
  h.setHref('https://www.youtube.com/watch?v=zzz12345678');
  h.fireObserver();
  await h.flush();
  assert.equal(lookups, 1, 'one refresh for the new address');
});
