'use strict';
// Tests for app/extension/common.js, the logic the popup and the dashboard share, and for the way
// the pages load their scripts. The pure functions are required as a module; the ones that touch
// the page get a DOM from tests/js/dom-shim.js.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const common = require('../../app/extension/common.js');
const { makeElement } = require('./dom-shim');

const EXTENSION = path.join(__dirname, '..', '..', 'app', 'extension');
const read = (name) => fs.readFileSync(path.join(EXTENSION, name), 'utf8');

const ID = 'dQw4w9WgXcQ';
const WATCH = 'https://www.youtube.com/watch?v=' + ID;

test('videoUrl accepts the watch, Shorts and youtu.be forms and returns the canonical watch URL', () => {
  for (const raw of [
    WATCH,
    'https://youtube.com/watch?v=' + ID,
    'https://m.youtube.com/watch?v=' + ID,
    'https://music.youtube.com/watch?v=' + ID + '&list=PLtest123456',
    WATCH + '&t=42s',
    WATCH + '#playnext=true',
    'https://www.youtube.com/watch?list=PLtest123456&v=' + ID,
    'https://youtu.be/' + ID,
    'https://youtu.be/' + ID + '?t=9',
    'https://youtu.be/' + ID + '/',
    'https://www.youtube.com/shorts/' + ID,
    'https://www.youtube.com/shorts/' + ID + '/',
    'https://www.youtube.com:443/watch?v=' + ID,
  ]) assert.equal(common.videoUrl(raw), WATCH, raw);
});

test('videoUrl refuses everything the helper would refuse', () => {
  for (const raw of [
    'http://www.youtube.com/watch?v=' + ID,                 // not https
    'https://www.youtube.com:8443/watch?v=' + ID,           // a port other than 443
    'https://user:pw@www.youtube.com/watch?v=' + ID,        // user name or password
    'https://www.youtube.com.evil.example/watch?v=' + ID,   // look-alike host
    'https://evil.example/redirect?u=' + WATCH,              // another site
    'https://www.youtube.com/watch?v=short',                 // ids of the wrong length or shape
    'https://www.youtube.com/watch?v=' + ID + 'x',
    'https://www.youtube.com/watch?v=' + ID.slice(0, 10),
    'https://www.youtube.com/watch?v=' + ID + '!x',
    'https://www.youtube.com/watch?v=',
    'https://www.youtube.com/watch',
    'https://www.youtube.com/playlist?list=PLtest123456',    // a playlist is no video
    'https://www.youtube.com/',                              // the home page
    'https://youtu.be/', 'https://youtu.be/' + ID + '/extra',
    'https://www.youtube.com/shorts', 'https://www.youtube.com/shorts/no',
    'javascript:alert(1)', 'file:///tmp/x', 'about:blank', '',
    'https://www.youtube.com/watch?v=' + 'a'.repeat(2100),  // over the helper's 2048-character limit
  ]) assert.equal(common.videoUrl(raw), null, JSON.stringify(raw));
  for (const raw of [undefined, null, 42, {}, [], true]) {
    assert.equal(common.videoUrl(raw), null, 'a non-string is refused: ' + String(raw));
  }
});

test('playlistUrl accepts playlist and watch pages that carry a list parameter', () => {
  const CANONICAL = 'https://www.youtube.com/playlist?list=PLtest123456';
  for (const raw of [
    CANONICAL,
    'https://youtube.com/playlist?list=PLtest123456',
    'https://music.youtube.com/playlist?list=PLtest123456',
    'https://m.youtube.com/watch?v=' + ID + '&list=PLtest123456',
    'https://www.youtube.com/watch?list=PLtest123456&v=' + ID,
    'https://www.youtube.com/playlist?list=PLtest123456&skip_prepaid_checkout=1',
  ]) assert.equal(common.playlistUrl(raw), CANONICAL, raw);
  // The shortest and longest ids the helper accepts.
  assert.equal(common.playlistUrl('https://www.youtube.com/playlist?list=ABCDEFGH'), 'https://www.youtube.com/playlist?list=ABCDEFGH');
  const long = 'L'.repeat(128);
  assert.equal(common.playlistUrl('https://www.youtube.com/playlist?list=' + long), 'https://www.youtube.com/playlist?list=' + long);
});

test('playlistUrl refuses what the helper refuses', () => {
  for (const raw of [
    'http://www.youtube.com/playlist?list=PLtest123456',
    'https://www.youtube.com:8443/playlist?list=PLtest123456',
    'https://user@www.youtube.com/playlist?list=PLtest123456',
    'https://www.youtube.com.evil.example/playlist?list=PLtest123456',
    'https://youtu.be/' + ID + '?list=PLtest123456',        // youtu.be has no playlist path
    'https://www.youtube.com/playlist',                     // no list parameter
    'https://www.youtube.com/playlist?list=',
    'https://www.youtube.com/playlist?list=short',          // under 8 characters
    'https://www.youtube.com/playlist?list=' + 'L'.repeat(129),
    'https://www.youtube.com/playlist?list=PL test 123',
    'https://www.youtube.com/',                             // neither /playlist nor /watch
    'https://www.youtube.com/shorts/' + ID,
  ]) assert.equal(common.playlistUrl(raw), null, raw);
});

test('youtubeParts returns the parsed URL for a YouTube https link and null otherwise', () => {
  const u = common.youtubeParts(WATCH + '&t=3#x');
  assert.equal(u.hostname, 'www.youtube.com');
  assert.equal(u.searchParams.get('v'), ID);
  assert.equal(common.youtubeParts('https://example.org/'), null);
  assert.equal(common.youtubeParts('not a url'), null);
  assert.equal(common.youtubeParts(null), null);
  assert.equal(common.youtubeParts(''), null);
});

test('enqueueCounts tolerates an answer that lacks the lists; enqueueSummary words the three counts', () => {
  assert.deepEqual(common.enqueueCounts({ added: ['a', 'b'], duplicate: ['c'], existing: ['d', 'e', 'f'] }),
    { added: 2, duplicate: 1, existing: 3 });
  assert.deepEqual(common.enqueueCounts({}), { added: 0, duplicate: 0, existing: 0 });
  assert.deepEqual(common.enqueueCounts(null), { added: 0, duplicate: 0, existing: 0 });
  assert.deepEqual(common.enqueueCounts({ added: 'x', duplicate: 3, existing: { length: 9 } }),
    { added: 0, duplicate: 0, existing: 0 });
  assert.equal(common.enqueueSummary({ added: 2, duplicate: 1, existing: 3 }),
    '2 queued · 1 already queued · 3 already downloaded');
  assert.equal(common.enqueueSummary(common.enqueueCounts(undefined)), '0 queued · 0 already queued · 0 already downloaded');
});

test('activeCount adds the queued and running jobs and treats anything else as zero', () => {
  assert.equal(common.activeCount({ queued: 3, running: 1, done: 9 }), 4);
  assert.equal(common.activeCount({}), 0);
  assert.equal(common.activeCount(undefined), 0);
  assert.equal(common.activeCount(null), 0);
  assert.equal(common.activeCount('x'), 0);
  // The regression this guards: "x" + 0 is "x0", not a number of jobs.
  assert.equal(common.activeCount({ queued: 'x' }), 0);
  assert.equal(common.activeCount({ queued: '2', running: null }), 2);
});

test('hostAcceptable accepts a 3.0 helper on capability, not the protocol negotiated this boot', () => {
  const T = 'nativeMessaging';
  // Negotiated protocol 2 (the service worker offered its range): accepted.
  assert.equal(common.hostAcceptable({ version: '3.0.0', protocol: 2, protocols_supported: [1, 2], transport: T }), true);
  // REGRESSION (BMD 3.0.0 "incompatible: 3.0.0"): a caller that offered no
  // range (e.g. a service worker left over from an upgrade, before the browser
  // reloads the extension) is answered protocol 1 by a host that DOES support
  // protocol 2. Capability decides, so this matching helper is accepted.
  assert.equal(common.hostAcceptable({ version: '3.0.0', protocol: 1, protocols_supported: [1, 2], transport: T }), true);
  // A pre-negotiation reply shape (no protocol fields) from a 3.0+ host.
  assert.equal(common.hostAcceptable({ version: '3.0.0', transport: T }), true);
  // A later 3.x helper whose supported list includes a usable protocol.
  assert.equal(common.hostAcceptable({ version: '3.1.0', protocol: 2, protocols_supported: [1, 2, 3], transport: T }), true);
});

test('hostAcceptable still rejects genuinely old or incapable helpers', () => {
  const T = 'nativeMessaging';
  for (const h of [
    { version: '2.7.2', protocol: 1, transport: T },                          // pre-3.0 host
    { version: '2.7.2', protocol: 1, protocols_supported: [1, 2], transport: T }, // below the version floor
    { version: '2.2.7', transport: T },
    { version: '1.4.2', transport: T },
    { version: '3.0.0', protocol: 1, protocols_supported: [1], transport: T },    // 3.0 label, no usable protocol
    { version: '4.0.0', protocol: 2, protocols_supported: [3], transport: T },    // future host, protocol this extension cannot speak
    { version: '4.0.0', protocol: 3, transport: T },
    { version: '3.0.0', protocol: '2', transport: T },                            // non-integer protocol
    { version: '3.0.0', protocol: 2, protocols_supported: [1, 2] },               // no transport
    { protocol: 2, protocols_supported: [1, 2], transport: T },                   // no version
    { version: 'three', protocol: 2, transport: T },
    null, undefined, {}, '3.0.0',
  ]) assert.equal(common.hostAcceptable(h), false, JSON.stringify(h));
});

test('percentOf keeps the progress bar inside 0..100 whatever the helper reports', () => {
  assert.equal(common.percentOf({ percent: 42 }), 42);
  assert.equal(common.percentOf({ percent: 250 }), 100);
  assert.equal(common.percentOf({ percent: -5 }), 0);
  assert.equal(common.percentOf({ percent: '66' }), 66);
  assert.equal(common.percentOf({ percent: 'half' }), 0);
  assert.equal(common.percentOf({}), 0);
  assert.equal(common.percentOf({ percent: null }), 0);
});

test('jobStamp follows everything a card shows except the progress', () => {
  const base = { state: 'running', title: 'A', filename: null, video_id: 'v', message: '', artist: null, album: null, artwork_source: 'none' };
  const same = { ...base, percent: 90, id: 'other', position: 7 };
  assert.equal(common.jobStamp(base), common.jobStamp(same), 'progress and id are not part of the stamp');
  for (const change of [{ state: 'done' }, { title: 'B' }, { filename: 'a.wav' }, { message: 'x' }, { artist: 'A' }, { album: 'B' }, { artwork_source: 'embedded' }, { video_id: 'w' }]) {
    assert.notEqual(common.jobStamp(base), common.jobStamp({ ...base, ...change }), JSON.stringify(change));
  }
});

function list() {
  const container = makeElement('div');
  const build = (item) => { const node = makeElement('article'); node.name = item.name; return node; };
  const stamp = (item) => item.name + ':' + item.note;
  return { container, build, stamp, sync: (items) => common.syncList(container, items, (item) => item.id, stamp, build,
    (card, item) => { card.progress = item.progress; }) };
}
const job = (id, name, extra = {}) => ({ id, name, progress: 0, ...extra });

test('syncList keeps an unchanged card, updates a kept card in place and rebuilds a changed one', () => {
  const l = list();
  l.sync([job('1', 'A'), job('2', 'B')]);
  const [first, second] = l.container.children;
  assert.deepEqual(l.container.children.map((c) => c.name), ['A', 'B']);
  l.sync([job('1', 'A', { progress: 50 }), job('2', 'B')]);
  assert.equal(l.container.children[0], first, 'the first card is the same element');
  assert.equal(first.progress, 50, 'and its progress was updated in place');
  l.sync([job('1', 'A', { note: 'changed' }), job('2', 'B')]);
  assert.notEqual(l.container.children[0], first, 'a card whose content changed is rebuilt');
  assert.equal(l.container.children[1], second, 'the other card is untouched');
  assert.equal(first.parentNode, null, 'the replaced card is detached');
});

test('syncList removes cards for items that are gone, and other elements that were in the list', () => {
  const l = list();
  const leftover = makeElement('p');
  l.container.append(leftover);
  l.sync([job('1', 'A'), job('2', 'B')]);
  assert.equal(leftover.parentNode, null, 'an element that is not a card (an empty-list hint) is removed');
  l.sync([job('2', 'B')]);
  assert.deepEqual(l.container.children.map((c) => c.name), ['B']);
  l.sync([]);
  assert.equal(l.container.children.length, 0);
});

test('syncList puts the cards in the order of the items, keeping their elements', () => {
  const l = list();
  l.sync([job('1', 'A'), job('2', 'B'), job('3', 'C')]);
  const [a, b, c] = l.container.children;
  l.sync([job('3', 'C'), job('1', 'A'), job('2', 'B')]);
  assert.deepEqual(l.container.children, [c, a, b]);
  l.sync([job('2', 'B'), job('3', 'C'), job('1', 'A')]);
  assert.deepEqual(l.container.children, [b, c, a]);
  l.sync([job('2', 'B'), job('3', 'C'), job('1', 'A')]);
  assert.deepEqual(l.container.children, [b, c, a], 'a stable list is left alone');
  assert.deepEqual(l.container.children.map((node) => node.parentNode), [l.container, l.container, l.container]);
});

test('syncList matches an item without an id by its position, never by another item\'s id', () => {
  const l = list();
  l.sync([job(null, 'A'), job(undefined, 'B')]);
  const [firstA, firstB] = l.container.children;
  l.sync([job(null, 'A'), job(undefined, 'B')]);
  assert.deepEqual(l.container.children, [firstA, firstB], 'the same content at the same position keeps its card');
  l.sync([job(null, 'A'), job(undefined, 'B', { note: 'changed' })]);
  assert.equal(l.container.children[0], firstA);
  assert.notEqual(l.container.children[1], firstB, 'changed content is rebuilt whatever the key was');
  // A job id can never be confused with a position key: real ids are 32 hexadecimal characters.
  l.sync([job('@1', 'A')]);
  assert.notEqual(l.container.children[0], firstA);
});

test('both pages load common.js, then poller.js, then their own script', () => {
  for (const [html, script] of [['popup.html', 'popup.js'], ['dashboard.html', 'dashboard.js']]) {
    const text = read(html);
    const at = (name) => text.indexOf(`src="${name}"`);
    assert.ok(at('common.js') > -1 && at('poller.js') > at('common.js') && at(script) > at('poller.js'), `${html} loads the scripts in dependency order`);
    assert.equal((text.match(/<script /g) || []).length, 3, `${html} loads exactly these three scripts`);
  }
  // The service worker loads common.js via importScripts (link rules and option defaults are
  // defined there exactly once); the content script does not load it and only sends intents.
  assert.equal(read('background.js').includes("importScripts('common.js')"), true);
  assert.equal(read('manifest.json').match(/common\.js/g), null);
  for (const script of ['popup.js', 'dashboard.js']) {
    const text = read(script);
    assert.equal(/^function rpc\(/m.test(text), false, `${script} uses the shared request wrapper`);
    assert.equal(/^async function rpc\(/m.test(text), false, `${script} uses the shared request wrapper`);
    assert.equal(/new URL\(/.test(text), false, `${script} uses the shared YouTube link rules`);
    assert.equal(/setInterval\(/.test(text), false, `${script} polls through poller.js`);
    assert.equal(/storage\.onChanged/.test(text), false, `${script} keeps its controls in step through bindSettings`);
  }
  // common.js itself must stay free of page assumptions that the service worker cannot share later.
  const text = read('common.js');
  assert.equal(/connectNative|runtime\.onMessage/.test(text), false, 'only the service worker talks to the helper');
});

test('musicbrainz is opt-in: shared default off, pages do not hardcode it on, stored values win', () => {
  assert.equal(common.OPTION_DEFAULTS.musicbrainz, false, 'a fresh profile must not query MusicBrainz');
  for (const html of ['popup.html', 'dashboard.html']) {
    const line = read(html).split('\n').find((l) => l.includes('id="musicbrainz"'));
    assert.ok(line && !line.includes('checked'), `${html} leaves the musicbrainz checkbox at its (off) HTML default`);
  }
  // An explicitly stored preference is applied over the default, never reset by it.
  const els = {};
  for (const name of common.OPTION_DEFAULTS ? Object.keys(common.OPTION_DEFAULTS) : []) els[name] = makeElement('input');
  els.format = makeElement('select');
  const previous = global.document;
  global.document = { getElementById: (name) => els[name] };
  try {
    els.musicbrainz.checked = false;
    common.applySettings({ musicbrainz: true });
    assert.equal(els.musicbrainz.checked, true, 'a stored explicit opt-in is preserved');
    common.applySettings({});
    assert.equal(els.musicbrainz.checked, true, 'a load with no stored value does not touch the control');
  } finally { global.document = previous; }
});

test('focusKept restores focus only to the element that had it', () => {
  const el = makeElement('button');
  const other = makeElement('button');
  const previous = global.document;
  try {
    global.document = { activeElement: el };
    const restore = common.focusKept(el);
    restore();
    assert.equal(el._focused, true, 'the focused button gets its focus back after being re-enabled');
    el._focused = false;
    global.document = { activeElement: other };
    common.focusKept(el)();
    assert.equal(el._focused, false, 'a button that never had focus is not focused');
    el.isConnected = false;
    global.document = { activeElement: el };
    common.focusKept(el)();
    assert.equal(el._focused, false, 'a removed button is not focused');
  } finally { global.document = previous; }
});

// ---- BMD 3.0 player service (Prompt 6) -------------------------------------
function fakeAudio() {
  const handlers = {};
  return {
    src: '', currentTime: 0, duration: 180, volume: 1, playCalls: 0, pauseCalls: 0,
    addEventListener(event, fn) { (handlers[event] ||= []).push(fn); },
    emit(event) { (handlers[event] || []).forEach((fn) => fn()); },
    play() { this.playCalls++; this.emit('play'); return Promise.resolve(); },
    pause() { this.pauseCalls++; this.emit('pause'); },
    load() {},
  };
}
function fakeStorage(initial = {}) {
  const data = {...initial};
  return { data,
    async get(key) { return {[key]: data[key]}; },
    async set(values) { Object.assign(data, values); } };
}
function makePlayer({audio = fakeAudio(), stored} = {}) {
  const broadcasts = [], states = [], errors = [];
  let sessionCalls = 0;
  const player = common.createPlayer({
    rpc: async (method) => {
      if (method === 'media.session') { sessionCalls++; return {base_url: 'http://127.0.0.1:9', token: 'tok' + sessionCalls}; }
      return {};
    },
    storage: fakeStorage(stored ? {'bmd.player': stored} : {}),
    sessionStorage: fakeStorage(),
    broadcast: (m) => broadcasts.push(m),
    createAudio: () => audio,
    onState: (s) => states.push(s),
    onError: (e) => errors.push(e),
    mediaSession: null,
  });
  return {player, audio, broadcasts, states, errors, sessionCalls: () => sessionCalls};
}
const QUEUE = [
  {id: 'a'.repeat(32), title: 'One', artist: 'A', duration_sec: 100},
  {id: 'b'.repeat(32), title: 'Two', artist: 'B', duration_sec: 120},
  {id: 'c'.repeat(32), title: 'Three', artist: 'C', duration_sec: 90},
];

test('player play streams via the media session URL and persists state', async () => {
  const {player, audio, broadcasts} = makePlayer();
  await player.init();
  await player.play(QUEUE[0], QUEUE, 0, 'Library');
  assert.equal(audio.src, `http://127.0.0.1:9/media/${QUEUE[0].id}?t=tok1`);
  assert.equal(player.getState().playing, true);
  assert.equal(player.getState().track_id, QUEUE[0].id);
  assert.ok(broadcasts.some((m) => m.type === 'BMD_PLAYER' && m.action === 'state'));
  assert.equal(audio.playCalls, 1);
});

test('player ended advances the queue; repeat-one replays; shuffle avoids current', async () => {
  const {player, audio} = makePlayer();
  await player.init();
  await player.play(QUEUE[0], QUEUE, 0);
  audio.emit('ended');
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert.equal(player.getState().index, 1, 'ended advanced to the next track');
  await player.setRepeat('one');
  const before = audio.playCalls;
  audio.emit('ended');
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert.equal(player.getState().index, 1, 'repeat-one stays on the track');
  assert.ok(audio.playCalls > before, 'repeat-one replayed');
  await player.setRepeat('off');
  await player.setShuffle(true);
  const current = player.getState().index;
  audio.emit('ended');
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert.notEqual(player.getState().index, current, 'shuffle moved to a different track');
});

test('player toggle pauses and resumes the owned element', async () => {
  const {player, audio} = makePlayer();
  await player.init();
  await player.play(QUEUE[0], QUEUE, 0);
  await player.toggle();
  assert.equal(audio.pauseCalls, 1);
  assert.equal(player.getState().playing, false);
  await player.toggle();
  assert.equal(player.getState().playing, true);
});

test('player audio error re-sessions once, then surfaces an error', async () => {
  const {player, audio, errors, sessionCalls} = makePlayer();
  await player.init();
  await player.play(QUEUE[0], QUEUE, 0);
  assert.equal(sessionCalls(), 1);
  audio.emit('error');
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert.equal(sessionCalls(), 2, 'a fresh media session was minted after the error');
  audio.emit('error');
  await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r)); await new Promise((r) => setImmediate(r));
  assert.equal(errors.length, 1, 'a second failure surfaces instead of looping');
});

test('player resume restores paused position from storage', async () => {
  const stored = {track_id: QUEUE[1].id, title: 'Two', artist: 'B', queue: QUEUE, index: 1,
    playing: false, position: 42, volume: 0.5, repeat: 'off', shuffle: false, context_label: 'Library'};
  const {player, audio} = makePlayer({stored});
  await player.init();
  assert.equal(player.getState().position, 42);
  assert.equal(player.getState().track_id, QUEUE[1].id);
  await player.toggle();
  assert.ok(audio.src.includes(QUEUE[1].id), 'resume loads the stored track');
  assert.ok(audio.playCalls >= 1, 'resume plays on toggle');
});

test('non-owner surfaces broadcast controls instead of touching audio', async () => {
  const {player, audio, broadcasts} = makePlayer();
  await player.init();
  await player.seek(30);
  assert.equal(audio.currentTime, 0, 'no element was created or driven');
  assert.ok(broadcasts.some((m) => m.action === 'seek' && m.position === 30));
});

test('player init normalises a stale playing state from a dead owner', async () => {
  const stored = {track_id: QUEUE[0].id, title: 'One', queue: QUEUE, index: 0,
    playing: true, position: 10, volume: 1, owner: 'someone-else', owner_at: Date.now() - 60000};
  const {player} = makePlayer({stored});
  await player.init();
  assert.equal(player.getState().playing, false, 'stale playing=true is normalised to paused on init');
});
