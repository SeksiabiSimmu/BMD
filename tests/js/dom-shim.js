'use strict';
// A tiny DOM shim used by popup.test.js and dashboard.test.js to load the real UI
// scripts (app/extension/popup.js, dashboard.js) in Node and drive them with events.
// It implements only the small slice of the DOM those two files actually use, so the
// tests exercise the real branching, validation, rendering and chrome-runtime contract
// rather than a hand-rolled stub of the logic.

function makeElement(tag) {
  const el = {
    tagName: String(tag || 'div').toUpperCase(),
    id: '',
    hidden: false,
    disabled: false,
    checked: false,
    indeterminate: false,
    type: '',
    title: '',
    value: '',
    className: '',
    dataset: {},
    children: [],
    parentNode: null,
    isConnected: true,
    _listeners: {},
    style: {},
    _text: '',
  };
  // textContent behaves like the DOM: setting it replaces children with a text node; reading it
  // concatenates the element's own text plus all descendant text. Tests read card text built via
  // append(), so the getter must aggregate descendants rather than return only _text.
  Object.defineProperty(el, 'textContent', {
    configurable: true,
    get() { return (el._text || '') + el.children.map((c) => c.textContent).join(''); },
    set(v) { el._text = String(v ?? ''); },
  });
  el.classList = {
    _set: new Set(),
    add(c) { this._set.add(c); },
    remove(c) { this._set.delete(c); },
    toggle(c, force) {
      const has = this._set.has(c);
      const next = force === undefined ? !has : !!force;
      if (next) this._set.add(c); else this._set.delete(c);
      return next;
    },
    contains(c) { return this._set.has(c); },
    toString() { return [...this._set].join(' '); },
  };
  // className assignment must sync the classList set, as in a real DOM:
  // production code sets className strings and queries by class.
  Object.defineProperty(el, 'className', {
    configurable: true,
    get() { return [...el.classList._set].join(' '); },
    set(v) { el.classList._set = new Set(String(v ?? '').split(/\s+/).filter(Boolean)); },
  });
  el.setAttribute = (name, value) => { el[name] = value; };
  el.focus = () => { el._focused = true; };
  el.getAttribute = (name) => el[name];
  el.removeAttribute = (name) => { delete el[name]; };
  Object.defineProperty(el, 'parentElement', { get: () => el.parentNode });
  const detach = (node) => {
    if (node.parentNode) {
      const at = node.parentNode.children.indexOf(node);
      if (at !== -1) node.parentNode.children.splice(at, 1);
      node.parentNode = null;
    }
  };
  const insert = (node, at) => { detach(node); node.parentNode = el; el.children.splice(at, 0, node); };
  el.append = (...nodes) => {
    for (const node of nodes) {
      if (node && typeof node === 'object') { detach(node); node.parentNode = el; el.children.push(node); }
    }
  };
  el.appendChild = (node) => { detach(node); node.parentNode = el; el.children.push(node); return node; };
  el.insertBefore = (node, ref) => { insert(node, ref ? el.children.indexOf(ref) : el.children.length); return node; };
  el.prepend = (...nodes) => { let at = 0; for (const node of nodes) if (node && typeof node === 'object') insert(node, at++); };
  el.after = (node) => { if (!el.parentNode) return; const i = el.parentNode.children.indexOf(el); el.parentNode.insertBefore(node, el.parentNode.children[i + 1] || null); };
  el.before = (node) => { if (el.parentNode) el.parentNode.insertBefore(node, el); };
  Object.defineProperty(el, 'innerHTML', {
    configurable: true,
    get() { return el._html || ''; },
    set(v) { el._html = String(v ?? ''); },
  });
  el.removeChild = (node) => {
    const i = el.children.indexOf(node);
    if (i !== -1) { el.children.splice(i, 1); node.parentNode = null; }
    return node;
  };
  el.remove = () => { if (el.parentNode) el.parentNode.removeChild(el); };
  el.replaceChildren = (...nodes) => {
    for (const child of el.children) if (child.parentNode === el) child.parentNode = null;
    el.children = [];
    el.append(...nodes);
  };
  el.addEventListener = (type, fn) => {
    (el._listeners[type] = el._listeners[type] || []).push(fn);
    if (type === 'click') el._click = fn;       // popup/dashboard only ever bind click
  };
  el.removeEventListener = () => {};
  // The scripts call el('checkHost').click() programmatically; mirror a real click.
  el.click = (event) => {
    const ev = { preventDefault() {}, stopPropagation() {}, ...event, target: el };
    return el._click ? el._click(ev) : undefined;
  };
  // Minimal open shadow root: its children are NOT light-DOM children of the host (so a document
  // getElementById sweep must not find them, matching real shadow encapsulation), and the root
  // answers its own getElementById the way the content script's Music placement needs.
  el.attachShadow = () => {
    if (el.shadowRoot) return el.shadowRoot;
    const root = makeElement('shadow-root');
    root.host = el;
    const find = (node, id) => {
      for (const child of node.children || []) {
        if (child.id === id) return child;
        const deeper = find(child, id);
        if (deeper) return deeper;
      }
      return null;
    };
    root.getElementById = (id) => find(root, id);
    el.shadowRoot = root;
    return root;
  };
  el.querySelectorAll = (sel) => {
    // Used for '.tab' / '.nav' / '.filter' class sweeps, 'input[type=checkbox]' and 'progress';
    // returns all descendants that match the class or the tag name.
    const out = [];
    const walk = (node) => {
      for (const child of node.children || []) {
        if (matches(child, sel)) out.push(child);
        walk(child);
      }
    };
    walk(el);
    return out;
  };
  el.querySelector = (sel) => el.querySelectorAll(sel)[0] || null;
  return el;
}
function matches(el, sel) {
  if (sel.startsWith('.')) return el.classList.contains(sel.slice(1));
  return el.tagName === sel.split('[')[0].toUpperCase();
}

// Build a document whose registry holds every id the UI scripts reference. Tab/nav/filter
// buttons are created standalone (the real HTML has no id on them, only class+data-*), so
// querySelectorAll('.tab'/'.nav'/'.filter') returns them and openTab()/page()/filter handlers
// bind as in the browser.
function buildDocument(ids, options = {}) {
  const byId = {};
  const floating = [];   // elements with no id (tab/nav/filter buttons) that querySelectorAll must see
  const document = {
    hidden: false,
    _visListeners: [],
    addEventListener: (type, fn) => { if (type === 'visibilitychange') document._visListeners.push(fn); },
    getElementById: (id) => byId[id],
    createElement: makeElement,
    querySelectorAll: (sel) => {
      const cls = sel.startsWith('.') ? sel.slice(1) : null;
      const out = [];
      const collect = (el) => { if (cls ? el.classList.contains(cls) : true) out.push(el); };
      for (const id of Object.keys(byId)) collect(byId[id]);
      for (const el of floating) collect(el);
      return out;
    },
  };
  for (const id of ids) { const el = makeElement('div'); el.id = id; byId[id] = el; }
  const wire = (list, key, cls) => {
    if (!list) return;
    for (const name of list) {
      const btn = makeElement('button');
      btn.dataset[key] = name;
      btn.classList.add(cls);
      floating.push(btn);
    }
  };
  wire(options.tabs, 'tab', 'tab');
  wire(options.nav, 'page', 'nav');
  wire(options.filters, 'filter', 'filter');
  // Convenience: look up a floating button by its dataset value.
  document.tab = (name) => floating.find((e) => e.classList.contains('tab') && e.dataset.tab === name);
  document.nav = (name) => floating.find((e) => e.classList.contains('nav') && e.dataset.page === name);
  document.filter = (name) => floating.find((e) => e.classList.contains('filter') && e.dataset.filter === name);
  // Trigger a click on a registered element, returning whatever the listener resolves to.
  document.click = async (id, event = {}) => {
    const el = byId[id];
    if (!el || !el._click) return undefined;
    let resolved;
    const ev = { preventDefault() {}, stopPropagation() {}, ...event, target: el };
    const maybe = el._click(ev);
    if (maybe && typeof maybe.then === 'function') resolved = await maybe;
    return resolved;
  };
  return { document, byId, floating };
}

module.exports = { makeElement, buildDocument };
