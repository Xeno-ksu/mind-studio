/* Link previews are optional: they never submit, block, or download an import. */
(function expose(root, factory) {
  const links = root.MindCutLinks || (typeof require === 'function' ? require('./link-import.js') : null);
  const api = factory(root, links);
  if (typeof module === 'object' && module.exports) module.exports = api;
  root.MindCutPreview = api;
})(typeof globalThis === 'object' ? globalThis : this, function createPreviewModule(root, links) {
  'use strict';

  const metadataCache = new Map();
  const mounted = new Map();
  const UNAVAILABLE = 'Video details are unavailable. You can still try importing the link or open it on YouTube.';
  const cleanText = (value, limit) => typeof value === 'string' ? value.replace(/\s+/g, ' ').trim().slice(0, limit) : '';

  async function fetchDetails(url, {signal}) {
    const response = await root.fetch(`/api/youtube/preview?url=${encodeURIComponent(url)}`, {
      signal, credentials: 'same-origin', cache: 'no-store', headers: {'Accept': 'application/json'},
    });
    if (!response.ok) throw new Error(UNAVAILABLE);
    return response.json();
  }

  // Separate request state from the DOM so stale responses and rapid edits are
  // deterministic. An aborted fetch is also guarded by a generation number.
  function createSession({request = fetchDetails, onState = () => {}, cache = metadataCache,
                          schedule = setTimeout, cancel = clearTimeout, now = Date.now} = {}) {
    let generation = 0, timer = null, timeout = null, controller = null, video = null, disposed = false;
    let state = {phase: 'empty', video: null};
    function emit(value) { state = value; onState(state); }
    function stop() {
      generation++;
      if (timer !== null) cancel(timer);
      if (timeout !== null) cancel(timeout);
      timer = timeout = null;
      if (controller) controller.abort();
      controller = null;
    }
    async function load(selected, token) {
      timer = null;
      const abort = new AbortController();
      controller = abort;
      let timedOut = false;
      timeout = schedule(() => {
        if (disposed || token !== generation) return;
        timedOut = true;
        abort.abort();
        controller = null;
        timeout = null;
        emit({phase: 'unavailable', video: selected, message: UNAVAILABLE});
      }, 12000);
      try {
        const data = await request(selected.url, {signal: abort.signal});
        if (disposed || token !== generation || abort.signal.aborted) return;
        const title = cleanText(data?.title, 300);
        if (!data?.ok || data.video_id !== selected.videoId || !title) {
          emit({phase: 'unavailable', video: selected, message: UNAVAILABLE});
          return;
        }
        const details = {title, channel: cleanText(data.channel, 160)};
        cache.delete(selected.videoId);
        cache.set(selected.videoId, {details, saved: now()});
        if (cache.size > 48) cache.delete(cache.keys().next().value);
        emit({phase: 'ready', video: selected, ...details});
      } catch (_error) {
        if (!disposed && token === generation && !timedOut) {
          emit({phase: 'unavailable', video: selected, message: UNAVAILABLE});
        }
      } finally {
        if (token === generation) {
          if (timeout !== null) cancel(timeout);
          timeout = null;
          controller = null;
        }
      }
    }
    function setUrl(raw, {immediate = false, force = false} = {}) {
      if (disposed) return;
      const value = typeof raw === 'string' ? raw.trim() : '';
      if (!value) { stop(); video = null; emit({phase: 'empty', video: null}); return; }
      let selected;
      try { selected = links.parseYouTubeUrl(value); }
      catch (error) { stop(); video = null; emit({phase: 'invalid', video: null, message: error.message}); return; }
      if (!force && video?.videoId === selected.videoId) {
        if (immediate && timer !== null) { cancel(timer); timer = null; void load(video, generation); }
        return;
      }
      stop();
      video = selected;
      if (force) cache.delete(video.videoId);
      const stored = cache.get(video.videoId);
      if (stored && now() - stored.saved < 300000) {
        emit({phase: 'ready', video, ...stored.details});
        return;
      }
      emit({phase: 'loading', video, message: 'Loading video details…'});
      const token = generation;
      if (immediate) void load(video, token);
      else timer = schedule(() => { void load(video, token); }, 400);
    }
    return {
      setUrl,
      getState: () => state,
      dispose() { if (!disposed) { disposed = true; stop(); } },
    };
  }

  // The only local playback source is a media route issued by this app. A
  // caller cannot make this widget embed a data URL, another origin, or a file.
  function localMediaUrl(value, origin = root.location?.origin) {
    if (typeof value !== 'string' || !value || !origin) return '';
    try {
      const url = new URL(value, origin);
      if (url.origin !== origin || url.username || url.password || url.search || url.hash) return '';
      const match = url.pathname.match(/^\/api\/jobs\/([a-f0-9]{32})\/media\/([^/]+)$/);
      if (!match) return '';
      const filename = decodeURIComponent(match[2]);
      if (!filename || filename === '.' || filename === '..' || /[/\\\u0000-\u001f\u007f]/.test(filename)) return '';
      return url.pathname;
    } catch { return ''; }
  }

  function mount(container, {url = '', input = null, localVideoUrl = '', request} = {}) {
    if (!container) return null;
    const previous = mounted.get(container);
    if (previous) { previous.update({url, input, localVideoUrl}); return previous; }
    const doc = container.ownerDocument || root.document;
    function element(tag, className, text) {
      const node = doc.createElement(tag);
      if (className) node.className = className;
      if (text) node.textContent = text;
      return node;
    }
    let current = null, activePlayer = null, localUrl = '', boundInput = null, alive = true;
    const frame = element('div', 'yt-preview-card');
    const media = element('div', 'yt-preview-media');
    const poster = element('img', 'yt-preview-poster');
    poster.alt = '';
    poster.loading = 'lazy';
    poster.referrerPolicy = 'no-referrer';
    const visualFallback = element('span', 'yt-preview-visual-fallback', 'YouTube');
    visualFallback.setAttribute('aria-hidden', 'true');
    const play = element('button', 'yt-preview-play', 'Preview video');
    play.type = 'button';
    const close = element('button', 'yt-preview-close', 'Close preview');
    close.type = 'button';
    close.hidden = true;
    const title = element('h3', 'yt-preview-title', 'YouTube video');
    const channel = element('p', 'yt-preview-channel');
    const status = element('p', 'yt-preview-status');
    status.setAttribute('role', 'status');
    status.setAttribute('aria-live', 'polite');
    const watch = element('a', 'yt-preview-link', 'Open on YouTube ↗');
    watch.target = '_blank';
    watch.rel = 'noopener noreferrer';
    const retry = element('button', 'yt-preview-retry', 'Retry details');
    retry.type = 'button';
    const actions = element('div', 'yt-preview-actions');
    actions.append(watch, retry, close);
    const info = element('div', 'yt-preview-info');
    info.append(title, channel, status, actions);
    media.append(visualFallback, poster, play);
    frame.append(media, info);
    const hint = element('p', 'yt-preview-hint');
    hint.setAttribute('role', 'status');
    container.classList.add('youtube-preview');
    container.replaceChildren(hint, frame);

    function stopPlayer() {
      if (activePlayer) {
        if (activePlayer.tagName === 'VIDEO') {
          activePlayer.pause();
          activePlayer.removeAttribute('src');
          activePlayer.load();
        } else activePlayer.removeAttribute('src');
        activePlayer.remove();
        activePlayer = null;
      }
      media.classList.remove('is-playing');
      close.hidden = true;
      play.hidden = false;
      poster.hidden = false;
    }
    function playbackNote() {
      if (activePlayer?.tagName === 'IFRAME') {
        return localUrl ? 'The imported video is ready. Close this preview and reopen it to play your local copy.'
          : 'If YouTube cannot play this video here, use Open on YouTube. Preview does not start the download.';
      }
      if (activePlayer?.tagName === 'VIDEO') return 'Previewing your imported source. Use the player controls to start playback.';
      if (localUrl) return 'Imported source ready to preview.';
      return 'Preview on YouTube, or import the link to work with a local copy.';
    }
    function updateStatus() {
      if (!current?.video) return;
      if (current.phase === 'loading') status.textContent = 'Loading video details…';
      else if (current.phase === 'unavailable' && !activePlayer && !localUrl) status.textContent = UNAVAILABLE;
      else status.textContent = playbackNote();
      retry.hidden = current.phase !== 'unavailable';
    }
    poster.addEventListener('error', () => { poster.hidden = true; });
    play.addEventListener('click', () => {
      if (!current?.video || activePlayer || !alive) return;
      if (localUrl) {
        activePlayer = element('video', 'yt-preview-player');
        activePlayer.controls = true;
        activePlayer.preload = 'metadata';
        activePlayer.playsInline = true;
        activePlayer.setAttribute('playsinline', '');
        activePlayer.src = localUrl;
        activePlayer.addEventListener('error', () => {
          if (alive) status.textContent = 'This local video could not be played. You can still open the original on YouTube.';
        });
      } else {
        activePlayer = element('iframe', 'yt-preview-player');
        activePlayer.src = `https://www.youtube-nocookie.com/embed/${current.video.videoId}?autoplay=0&rel=0&playsinline=1`;
        activePlayer.title = `YouTube preview: ${current.title || 'video'}`;
        activePlayer.setAttribute('referrerpolicy', 'strict-origin-when-cross-origin');
        activePlayer.setAttribute('allow', 'encrypted-media; picture-in-picture; fullscreen');
        activePlayer.setAttribute('allowfullscreen', '');
        activePlayer.addEventListener('error', () => {
          if (alive) status.textContent = 'YouTube could not load this preview. Use Open on YouTube to view the original.';
        });
      }
      media.append(activePlayer);
      media.classList.add('is-playing');
      play.hidden = poster.hidden = true;
      close.hidden = false;
      updateStatus();
    });
    close.addEventListener('click', () => { stopPlayer(); updateStatus(); play.focus(); });
    retry.addEventListener('click', () => {
      if (current?.video) session.setUrl(current.video.url, {immediate: true, force: true});
    });
    function render(state) {
      if (!alive) return;
      const changed = current?.video?.videoId !== state.video?.videoId;
      if (changed) stopPlayer();
      current = state;
      container.hidden = state.phase === 'empty';
      frame.hidden = !state.video;
      hint.hidden = state.phase !== 'invalid';
      hint.textContent = state.phase === 'invalid' ? `${state.message} Preview is optional.` : '';
      container.setAttribute('aria-busy', state.phase === 'loading' ? 'true' : 'false');
      if (!state.video) return;
      if (changed) {
        poster.hidden = false;
        poster.src = `https://i.ytimg.com/vi/${state.video.videoId}/hqdefault.jpg`;
      }
      title.textContent = state.title || 'YouTube video';
      channel.textContent = state.channel || '';
      channel.hidden = !state.channel;
      watch.href = state.video.url;
      updateStatus();
    }
    const session = createSession({onState: render, ...(request ? {request} : {})});
    function readInput() { if (boundInput) session.setUrl(boundInput.value); }
    function commitInput() { if (boundInput) session.setUrl(boundInput.value, {immediate: true}); }
    function update({url: nextUrl = '', input: nextInput = null, localVideoUrl: nextLocal = ''} = {}) {
      localUrl = localMediaUrl(nextLocal);
      if (boundInput !== nextInput) {
        if (boundInput) {
          boundInput.removeEventListener('input', readInput);
          boundInput.removeEventListener('change', commitInput);
        }
        boundInput = nextInput;
        if (boundInput) {
          boundInput.addEventListener('input', readInput);
          boundInput.addEventListener('change', commitInput);
        }
      }
      session.setUrl(boundInput ? boundInput.value : nextUrl, {immediate: !boundInput});
      updateStatus();
    }
    const api = {
      update,
      hasActivePlayer: () => !!activePlayer,
      dispose() {
        if (!alive) return;
        alive = false;
        session.dispose();
        if (boundInput) {
          boundInput.removeEventListener('input', readInput);
          boundInput.removeEventListener('change', commitInput);
        }
        stopPlayer();
        mounted.delete(container);
      },
    };
    mounted.set(container, api);
    update({url, input, localVideoUrl});
    return api;
  }

  function mountAll(scope = root.document) {
    if (!scope) return;
    for (const [container, controller] of mounted) {
      if (!container.isConnected) controller.dispose();
    }
    for (const container of scope.querySelectorAll('[data-youtube-preview]')) {
      const inputId = container.dataset.previewInput;
      mount(container, {
        input: inputId ? (container.ownerDocument || scope).getElementById(inputId) : null,
        url: container.dataset.sourceUrl || '',
        localVideoUrl: container.dataset.localVideoUrl || '',
      });
    }
  }
  function cleanup() { for (const controller of [...mounted.values()]) controller.dispose(); }
  function hasActivePlayer(container) {
    return container ? !!mounted.get(container)?.hasActivePlayer() : [...mounted.values()].some(item => item.hasActivePlayer());
  }
  return Object.freeze({mount, mountAll, cleanup, unmountAll: cleanup, hasActivePlayer, createSession, localMediaUrl});
});
