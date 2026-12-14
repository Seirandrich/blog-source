import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { PassThrough } from 'node:stream';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { markdownToHtml, markdownToMdast } from 'satteri';
import { audioReferencePlugin, collectAudioReferences, resolveAudio } from '../site/lib/audio-references.mjs';
import { audioIntegration } from '../site/lib/audio-integration.mjs';
import { countMarkdownWriting } from '../site/lib/writing-stats.mjs';
import { postExcerpt } from '../site/lib/summaries.ts';
import { createAudioPlayback } from '../site/lib/audio-playback.ts';

async function fixture(t) {
  const project = await fs.mkdtemp(path.join(os.tmpdir(), 'blog-audio-'));
  t.after(() => fs.rm(project, { recursive: true, force: true }));
  const root = path.join(project, 'data/audio');
  await fs.mkdir(root, { recursive: true });
  const name = '中文_-_song_name_(demo) #100%.mp3';
  await fs.writeFile(path.join(root, name), Buffer.from('0123456789'));
  const render = source => markdownToHtml(source, { mdastPlugins: [audioReferencePlugin({ root })] }).html;
  return { project, root, name, render };
}

test('audio shorthand preserves literal filenames, escapes labels and retains native controls', async t => {
  const { root, name, render } = await fixture(t);
  const source = `中文正文\n\n[[audio:/data/audio/${name}|Song & "title" <img src=x>]]`;
  const html = render(source);
  assert.match(html, /class="audio-player"/);
  assert.match(html, /<audio controls preload="none"/);
  assert.ok(html.includes(resolveAudio(name, root).url));
  assert.match(html, /Song &amp; &quot;title&quot; &lt;img src=x&gt;/);
  assert.ok(!html.includes('<img'));
  assert.ok(!html.includes('autoplay'));
  assert.equal(collectAudioReferences(markdownToMdast(source), source)[0].address, `/data/audio/${name}`);
  assert.match(render(`[[audio:${name}]]`), /class="audio-title">中文 - song name/);
  assert.equal((render(`[[audio:${name}]]\n\n[[audio:${name}|Second]]`).match(/data-audio-player/g) ?? []).length, 2);
});

test('code, ordinary links and HTML stay literal; audio syntax does not count as authored prose', async t => {
  const { render, name } = await fixture(t);
  const literal = '`[[audio:missing.mp3]]`\n\n```md\n[[audio:missing.mp3]]\n```\n\n[track](song.mp3)\n\n<!-- [[audio:missing.mp3]] -->';
  assert.ok(!render(literal).includes('data-audio-player'));
  assert.deepEqual(collectAudioReferences(markdownToMdast(literal), literal), []);
  assert.deepEqual(countMarkdownWriting(`正文 hello\n\n[[audio:${name}|歌名 song]]`), { chinese: 2, english: 1, total: 3 });
});

test('adjacent audio lines form one ordered playlist; blank lines still separate players', async t => {
  const { root, name, render } = await fixture(t);
  const second = 'second song.mp3';
  await fs.writeFile(path.join(root, second), 'second audio');
  const source = `[[audio:${name}|First]]\r\n[[audio:${second}|Second & <title>]]`;
  const html = render(source);
  assert.equal((html.match(/data-audio-player/g) ?? []).length, 1);
  assert.equal((html.match(/<audio controls preload="none"/g) ?? []).length, 2);
  assert.equal((html.match(/class="audio-track"/g) ?? []).length, 2);
  assert.match(html, /class="audio-playlist" hidden/);
  assert.ok(html.indexOf('data-track-index="0"') < html.indexOf('data-track-index="1"'));
  assert.ok(html.includes('Second &amp; &lt;title&gt;'));
  assert.ok(html.includes(resolveAudio(second, root).url));
  assert.deepEqual(collectAudioReferences(markdownToMdast(source), source).map(item => item.address), [name, second]);
  assert.equal((render(source.replace('\r\n', '\n\n')).match(/data-audio-player/g) ?? []).length, 2);
  assert.deepEqual(countMarkdownWriting(`正文 hello\n\n${source}`), { chinese: 2, english: 1, total: 3 });
  assert.equal(postExcerpt(`正文 hello\n\n${source}`, '标题'), '正文 hello');
  // Every track is checked, including entries after a valid first song.
  assert.throws(() => render(`[[audio:${name}]]\n[[audio:missing.mp3]]`), /找不到本地音频/);
  assert.throws(() => render(`[[audio:${name}]]\n[[audio:../outside.mp3]]`), /本地文件/);
  assert.throws(() => render(`[[audio:${name}]]\n普通正文`), /每行/);
});

test('missing, malformed, wrong-case and nonlocal audio fail before publication', async t => {
  const { root, render } = await fixture(t);
  await fs.writeFile(path.join(root, 'Exact.mp3'), 'audio');
  await fs.writeFile(path.join(root, 'empty.mp3'), '');
  await fs.writeFile(path.join(root, '../outside.mp3'), 'outside');
  await fs.symlink('../outside.mp3', path.join(root, 'linked.mp3'));
  for (const address of ['missing.mp3', 'exact.mp3', 'empty.mp3', '../outside.mp3', '/etc/test.mp3', 'https://example.com/song.mp3', 'linked.mp3', 'song.js']) {
    assert.throws(() => render(`[[audio:${address}]]`), /音频/);
  }
  assert.throws(() => render('[[audio:missing.mp3]'), /独立一段/);
});

test('dev supports byte ranges and HEAD; static builds copy identical audio bytes', async t => {
  const { project, root, name } = await fixture(t);
  const integration = audioIntegration();
  let middleware;
  const watched = [];
  integration.hooks['astro:config:setup']({ config: { root: pathToFileURL(project + path.sep) }, addWatchFile(file) { watched.push(file.href); }, updateConfig(config) {
    config.vite.plugins[0].configureServer({ watcher: { add() {} }, middlewares: { use(handler) { middleware = handler; } } });
  } });
  assert.ok(watched.includes(pathToFileURL(path.join(project, 'site/lib/audio-references.mjs')).href));
  // Exercise the real streaming middleware without opening a network listener.
  const request = async (url, { method = 'GET', range } = {}) => {
    const response = new PassThrough();
    const headers = new Map();
    response.statusCode = 200;
    response.setHeader = (key, value) => headers.set(key.toLowerCase(), String(value));
    middleware({ url, method, headers: { range } }, response, () => { response.statusCode = 404; response.end(); });
    const chunks = [];
    for await (const chunk of response) chunks.push(chunk);
    return { status: response.statusCode, headers, text: Buffer.concat(chunks).toString() };
  };
  const url = resolveAudio(name, root).url;
  const full = await request(url);
  assert.equal(full.status, 200);
  assert.equal(full.headers.get('content-type'), 'audio/mpeg');
  assert.equal(full.text, '0123456789');
  const ranged = await request(url, { range: 'bytes=2-5' });
  assert.equal(ranged.status, 206);
  assert.equal(ranged.headers.get('content-range'), 'bytes 2-5/10');
  assert.equal(ranged.text, '2345');
  const suffix = await request(url, { range: 'bytes=-3' });
  assert.equal(suffix.text, '789');
  const head = await request(url, { method: 'HEAD' });
  assert.equal(head.headers.get('content-length'), '10');
  assert.equal(head.text, '');
  const invalid = await request(url, { range: 'bytes=20-' });
  assert.equal(invalid.status, 416);
  assert.equal((await request('/audio/missing.mp3')).status, 404);
  const output = path.join(project, 'dist');
  integration.hooks['astro:build:done']({ dir: pathToFileURL(output + path.sep) });
  assert.deepEqual(await fs.readFile(path.join(output, 'audio', name)), await fs.readFile(path.join(root, name)));
});

class TestAudio extends EventTarget {
  paused = true;
  ended = false;
  duration = 120;
  readyState = 4;
  muted = false;
  loop = false;
  error = null;
  plays = 0;
  loads = 0;
  pending = undefined;
  #time = 0;
  get currentTime() { return this.#time; }
  set currentTime(value) { this.#time = value; this.ended = false; }
  play() {
    this.plays++;
    this.paused = false;
    this.ended = false;
    this.dispatchEvent(new Event('play'));
    return this.pending ?? Promise.resolve();
  }
  pause() {
    if (this.paused) return;
    this.paused = true;
    this.dispatchEvent(new Event('pause'));
  }
  load() { this.loads++; this.error = null; this.currentTime = 0; }
  finish() {
    this.#time = this.duration;
    this.paused = true;
    this.ended = true;
    this.dispatchEvent(new Event('ended'));
  }
  fail() {
    this.error = { code: 4 };
    this.paused = true;
    this.dispatchEvent(new Event('error'));
  }
}

function playbackFixture(t, count = 3, options) {
  const sources = Array.from({ length: count }, () => new TestAudio());
  const playback = createAudioPlayback(sources, options);
  t.after(() => playback.destroy());
  return { sources, playback };
}

test('selection plays just one track; previous/next retain pause state and stop resets only the current song', async t => {
  const { sources, playback } = playbackFixture(t);
  assert.ok(sources.every(source => source.paused && source.plays === 0 && source.loads === 0));
  await playback.select(1);
  assert.equal(playback.index, 1);
  assert.deepEqual(sources.map(source => source.paused), [true, false, true]);
  await playback.skip(1);
  assert.deepEqual(sources.map(source => source.paused), [true, true, false]);
  playback.pause();
  await playback.skip(-1);
  assert.equal(playback.index, 1);
  assert.ok(sources.every(source => source.paused));
  playback.seek(35);
  await playback.play();
  playback.stop();
  assert.equal(playback.index, 1);
  assert.equal(sources[1].currentTime, 0);
  assert.ok(sources.every(source => source.paused));
  await playback.select(0, false);
  await playback.skip(-1);
  assert.equal(playback.index, 0);
  assert.ok(sources.every(source => source.paused));
});

test('natural endings advance in order, stop after the last song, and wrap only with playlist repeat enabled', async t => {
  const { sources, playback } = playbackFixture(t);
  await playback.play();
  sources[0].finish();
  assert.equal(playback.index, 1);
  assert.equal(sources[1].paused, false);
  sources[1].finish();
  assert.equal(playback.index, 2);
  sources[2].finish();
  assert.equal(playback.index, 2);
  assert.ok(sources.every(source => source.paused));
  playback.toggleRepeat();
  assert.ok(sources.every(source => !source.loop));
  await playback.play();
  assert.equal(sources[2].currentTime, 0);
  sources[2].finish();
  assert.equal(playback.index, 0);
  assert.equal(sources[0].paused, false);
  await playback.skip(-1);
  assert.equal(playback.index, 2);
});

test('mute survives switching; a failed song can retry or yield to another without stale errors or endings', async t => {
  const { sources, playback } = playbackFixture(t);
  playback.toggleMute();
  await playback.select(1);
  assert.ok(sources.every(source => source.muted));
  sources[1].fail();
  assert.equal(playback.failed, true);
  await playback.play();
  assert.equal(sources[1].loads, 1);
  assert.equal(playback.failed, false);
  sources[1].fail();
  await playback.select(2);
  assert.equal(playback.failed, false);
  sources[1].finish();
  sources[1].fail();
  assert.equal(playback.index, 2);
  assert.equal(playback.failed, false);
  assert.equal(sources[2].paused, false);
});

test('a delayed rejection from a cancelled play cannot replace a newer selection or restart a stopped player', async t => {
  const { sources, playback } = playbackFixture(t);
  let reject;
  sources[0].pending = new Promise((_, fail) => { reject = fail; });
  const pending = playback.play();
  await playback.select(1);
  reject(new Error('old request failed'));
  await pending;
  assert.equal(playback.index, 1);
  assert.equal(playback.failed, false);
  assert.deepEqual(sources.map(source => source.paused), [true, false, true]);
  let rejectStopped;
  sources[1].pending = new Promise((_, fail) => { rejectStopped = fail; });
  const stopped = playback.play();
  playback.stop();
  rejectStopped(new Error('cancelled request failed'));
  await stopped;
  assert.equal(playback.failed, false);
  assert.equal(sources[1].paused, true);
});

test('starting another player pauses the old playlist and single-song seek and repeat remain compatible', async t => {
  const all = [];
  const options = { onPlay(active) { for (const source of all) if (source !== active) source.pause(); } };
  const list = playbackFixture(t, 2, options);
  const single = playbackFixture(t, 1, options);
  all.push(...list.sources, ...single.sources);
  await list.playback.select(1);
  await single.playback.play();
  assert.ok(list.sources.every(source => source.paused));
  single.playback.seek(115);
  single.playback.skip(1);
  assert.equal(single.sources[0].currentTime, 120);
  single.playback.seek(4);
  single.playback.skip(-1);
  assert.equal(single.sources[0].currentTime, 0);
  single.playback.toggleRepeat();
  assert.equal(single.sources[0].loop, true);
  await list.playback.play();
  assert.equal(single.sources[0].paused, true);
});
