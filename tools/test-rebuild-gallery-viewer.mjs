import {createRequire} from 'node:module';
import fs from 'node:fs';
import vm from 'node:vm';

const require = createRequire(import.meta.url);
const path = '../src/modules/pages/static/pages/public_gallery.js';
const state = require(path);
const source = fs.readFileSync(new URL(path, import.meta.url), 'utf8');
const equal = (actual, expected, label) => {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) throw new Error(label);
};

equal(state.nextIndex(0, -1, 4), 3, 'previous-wrap');
equal(state.nextIndex(3, 1, 4), 0, 'next-wrap');
equal(state.nextIndex(2, 0, 4), 2, 'identity');
equal(state.formatCounter(0, 4), ['01', '04'], 'first-counter');
equal(state.formatCounter(31, 32), ['32', '32'], 'last-counter');
for (const args of [[0, 1, 0], [0.5, 1, 2], [0, 1.5, 2]]) {
  let failed = false;
  try { state.nextIndex(...args); } catch (error) { failed = error instanceof TypeError; }
  if (!failed) throw new Error('invalid-state-open');
}
for (const forbidden of [
  'fetch(', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'localStorage',
  'sessionStorage', 'eval(', 'innerHTML', 'insertAdjacentHTML', 'import(',
]) {
  if (source.includes(forbidden)) throw new Error('forbidden:' + forbidden);
}
for (const required of [
  '[data-gallery-dialog]', '[data-gallery-open]', '[data-gallery-photo]',
  '[data-gallery-thumb]', '[data-gallery-prev]', '[data-gallery-next]',
  '[data-gallery-close]', "event.key === 'ArrowLeft'", "event.key === 'ArrowRight'",
  "dialog.addEventListener('cancel'", 'trigger.focus()',
]) {
  if (!source.includes(required)) throw new Error('missing:' + required);
}

class FakeElement {
  constructor(attributes = {}) {
    this.attributes = new Map(Object.entries(attributes));
    this.listeners = new Map();
    this.hidden = false;
    this.open = false;
    this.focused = false;
    this.children = [];
    this.textContent = '';
  }
  addEventListener(type, handler) { this.listeners.set(type, handler); }
  dispatch(type, event = {}) {
    const value = {
      target: this,
      key: undefined,
      defaultPrevented: false,
      preventDefault() { this.defaultPrevented = true; },
      ...event,
    };
    const handler = this.listeners.get(type);
    if (handler) handler(value);
    return value;
  }
  getAttribute(name) { return this.attributes.has(name) ? this.attributes.get(name) : null; }
  setAttribute(name, value) {
    this.attributes.set(name, String(value));
    if (name === 'open') this.open = true;
  }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  focus() { this.focused = true; }
  scrollIntoView() { this.scrolled = true; }
  showModal() { this.open = true; }
  close() { this.open = false; }
}

function makeViewer(length, openerIndex) {
  const opener = new FakeElement({'data-gallery-open': String(openerIndex)});
  const dialog = new FakeElement();
  const photos = Array.from({length}, () => new FakeElement());
  const thumbs = Array.from({length}, () => new FakeElement());
  const counter = new FakeElement();
  const close = new FakeElement();
  const previous = new FakeElement();
  const next = new FakeElement();
  dialog.querySelectorAll = selector => selector === '[data-gallery-photo]' ? photos
    : selector === '[data-gallery-thumb]' ? thumbs : [];
  dialog.querySelector = selector => ({
    '.es-gallery-counter': counter,
    '[data-gallery-close]': close,
    '[data-gallery-prev]': previous,
    '[data-gallery-next]': next,
  })[selector] || null;
  const viewer = {
    querySelector: selector => selector === '[data-gallery-dialog]' ? dialog : null,
    querySelectorAll: selector => selector === '[data-gallery-open]' ? [opener] : [],
  };
  return {viewer, opener, dialog, photos, thumbs, counter, close, previous, next};
}

const first = makeViewer(2, 0);
const second = makeViewer(3, 1);
const invalid = makeViewer(2, 9);
const fakeDocument = {
  querySelectorAll: selector => selector === '[data-gallery-viewer]'
    ? [first.viewer, second.viewer, invalid.viewer] : [],
  createElement: () => new FakeElement(),
  createTextNode: text => ({textContent: text}),
};
vm.runInNewContext(source, {window: {document: fakeDocument}, globalThis: {}});

const firstClick = first.opener.dispatch('click');
equal(firstClick.defaultPrevented, true, 'first-click-prevented');
equal([first.dialog.open, second.dialog.open], [true, false], 'first-dialog-only');
equal(first.photos.map(photo => photo.hidden), [false, true], 'first-photo-state');
first.close.dispatch('click');
equal([first.dialog.open, first.opener.focused], [false, true], 'close-focus-restore');

const secondClick = second.opener.dispatch('click');
equal(secondClick.defaultPrevented, true, 'second-click-prevented');
equal([first.dialog.open, second.dialog.open], [false, true], 'second-dialog-only');
equal(second.photos.map(photo => photo.hidden), [true, false, true], 'second-photo-state');
const escape = second.dialog.dispatch('cancel');
equal([escape.defaultPrevented, second.dialog.open, second.opener.focused],
  [true, false, true], 'escape-focus-restore');

const invalidClick = invalid.opener.dispatch('click');
equal([invalidClick.defaultPrevented, invalid.dialog.open], [false, false],
  'invalid-button-does-not-open');

console.log(JSON.stringify({schema: 'estakada.rebuild-gallery-viewer-test-v2', status: 'pass', cases: 17}));
