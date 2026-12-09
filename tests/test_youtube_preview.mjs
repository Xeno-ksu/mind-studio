import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const Preview = require('../static/youtube-preview.js');
const ID = 'dQw4w9WgXcQ';
const ID2 = 'abcdefghijk';
const link = id => `https://www.youtube.com/watch?v=${id}`;
const details = (id = ID, title = 'A useful video') => ({ok: true, video_id: id, title, channel: 'Creator'});
const settle = () => new Promise(resolve => setImmediate(resolve));

function sessionHarness(request) {
  const timers = new Map(), states = [], requests = [];
  let timerId = 0, clock = 0;
  const session = Preview.createSession({
    cache: new Map(), onState: state => states.push(state), now: () => clock,
    schedule: (fn, delay) => {timers.set(++timerId, {fn, at: clock + delay}); return timerId;},
    cancel: id => timers.delete(id),
    request: (url, {signal}) => {
      requests.push({url, signal});
      return request ? request(url, signal) : Promise.resolve(details(new URL(url).searchParams.get('v')));
    },
  });
  return {
    session, states, requests, timers,
    async advance(ms) {
      clock += ms;
      for (const [id, timer] of [...timers]) if (timer.at <= clock) {timers.delete(id); timer.fn();}
      await settle();
    },
  };
}

test('typing is debounced and only a canonical YouTube video reaches the API', async () => {
  const h = sessionHarness();
  h.session.setUrl('https://www.youtube.com/watch?v=');
  await h.advance(400);
  assert.equal(h.requests.length, 0);
  assert.equal(h.session.getState().phase, 'invalid');
  h.session.setUrl(`https://youtu.be/${ID}?list=PL_test&t=55`);
  await h.advance(399);
  assert.equal(h.requests.length, 0);
  await h.advance(1);
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].url, link(ID));
  assert.equal(h.session.getState().phase, 'ready');
  h.session.dispose();
});

test('invalid, credential, lookalike, and non-video sources never request metadata', async () => {
  const h = sessionHarness();
  for (const url of ['https://127.0.0.1/', 'file:///secret', `https://youtube.com.evil.invalid/watch?v=${ID}`,
    `https://user:secret@youtube.com/watch?v=${ID}`, 'https://youtube.com/playlist?list=x']) {
    h.session.setUrl(url, {immediate: true});
  }
  await h.advance(1000);
  assert.equal(h.requests.length, 0);
  h.session.dispose();
});

test('late responses cannot overwrite a newer link, even if transport ignores abort', async () => {
  const gates = [];
  const h = sessionHarness(() => new Promise(resolve => gates.push(resolve)));
  h.session.setUrl(link(ID), {immediate: true});
  h.session.setUrl(link(ID2), {immediate: true});
  assert.equal(h.requests[0].signal.aborted, true);
  gates[1](details(ID2, 'New link'));
  await settle();
  gates[0](details(ID, 'Stale link'));
  await settle();
  assert.equal(h.session.getState().video.videoId, ID2);
  assert.equal(h.session.getState().title, 'New link');
  h.session.dispose();
});

test('clearing a link or navigating away aborts pending work and prevents late rendering', async () => {
  for (const operation of ['clear', 'dispose']) {
    let finish;
    const h = sessionHarness(() => new Promise(resolve => {finish = resolve;}));
    h.session.setUrl(link(ID), {immediate: true});
    if (operation === 'clear') h.session.setUrl('');
    else h.session.dispose();
    const rendered = h.states.length;
    finish(details());
    await settle();
    assert.equal(h.requests[0].signal.aborted, true);
    assert.equal(h.states.length, rendered);
    assert.equal(h.timers.size, 0);
    h.session.dispose();
  }
});

test('repeated same-video mounts reuse metadata and explicit retry refreshes it', async () => {
  const h = sessionHarness();
  h.session.setUrl(link(ID), {immediate: true});
  await settle();
  h.session.setUrl(`https://youtu.be/${ID}`, {immediate: true});
  assert.equal(h.requests.length, 1);
  h.session.setUrl('');
  h.session.setUrl(link(ID), {immediate: true});
  assert.equal(h.requests.length, 1);
  h.session.setUrl(link(ID), {immediate: true, force: true});
  await settle();
  assert.equal(h.requests.length, 2);
  h.session.dispose();
});

test('network failures, mismatched responses, and timeouts retain a usable link', async () => {
  for (const request of [() => Promise.reject(new Error('offline')), () => Promise.resolve(details(ID2)), () => new Promise(() => {})]) {
    const h = sessionHarness(request);
    h.session.setUrl(link(ID), {immediate: true});
    await settle();
    await h.advance(12000);
    const state = h.session.getState();
    assert.equal(state.phase, 'unavailable');
    assert.equal(state.video.url, link(ID));
    assert.match(state.message, /still try importing/);
    h.session.dispose();
  }
});

test('local video playback only accepts this app’s media routes', () => {
  const origin = 'http://127.0.0.1:8765';
  const media = `/api/jobs/${'a'.repeat(32)}/media/source.mp4`;
  assert.equal(Preview.localMediaUrl(media, origin), media);
  assert.equal(Preview.localMediaUrl(origin + media, origin), media);
  for (const value of ['https://example.com' + media, 'file:///source.mp4', '//evil.invalid' + media,
    '/api/settings', media + '?token=secret', media + '#x', media.replace('source.mp4', '%2Fsecret'),
    media.replace('source.mp4', '..'), media.replace('source.mp4', 'bad%00.mp4')]) {
    assert.equal(Preview.localMediaUrl(value, origin), '', value);
  }
});

// Deliberately no innerHTML support: externally supplied metadata must be text.
class Element {
  constructor(tag, doc) {
    this.tagName = tag.toUpperCase(); this.ownerDocument = doc; this.children = []; this.attrs = {};
    this.listeners = new Map(); this.dataset = {}; this.className = ''; this.value = ''; this.isConnected = true;
    this.classList = {
      add: name => {this.className = [...new Set([...this.className.split(' '), name])].join(' ').trim();},
      remove: name => {this.className = this.className.split(' ').filter(value => value !== name).join(' ');},
    };
  }
  set innerHTML(_) {throw new Error('Metadata must never use innerHTML');}
  setAttribute(key, value) {this.attrs[key] = value;}
  removeAttribute(key) {delete this.attrs[key]; if (key === 'src') this.src = '';}
  append(...nodes) {for (const node of nodes) {node.parent = this; this.children.push(node);}}
  replaceChildren(...nodes) {this.children = []; this.append(...nodes);}
  remove() {if (this.parent) this.parent.children = this.parent.children.filter(node => node !== this); this.isConnected = false;}
  addEventListener(name, fn) {if (!this.listeners.has(name)) this.listeners.set(name, new Set()); this.listeners.get(name).add(fn);}
  removeEventListener(name, fn) {this.listeners.get(name)?.delete(fn);}
  fire(name) {for (const fn of this.listeners.get(name) || []) fn({target: this});}
  pause() {this.paused = true;}
  load() {this.loadCount = (this.loadCount || 0) + 1;}
  focus() {this.focused = true;}
  find(className) {return this.className.split(' ').includes(className) ? this : this.children.map(child => child.find(className)).find(Boolean);}
  tags(tag) {return [...(this.tagName === tag.toUpperCase() ? [this] : []), ...this.children.flatMap(child => child.tags(tag))];}
}

function dom() {
  Preview.cleanup();
  globalThis.location = {origin: 'http://127.0.0.1:8765'};
  const containers = [], inputs = new Map();
  const doc = {
    createElement: tag => new Element(tag, doc),
    querySelectorAll: () => containers,
    getElementById: id => inputs.get(id),
  };
  const container = new Element('div', doc);
  containers.push(container);
  return {container, doc, inputs};
}

test('title/channel stay text and embedded playback is created only on a click', async () => {
  const {container} = dom();
  const id = 'preview0001';
  const title = '<img src=x onerror=alert(1)>';
  const controller = Preview.mount(container, {url: link(id), request: async () => ({...details(id, title), channel: '<script>bad</script>'})});
  await settle();
  assert.equal(container.find('yt-preview-title').textContent, title);
  assert.equal(container.find('yt-preview-channel').textContent, '<script>bad</script>');
  assert.equal(container.tags('iframe').length, 0);
  assert.equal(container.tags('video').length, 0);
  const watch = container.find('yt-preview-link');
  assert.equal(watch.href, link(id));
  assert.equal(watch.rel, 'noopener noreferrer');
  container.find('yt-preview-play').fire('click');
  const iframe = container.tags('iframe')[0];
  assert.equal(iframe.src, `https://www.youtube-nocookie.com/embed/${id}?autoplay=0&rel=0&playsinline=1`);
  assert.equal(iframe.attrs.referrerpolicy, 'strict-origin-when-cross-origin');
  assert.equal(controller.hasActivePlayer(), true);
  controller.dispose();
  assert.equal(iframe.src, '');
});

test('local source arriving during an open preview does not replace its player', async () => {
  const {container} = dom();
  const id = 'preview0002';
  const controller = Preview.mount(container, {url: link(id), request: async () => details(id)});
  await settle();
  container.find('yt-preview-play').fire('click');
  const iframe = container.tags('iframe')[0];
  const localVideoUrl = `/api/jobs/${'a'.repeat(32)}/media/source.mp4`;
  const same = Preview.mount(container, {url: link(id), localVideoUrl});
  assert.equal(same, controller);
  assert.equal(container.tags('iframe')[0], iframe);
  assert.equal(container.tags('video').length, 0);
  assert.match(container.find('yt-preview-status').textContent, /local copy/);
  container.find('yt-preview-close').fire('click');
  container.find('yt-preview-play').fire('click');
  assert.equal(container.tags('iframe').length, 0);
  const video = container.tags('video')[0];
  assert.equal(video.src, localVideoUrl);
  assert.equal(video.controls, true);
  assert.equal(video.autoplay, undefined);
  assert.equal(video.preload, 'metadata');
  Preview.cleanup();
  assert.equal(video.paused, true);
  assert.equal(video.src, '');
});

test('mountAll binds programmatic input changes and disposes disconnected containers', async () => {
  const {container, doc, inputs} = dom();
  container.dataset.previewInput = 'source-url';
  const input = new Element('input', doc);
  inputs.set('source-url', input);
  const originalFetch = globalThis.fetch;
  const requests = [];
  globalThis.fetch = async (url, options) => {requests.push({url, options}); return {ok: true, json: async () => details('preview0003')};};
  try {
    Preview.mountAll(doc);
    assert.equal(container.hidden, true);
    input.value = link('preview0003');
    input.fire('input');
    input.fire('change');
    await settle();
    assert.equal(container.hidden, false);
    assert.equal(requests.length, 1);
    assert.equal(requests[0].url, `/api/youtube/preview?url=${encodeURIComponent(input.value)}`);
    assert.equal(requests[0].options.credentials, 'same-origin');
    Preview.mountAll(doc);
    assert.equal(input.listeners.get('input').size, 1);
    assert.equal(requests.length, 1);
    container.isConnected = false;
    doc.querySelectorAll = () => [];
    Preview.mountAll(doc);
    assert.equal(input.listeners.get('input').size, 0);
    assert.equal(input.listeners.get('change').size, 0);
  } finally {Preview.cleanup(); globalThis.fetch = originalFetch;}
});

test('changing a source removes the old iframe and its title before details resolve', async () => {
  const {container} = dom();
  const controller = Preview.mount(container, {url: link('preview0004'), request: async url => details(new URL(url).searchParams.get('v'))});
  await settle();
  container.find('yt-preview-play').fire('click');
  const player = container.tags('iframe')[0];
  controller.update({url: link('preview0005')});
  assert.equal(player.src, '');
  assert.equal(container.tags('iframe').length, 0);
  assert.equal(container.find('yt-preview-title').textContent, 'YouTube video');
  await settle();
  Preview.cleanup();
});
