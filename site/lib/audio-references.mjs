import fs from 'node:fs';
import path from 'node:path';

export const audioTypes = { '.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.ogg': 'audio/ogg', '.opus': 'audio/ogg', '.wav': 'audio/wav', '.flac': 'audio/flac', '.aac': 'audio/aac' };
const directory = () => path.resolve('data/audio');
const escapeHtml = value => value.replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);

// Small local transport icons, matching the flat cassette menu.
const icons = {
  play: '<path d="m7 3 15 9L7 21Z"/>',
  pause: '<path d="M6 3h4v18H6zM15 3h4v18h-4z"/>',
  stop: '<path d="M5 5h14v14H5z"/>',
  rewind: '<path d="m12 4-11 8 11 8zm11 0-11 8 11 8z"/>',
  forward: '<path d="m1 4 11 8-11 8zm11 0 11 8-11 8z"/>',
  repeat: '<path d="M4 10V6h14m-3-3 3 3-3 3M20 14v4H6m3-3-3 3 3 3" fill="none" stroke="currentColor" stroke-width="2.5"/>',
  expand: '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2"/>',
  volume: '<path d="M2 8h5l6-5v18l-6-5H2z"/><path d="M16 7a7 7 0 0 1 0 10m3-14a12 12 0 0 1 0 18" fill="none" stroke="currentColor" stroke-width="2"/>',
  muted: '<path d="M2 8h5l6-5v18l-6-5H2z"/><path d="m17 8 6 8m0-8-6 8" fill="none" stroke="currentColor" stroke-width="2"/>',
};
const icon = name => `<svg class="audio-icon audio-icon-${name}" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="currentColor">${icons[name]}</svg>`;

export function resolveAudio(address, root = directory()) {
  const relative = address.replace(/^\/?data\/audio\//, '');
  const parts = relative.split('/');
  if (!relative || parts.some(part => !part || part === '.' || part === '..') || /[\\\x00-\x1f]/.test(relative)
    || /^[a-z][a-z\d+.-]*:/i.test(relative) || !audioTypes[path.extname(relative).toLowerCase()]) {
    throw new Error(`音频须使用 data/audio 内的本地文件：${address}`);
  }
  let file = root;
  // Check exact case on macOS too, so a working preview stays portable.
  for (const part of parts) {
    if (!fs.existsSync(file) || !fs.statSync(file).isDirectory() || !fs.readdirSync(file).includes(part)) throw new Error(`找不到本地音频：${address}`);
    file = path.join(file, part);
    if (fs.lstatSync(file).isSymbolicLink()) throw new Error(`音频不能依赖符号链接：${address}`);
  }
  if (!fs.statSync(file).isFile() || fs.statSync(file).size === 0) throw new Error(`音频文件为空或无效：${address}`);
  return { file, relative, url: '/audio/' + parts.map(encodeURIComponent).join('/'), type: audioTypes[path.extname(relative).toLowerCase()] };
}

export function audioFiles(root = directory()) {
  if (!fs.existsSync(root)) return [];
  const files = [];
  function visit(relative = '') {
    for (const entry of fs.readdirSync(path.join(root, relative), { withFileTypes: true })) {
      const name = path.posix.join(relative, entry.name);
      if (entry.isSymbolicLink()) throw new Error(`音频不能依赖符号链接：${name}`);
      if (entry.isDirectory()) visit(name);
      else if (audioTypes[path.extname(name).toLowerCase()]) files.push(resolveAudio(name, root));
    }
  }
  visit();
  return files;
}

function references(node, source) {
  if (node.type !== 'paragraph' || !node.position) return;
  // Read the original paragraph: underscores in filenames can look like emphasis.
  const raw = source.slice(node.position.start.offset, node.position.end.offset).trim();
  if (!raw.startsWith('[[audio:')) return;
  return raw.split(/\r?\n/).map(line => {
    const match = /^\[\[audio:([^\]\r\n|]+)(?:\|([^\]\r\n]+))?\]\]$/.exec(line.trim());
    if (!match) throw new Error('音频引用须独立一段，每行写 [[audio:文件名.mp3]] 或 [[audio:文件名.mp3|歌名]]；连续多行组成播放列表，空行分隔独立播放器。');
    const address = match[1].trim();
    const title = match[2]?.trim() || path.basename(address, path.extname(address)).replaceAll('_', ' ');
    return { address, title };
  });
}

export function collectAudioReferences(tree, source) {
  const items = [];
  function visit(node) {
    const tracks = references(node, source);
    if (tracks) items.push(...tracks);
    else for (const child of node.children ?? []) visit(child);
  }
  visit(tree);
  return items;
}

export function stripAudioReferences(source) {
  return source.replace(/\[\[audio:[^\]\r\n]*\]\]/gu, ' ');
}

export function audioReferencePlugin({ root = directory() } = {}) {
  return ({ source }) => ({
    name: 'blog-audio',
    options: { position: true },
    paragraph(node, context) {
      try {
        const items = references(node, source);
        if (!items) return;
        const tracks = items.map(item => ({ title: escapeHtml(item.title), url: escapeHtml(resolveAudio(item.address, root).url) }));
        const { title } = tracks[0];
        const multiple = tracks.length > 1;
        context.replaceNode(node, { type: 'html', value: `<div class="audio-player" data-audio-player data-state="ready">
<div class="audio-selection audio-single-selection" lang="en">SELECTED CASSETTE TAPE</div>
${multiple ? `<details class="audio-playlist" hidden>
<summary class="audio-selection" aria-label="选择曲目"><span lang="en">SELECTED CASSETTE TAPE</span><span class="audio-track-count" aria-hidden="true">01 / ${String(tracks.length).padStart(2, '0')}</span>${icon('expand')}</summary>
<ol class="audio-track-list" aria-label="曲目列表">${tracks.map((track, index) => `<li><button class="audio-track" type="button" data-track-index="${index}" aria-current="${index === 0}"><span class="audio-track-number" aria-hidden="true">${String(index + 1).padStart(2, '0')}</span><span>${track.title}</span></button></li>`).join('\n')}</ol>
</details>` : ''}
<span class="audio-title">${title}</span>
<div class="audio-sources">${tracks.map((track, index) => `${index ? `<span class="audio-native-title">${track.title}</span>` : ''}<audio controls preload="none" src="${track.url}" aria-label="${track.title}"><a href="${track.url}">收听 ${track.title}</a></audio>`).join('\n')}</div>
<div class="audio-controls" hidden>
<div class="audio-timeline">
<span class="audio-speaker" aria-hidden="true">${icon('volume')}${icon('muted')}</span>
<input class="audio-progress" type="range" min="0" max="100" step="0.1" value="0" aria-label="${title} 播放进度" disabled>
<span class="audio-time" aria-hidden="true">00:00/--:--</span>
</div>
<div class="audio-transport" role="group" aria-label="${title} 播放控制">
<button class="audio-rewind" type="button" aria-label="${multiple ? '上一首' : '后退 10 秒'}" disabled>${icon('rewind')}</button>
<button class="audio-toggle" type="button" aria-label="播放 ${title}" data-playing="false">${icon('play')}${icon('pause')}</button>
<button class="audio-stop" type="button" aria-label="停止 ${title}">${icon('stop')}</button>
<button class="audio-forward" type="button" aria-label="${multiple ? '下一首' : '前进 10 秒'}" disabled>${icon('forward')}</button>
<button class="audio-repeat" type="button" aria-label="${multiple ? '列表循环' : '单曲循环'}" aria-pressed="false">${icon('repeat')}</button>
<button class="audio-mute" type="button" aria-label="静音" aria-pressed="false">${icon('volume')}${icon('muted')}</button>
</div>
</div>
<span class="audio-error" role="status" hidden></span>
</div>` });
      } catch (error) {
        throw new Error(`${context.fileURL ?? 'Markdown'}:${node.position?.start.line ?? '?'}: ${error.message}`);
      }
    },
  });
}
