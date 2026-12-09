/* A small, dependency-free parser shared by the browser and Node checks. */
(function expose(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  if (root) root.MindCutLinks = api;
})(typeof globalThis === 'object' ? globalThis : this, function createParser() {
  'use strict';

  const HOSTS = new Set(['youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be']);
  const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;

  function parseYouTubeUrl(raw) {
    if (typeof raw !== 'string') throw new Error('Drop one YouTube video link.');
    const value = raw.trim();
    if (!value || value.length > 4096 || /\s/.test(value)) {
      throw new Error('Use one complete YouTube video URL, without other text.');
    }
    let url;
    try { url = new URL(value); } catch {
      throw new Error('Use a complete YouTube link beginning with https://.');
    }
    if (!['https:', 'http:'].includes(url.protocol) || !HOSTS.has(url.hostname.toLowerCase()) || url.username || url.password || url.port) {
      throw new Error('Use a video link from youtube.com or youtu.be.');
    }
    const path = url.pathname.replace(/\/$/, '');
    let id = '';
    if (url.hostname.toLowerCase() === 'youtu.be') {
      const match = path.match(/^\/([A-Za-z0-9_-]{11})$/);
      id = match ? match[1] : '';
    } else if (path === '/watch') {
      const ids = url.searchParams.getAll('v');
      if (ids.length === 1) id = ids[0];
    } else {
      const match = path.match(/^\/(?:shorts|live|embed)\/([A-Za-z0-9_-]{11})$/);
      id = match ? match[1] : '';
    }
    if (!VIDEO_ID.test(id)) {
      throw new Error('Choose a single YouTube video, not a playlist, channel, or search page.');
    }
    // Import the entire selected video. Playlist, playback and tracking parameters
    // never change the source or cause a playlist download.
    return {videoId: id, url: `https://www.youtube.com/watch?v=${id}`};
  }

  function parseDroppedYouTubeLink({uriList = '', plainText = ''} = {}) {
    const uris = String(uriList || '').split(/\r?\n/).map(line => line.trim()).filter(line => line && !line.startsWith('#'));
    if (uris.length > 1) throw new Error('Drop one video link at a time.');
    if (uris.length === 1) {
      const parsed = parseYouTubeUrl(uris[0]);
      // Browsers may also include a title in text/plain. Use the URI-list as the
      // authority, but reject a payload that explicitly contains another URL.
      const extraUrls = String(plainText || '').match(/https?:\/\/[^\s<>"']+/gi) || [];
      for (const extra of extraUrls) {
        if (parseYouTubeUrl(extra).videoId !== parsed.videoId) {
          throw new Error('Drop one video link at a time.');
        }
      }
      return parsed;
    }
    const text = String(plainText || '').trim();
    if (/\r|\n/.test(text)) throw new Error('Drop one video URL without surrounding text.');
    return parseYouTubeUrl(text);
  }

  return Object.freeze({parseYouTubeUrl, parseDroppedYouTubeLink});
});
