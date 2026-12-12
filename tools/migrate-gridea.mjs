import fs from 'node:fs/promises';
import path from 'node:path';
import YAML from 'yaml';
import { compressImage, sha256, MAX_IMAGE_BYTES } from './lib/images.mjs';
import { parseMarkdown } from './lib/content.mjs';

const source = path.resolve(process.argv[2] ?? '');
if (!process.argv[2]) throw new Error('用法：node tools/migrate-gridea.mjs /path/to/Gridea');
const project = process.cwd();
const deletedPosts = JSON.parse(await fs.readFile(path.join(project, 'config/deleted-posts.json'), 'utf8'));
const adjustments = JSON.parse(await fs.readFile(path.join(project, 'data/migrations/gridea-adjustments.json'), 'utf8'));
const retiredSources = new Set(Object.values(adjustments.assets).filter(asset => asset.destination === null).map(asset => asset.source).filter(Boolean));
if (source === project || source.startsWith(project + path.sep)) throw new Error('旧站目录必须独立于源码仓库。');
const downloads = path.join(project, '.work/gridea-downloads');
const stage = path.join(project, '.work/gridea-migration-stage');
const missingNames = new Set(['1665752145235.jpg', '1665752169804.jpg', '1665752197309.jpg', '1665752244199.jpg']);
const manifest = { version: 1, imageLimit: MAX_IMAGE_BYTES, timezone: '+08:00', articles: [], images: [], attachments: [], missing: [] };
const files = new Map();
const images = new Map();
const usedLegacyImages = new Set();
const originalImageNames = (await fs.readdir(path.join(source, 'post-images'))).filter(name => !name.startsWith('.')).sort();

async function addFile(relative, buffer) {
  const existing = files.get(relative);
  if (existing && !existing.equals(buffer)) throw new Error(`迁移路径冲突：${relative}`);
  files.set(relative, buffer);
}

async function imageFor(input, destinationDirectory, sourceLabel) {
  const inputBytes = await fs.readFile(input);
  const digest = sha256(inputBytes);
  let image = images.get(digest);
  if (!image) {
    const cache = path.join(project, '.work/gridea-image-cache-v1', digest);
    try {
      const metadata = JSON.parse(await fs.readFile(cache + '.json', 'utf8'));
      const buffer = await fs.readFile(cache + '.bin');
      if (sha256(buffer) !== metadata.sha256) throw new Error(`压缩缓存损坏：${cache}`);
      image = { ...metadata, buffer };
    } catch (error) {
      if (error.code !== 'ENOENT') throw error;
      image = await compressImage(input);
      const { buffer, ...metadata } = image;
      await fs.mkdir(path.dirname(cache), { recursive: true });
      await fs.writeFile(cache + '.bin', buffer);
      await fs.writeFile(cache + '.json', JSON.stringify(metadata));
    }
    images.set(digest, image);
  }
  const basename = path.basename(input, path.extname(input)) + image.extension;
  const requestedDestination = `${destinationDirectory}/${basename}`;
  const adjustment = adjustments.assets[requestedDestination];
  const destination = adjustment ? adjustment.destination : requestedDestination;
  if (destination === null) throw new Error(`拒绝恢复已删除资源：${sourceLabel}`);
  await addFile(destination, image.buffer);
  if (!manifest.images.some(item => item.source === sourceLabel && item.destination === destination)) {
    const { buffer, extension, ...details } = image;
    manifest.images.push({ source: sourceLabel, destination, ...details });
  }
  return './' + path.relative(destinationDirectory, destination).split(path.sep).join('/');
}

for (const name of (await fs.readdir(path.join(source, 'posts'))).filter(name => name.endsWith('.md')).sort()) {
  if (Object.hasOwn(deletedPosts, name.slice(0, -3))) {
    console.log(`跳过已删除文章：${name}`);
    continue;
  }
  const raw = await fs.readFile(path.join(source, 'posts', name), 'utf8');
  const { data, body: originalBody } = parseMarkdown(raw, name);
  const slug = name.slice(0, -3);
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(slug)) throw new Error(`${name}: 请显式决定旧网址的映射。`);
  const directory = slug === 'about' ? 'content/about' : `content/posts/${slug}`;
  const destination = `${directory}/index.md`;
  let body = originalBody;
  const changes = [];
  const meta = { id: `gridea:${slug}`, title: data.title, slug,
    date: String(data.date).replace(' ', 'T') + '+08:00', tags: data.tags ?? [], bgm: [] };
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$/.test(meta.date)) throw new Error(`${name}: 日期格式不支持。`);
  if (data.published === false) meta.draft = true;
  if (data.hideInList) meta.unlisted = true;
  if (data.isTop) meta.pinned = true;
  meta.source = { kind: 'gridea', file: name, url: `https://seirandrich.github.io/post/${slug}/` };

  async function migrateImage(url) {
    if (/^(?:https?:\/\/seirandrich\.github\.io)?\/post-images\//i.test(url)) {
      const imageName = decodeURIComponent(url.split('/').at(-1));
      usedLegacyImages.add(imageName);
      const input = path.join(source, 'post-images', imageName);
      try { await fs.access(input); }
      catch (error) {
        if (error.code !== 'ENOENT' || !missingNames.has(imageName)) throw error;
        manifest.missing.push({ article: destination, source: url, filename: imageName, resolution: 'text-placeholder-approved' });
        return null;
      }
      return imageFor(input, directory, `post-images/${imageName}`);
    }
    const external = url.match(/^https:\/\/github\.com\/Seirandrich\/blogDatabase\/raw\/main\/(natureASMR\.jpg|natureCasino\.png)$/);
    if (external) return imageFor(path.join(downloads, external[1]), directory, url);
    throw new Error(`${name}: 未处理的图片地址 ${url}`);
  }

  if (data.feature) meta.cover = await migrateImage(data.feature);
  for (const match of [...body.matchAll(/!\[([^\]]*)\]\(([^)]+)\)/g)].reverse()) {
    const replacement = await migrateImage(match[2]);
    const markdown = replacement ? `![${match[1]}](${replacement})`
      : `![原配图缺失，图片已被珂莱塔击碎](${path.relative(directory, 'media/shared/cute-carlotta-placeholder.jpg').split(path.sep).join('/')})\n\n<!-- missing-image: ${match[2]} -->`;
    body = body.slice(0, match.index) + markdown + body.slice(match.index + match[0].length);
    changes.push({ from: match[0], to: markdown });
  }
  const transforms = [
    [/^@\[toc\][ \t]*$/gmi, () => { meta.toc = true; return ''; }],
    [/\]\(url=(https:\/\/bangumi\.tv\/blog\/\d+)\)/g, (_match, url) => `](${url})`],
    [/https?:\/\/seirandrich\.github\.io\/post\/([A-Za-z0-9_-]+)\/?/gi, (_match, linkSlug) => `/post/${linkSlug}/`],
    [/\[[^\]]*\]\(https:\/\/github\.com\/Seirandrich\/blogDatabase\/raw\/main\/Introduction-%20Metrics%20Everywhere\.pdf\)/g,
      () => `![译稿已移除，图片已被珂莱塔击碎](${path.relative(directory, 'media/shared/cute-carlotta-placeholder.jpg').split(path.sep).join('/')})`],
  ];
  for (const [expression, replace] of transforms) {
    body = body.replace(expression, (...args) => { const to = replace(...args); changes.push({ from: args[0], to }); return to; });
  }
  // Sätteri recognises fenced display math; normalize the old single-line block.
  body = body.replace(/^[ \t]*\$\$([^\n]+?)\$\$[ \t]*$/gm, (from, tex) => {
    const to = `$$\n${tex}\n$$`; changes.push({ from, to }); return to;
  });
  const markdown = `---\n${YAML.stringify(meta, { lineWidth: 0 })}---\n${body}`;
  await addFile(destination, Buffer.from(markdown));
  manifest.articles.push({ source: `posts/${name}`, destination, slug,
    date: meta.date, tags: meta.tags, unlisted: !!meta.unlisted, pinned: !!meta.pinned,
    sourceSha256: sha256(raw), sourceBodySha256: sha256(originalBody),
    importedSha256: sha256(markdown), importedBodySha256: sha256(body), changes });
  console.log(`迁入：${slug}`);
}

// Keep even unused assets, compressed, without shipping them to visitors.
for (const name of originalImageNames.filter(name => !usedLegacyImages.has(name) && !retiredSources.has(`post-images/${name}`))) {
  await imageFor(path.join(source, 'post-images', name), 'media/legacy-unreferenced', `post-images/${name}`);
}
await imageFor(path.join(source, 'images/avatar.png'), 'site/public/images', 'images/avatar.png');
const favicon = await fs.readFile(path.join(source, 'favicon.ico'));
if (favicon.length > MAX_IMAGE_BYTES) throw new Error('favicon.ico 超过 3 MB。');
await addFile('site/public/favicon.ico', favicon);
manifest.attachments.push({ source: 'favicon.ico', destination: 'site/public/favicon.ico', bytes: favicon.length, sha256: sha256(favicon) });
manifest.images.sort((a, b) => a.destination.localeCompare(b.destination, 'en'));
await addFile('data/migrations/gridea.json', Buffer.from(JSON.stringify(manifest, null, 2) + '\n'));

// Refuse to replace an edited import. No source content is written until checks pass.
for (const [relative, bytes] of files) {
  try {
    const existing = await fs.readFile(path.join(project, relative));
    if (!existing.equals(bytes)) throw new Error(`目标文件已有不同内容，停止导入：${relative}`);
  } catch (error) { if (error.code !== 'ENOENT') throw error; }
}
await fs.mkdir(stage, { recursive: true });
for (const [relative, bytes] of files) {
  const output = path.join(stage, relative);
  await fs.mkdir(path.dirname(output), { recursive: true });
  await fs.writeFile(output, bytes);
}
for (const [relative, bytes] of files) {
  const output = path.join(project, relative);
  await fs.mkdir(path.dirname(output), { recursive: true });
  try { await fs.writeFile(output, bytes, { flag: 'wx' }); }
  catch (error) { if (error.code !== 'EEXIST') throw error; }
}
const unique = [...images.values()];
console.log(JSON.stringify({ articles: manifest.articles.length, images: manifest.images.length,
  uniqueImages: unique.length, bytesBefore: unique.reduce((n, image) => n + image.before, 0),
  bytesAfter: unique.reduce((n, image) => n + image.after, 0), largest: Math.max(...unique.map(image => image.after)),
  missing: manifest.missing.length }, null, 2));
