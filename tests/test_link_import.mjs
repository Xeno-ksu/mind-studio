import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const {parseYouTubeUrl, parseDroppedYouTubeLink} = require('../static/link-import.js');
const id = 'dQw4w9WgXcQ';
const canonical = `https://www.youtube.com/watch?v=${id}`;

test('normalizes real YouTube video URL shapes and removes playlist/tracking scope', () => {
  for (const input of [
    canonical,
    `http://youtube.com/watch?v=${id}&list=PL_example&t=42`,
    `https://m.youtube.com/watch?v=${id}`,
    `https://music.youtube.com/watch?v=${id}`,
    `https://youtu.be/${id}?si=shared`,
    `https://www.youtube.com/shorts/${id}`,
    `https://www.youtube.com/live/${id}`,
    `https://www.youtube.com/embed/${id}/`,
  ]) assert.deepEqual(parseYouTubeUrl(input), {videoId: id, url: canonical});
});

test('accepts address-bar/plain-text drags and browser URI-list drags', () => {
  assert.equal(parseDroppedYouTubeLink({plainText: canonical}).url, canonical);
  assert.equal(parseDroppedYouTubeLink({uriList: `# A browser drag\r\n${canonical}\r\n`, plainText: canonical}).url, canonical);
  assert.equal(parseDroppedYouTubeLink({uriList: canonical, plainText: 'A video title'}).url, canonical);
});

test('rejects multiple source links and ambiguous mixed payloads', () => {
  for (const data of [
    {uriList: `${canonical}\nhttps://youtu.be/abcdefghijk`},
    {plainText: `${canonical}\nhttps://youtu.be/abcdefghijk`},
    {plainText: `${canonical} https://youtu.be/abcdefghijk`},
    {uriList: canonical, plainText: 'https://youtu.be/abcdefghijk'},
    {uriList: canonical, plainText: 'https://example.com/a.mp4'},
  ]) assert.throws(() => parseDroppedYouTubeLink(data));
});

test('rejects non-video, spoofed, credential-bearing, and malformed links', () => {
  for (const input of [
    'https://youtube.com/playlist?list=PL_example',
    'https://youtube.com/@channel',
    'https://youtube.com/results?search_query=psychology',
    'https://youtube.com/watch?v=short',
    `https://youtube.com/watch?v=${id}&v=abcdefghijk`,
    `https://youtube.com.example.com/watch?v=${id}`,
    `https://youtube.com@evil.example/watch?v=${id}`,
    `https://user:password@youtube.com/watch?v=${id}`,
    `https://youtube.com:444/watch?v=${id}`,
    `file://youtube.com/watch?v=${id}`,
    `javascript:alert('${id}')`,
    `Here is a video: ${canonical}`,
    `https://youtu.be/${id}/extra`,
    `https://www.youtube.com/watch?v=${id}%0Ahttps://example.com`,
    '',
  ]) assert.throws(() => parseYouTubeUrl(input), input);
});
