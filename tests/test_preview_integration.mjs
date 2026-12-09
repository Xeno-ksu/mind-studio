import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import test from 'node:test';
import vm from 'node:vm';

const require = createRequire(import.meta.url);
const Links = require('../static/link-import.js');
const Preview = require('../static/youtube-preview.js');
const app = await readFile(new URL('../static/app.js', import.meta.url), 'utf8');
const index = await readFile(new URL('../static/index.html', import.meta.url), 'utf8');
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const decode = value => value.replace(/&(amp|lt|gt|quot|#39);/g, (_, entity) => ({amp:'&',lt:'<',gt:'>',quot:'"','#39':"'"}[entity]));
const source = (begin, end) => {
  const start = app.indexOf(begin), stop = app.indexOf(end, start + begin.length);
  assert.ok(start >= 0 && stop > start, `Actual app code for ${begin} exists`);
  return app.slice(start, stop);
};
const patchCode = source('function patchView(html)', 'async function loadRoute()');
const sourcePreviewCode = source('function renderJobSourcePreview(job)', 'function renderJob()');
const mediaCode = app.split('\n').find(line => line.startsWith('const mediaUrl ='));
const renderCode = app.split('\n').find(line => line.startsWith('function render(){'));
const analysisOptionsCode = source('function analysisOptions(', 'function renderStudio()');
const studioCode = app.split('\n').find(line => line.startsWith('function renderStudio(){'));

// Only the DOM operations used by patchView are implemented. Disconnect counts
// catch remove/reinsert attempts even when a final identity check would pass.
class Node {
  constructor(tag = 'div') {this.tagName = tag; this.dataset = {}; this.childNodes = []; this.parent = null; this.id = ''; this.isConnected = false; this.disconnects = 0;}
  connect(value) {
    if (this.isConnected && !value) this.disconnects++;
    this.isConnected = value;
    for (const child of this.childNodes) child.connect(value);
  }
  append(...children) {
    for (const child of children) {
      child.remove(); child.parent = this; this.childNodes.push(child); child.connect(this.isConnected);
    }
  }
  remove() {
    if (this.parent) this.parent.childNodes = this.parent.childNodes.filter(child => child !== this);
    this.parent = null; this.connect(false);
  }
  before(node) {
    const parent = this.parent;
    node.remove(); node.parent = parent;
    parent.childNodes.splice(parent.childNodes.indexOf(this), 0, node);
    node.connect(parent.isConnected);
  }
  replaceChildren(...children) {
    for (const child of [...this.childNodes]) child.remove();
    this.append(...children);
  }
  querySelector(selector) {
    return this.childNodes.find(child => child.id === selector.slice(1)) || this.childNodes.map(child => child.querySelector(selector)).find(Boolean) || null;
  }
  set innerHTML(html) {this.replaceChildren(...parse(html).childNodes);}
}

// Fixtures use a deliberately small HTML vocabulary; metadata markup is not
// executed and no browser, network, account, or media decoder is involved.
function parse(html) {
  const root = new Node('fragment'), stack = [root];
  for (const token of html.match(/<[^>]+>|[^<]+/g) || []) {
    if (token.startsWith('</')) {stack.pop(); continue;}
    if (!token.startsWith('<')) {
      const text = new Node('text'); text.text = token; stack.at(-1).append(text); continue;
    }
    const tag = /^<([a-z0-9-]+)/i.exec(token)?.[1];
    if (!tag) continue;
    const node = new Node(tag);
    for (const match of token.matchAll(/\s([a-z0-9-]+)="([^"]*)"/gi)) {
      if (match[1] === 'id') node.id = decode(match[2]);
      if (match[1].startsWith('data-')) node.dataset[match[1].slice(5).replace(/-([a-z])/g, (_, char) => char.toUpperCase())] = decode(match[2]);
    }
    stack.at(-1).append(node);
    if (!['input','img','br','hr'].includes(tag)) stack.push(node);
  }
  return root;
}

function harness() {
  const view = new Node(); view.id = 'view'; view.connect(true);
  const state = {view: 'job', job: {id: 'a'.repeat(32)}};
  const mounted = [], calls = {unmount: 0, mount: 0};
  const preview = {
    unmountAll() {calls.unmount++; for (const controller of mounted) controller.disposed = true;},
    mountAll() {calls.mount++; for (const controller of mounted) if (!controller.node.isConnected) controller.disposed = true;},
  };
  let html = '';
  const ctx = vm.createContext({
    S: state, URL, location: {origin: 'http://127.0.0.1:8765'}, esc, MindCutLinks: Links,
    $: selector => selector === '#view' ? view : view.querySelector(selector),
    $$: () => [],
    document: {createElement(tag) {assert.equal(tag, 'template'); return {content: null, set innerHTML(value) {this.content = parse(value);}};}},
    MindCutPreview: preview, updateChrome() {}, hydrateIcons() {}, bindLocal() {},
    renderJob: () => html, renderSettings: () => html,
  });
  vm.runInContext(`${mediaCode}\n${sourcePreviewCode}\n${patchCode}\n${renderCode}\nglobalThis.subject={render,renderLoading,renderJobSourcePreview};`, ctx);
  function jobHtml({id = state.job.id, url = 'https://youtu.be/dQw4w9WgXcQ', local = '', progress = 'ingest'} = {}) {
    const sourcePreview = ctx.subject.renderJobSourcePreview({source_type: 'url', source_url: url, source_video_url: local});
    return `<div id="job-screen" data-job-id="${id}"><div id="job-heading"><h1>${progress}</h1></div>${sourcePreview}<div id="job-live-content"><p>${progress}</p></div></div>`;
  }
  function render(options = {}) {html = jobHtml(options); ctx.subject.render();}
  function attachPlayer() {
    const node = view.querySelector('#job-source-preview'), player = new Node('iframe');
    node.append(player);
    const controller = {node, player, disposed: false}; mounted.push(controller);
    return controller;
  }
  return {ctx, state, view, calls, render, attachPlayer, setHTML(value) {html = value;}};
}

test('same-job status renders keep the preview and player continuously connected', () => {
  const h = harness();
  h.render();
  const active = h.attachPlayer(), screen = h.view.querySelector('#job-screen');
  const unmounts = h.calls.unmount;
  for (const progress of ['transcribe', 'scout', 'prepare', 'review']) {
    h.render({progress, local: `/api/jobs/${h.state.job.id}/media/source.mp4`});
    assert.equal(h.view.querySelector('#job-screen'), screen);
    assert.equal(h.view.querySelector('#job-source-preview'), active.node);
    assert.equal(active.node.childNodes[0], active.player);
    assert.equal(active.node.isConnected, true);
    assert.equal(active.player.isConnected, true);
    assert.equal(active.node.disconnects, 0);
    assert.equal(active.player.disconnects, 0);
    assert.equal(active.disposed, false);
  }
  assert.equal(h.calls.unmount, unmounts);
  assert.equal(h.calls.mount, 5);
  assert.equal(active.node.dataset.localVideoUrl, `http://127.0.0.1:8765/api/jobs/${h.state.job.id}/media/source.mp4`);
  assert.equal(Preview.localMediaUrl(active.node.dataset.localVideoUrl, 'http://127.0.0.1:8765'), `/api/jobs/${h.state.job.id}/media/source.mp4`);
});

test('same-video URL variants preserve the preview while a different source replaces it', () => {
  const h = harness(); h.render();
  const active = h.attachPlayer();
  h.render({url: 'https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=48&list=PL_test'});
  assert.equal(h.view.querySelector('#job-source-preview'), active.node);
  assert.equal(active.player.disconnects, 0);
  h.render({url: 'https://youtu.be/abcdefghijk'});
  const replacement = h.view.querySelector('#job-source-preview');
  assert.notEqual(replacement, active.node);
  assert.equal(replacement.dataset.sourceUrl, 'https://www.youtube.com/watch?v=abcdefghijk');
  assert.equal(active.node.isConnected, false);
  assert.equal(active.player.isConnected, false);
  assert.equal(active.disposed, true, 'render calls mountAll to clean up removed source controllers');
});

test('switching jobs or leaving the job stops old preview controllers', () => {
  for (const destination of ['different-job', 'settings', 'loading']) {
    const h = harness(); h.render();
    const active = h.attachPlayer(), unmounts = h.calls.unmount;
    if (destination === 'different-job') {h.state.job.id = 'b'.repeat(32); h.render();}
    if (destination === 'settings') {h.state.view = 'settings'; h.setHTML('<div id="settings">Settings</div>'); h.ctx.subject.render();}
    if (destination === 'loading') h.ctx.subject.renderLoading('Opening another project');
    assert.equal(active.disposed, true, destination);
    assert.equal(active.node.isConnected, false, destination);
    assert.equal(active.player.isConnected, false, destination);
    assert.equal(h.calls.unmount, unmounts + 1, destination);
  }
});

test('preview appears or disappears without replacing the active job shell', () => {
  const h = harness(); h.render({url: 'https://example.com/video.mp4'});
  const screen = h.view.querySelector('#job-screen');
  assert.equal(h.view.querySelector('#job-source-preview'), null);
  h.render();
  const active = h.attachPlayer();
  assert.equal(h.view.querySelector('#job-screen'), screen);
  h.render({url: 'https://example.com/video.mp4'});
  assert.equal(h.view.querySelector('#job-screen'), screen);
  assert.equal(h.view.querySelector('#job-source-preview'), null);
  assert.equal(active.disposed, true);
});

test('job source markup keeps valid local media and omits unsafe or non-YouTube links', () => {
  const h = harness(), render = h.ctx.subject.renderJobSourcePreview;
  const job = {source_type: 'url', source_url: 'https://youtu.be/dQw4w9WgXcQ', source_video_url: '/api/jobs/' + 'a'.repeat(32) + '/media/source%20video.mp4'};
  let node = parse(render(job)).querySelector('#job-source-preview');
  assert.equal(Preview.localMediaUrl(node.dataset.localVideoUrl, 'http://127.0.0.1:8765'), job.source_video_url);
  node = parse(render({...job, source_video_url: 'https://external.invalid/source.mp4'})).querySelector('#job-source-preview');
  assert.equal(node.dataset.localVideoUrl, '');
  assert.equal(render({...job, source_type: 'upload'}), '');
  assert.equal(render({...job, source_url: 'https://youtube.com.evil.invalid/watch?v=dQw4w9WgXcQ'}), '');
  assert.equal(render({...job, source_url: null}), '');
});

test('Studio wires the URL field to preview and loads scripts in dependency order', () => {
  const ctx = vm.createContext({
    S: {sourceTab: 'url', newSettings: {clip_count: 3, min_duration: 20, max_duration: 60}, jobs: [], newUrl: '', newName: ''},
    esc, icon: () => '', readinessStrip: () => '', renderStyleArt: () => '', createButtonText: () => 'Import',
    Workstation: {heading: () => '', studioActivity: () => ''},
  });
  vm.runInContext(`${analysisOptionsCode}\n${studioCode}\nglobalThis.subject=renderStudio;`, ctx);
  const markup = ctx.subject();
  assert.match(markup, /id="source-url"/);
  assert.match(markup, /data-youtube-preview data-preview-input="source-url"/);
  ctx.S.sourceTab = 'upload';
  assert.doesNotMatch(ctx.subject(), /data-youtube-preview/);
  const scripts = [...index.matchAll(/<script\s+defer\s+src="([^"]+)"/g)].map(match => match[1]);
  const linkIndex = scripts.findIndex(path => path.includes('/link-import.js'));
  const previewIndex = scripts.findIndex(path => path.includes('/youtube-preview.js'));
  const appIndex = scripts.findIndex(path => path.includes('/app.js'));
  assert.ok(linkIndex >= 0 && previewIndex > linkIndex && appIndex > previewIndex);
});
