import fs from 'node:fs/promises';
import path from 'node:path';
import { markdownToMdast, htmlToHast } from 'satteri';
import { walk, parseMarkdown } from './lib/content.mjs';
import { imagePattern, MAX_IMAGE_BYTES } from './lib/images.mjs';
import { collectBangumiReferences, parseBangumiKey, readBangumiItem } from '../site/lib/bangumi-references.mjs';

const project = process.cwd();
const roots = ['content', 'media', 'data/bangumi', 'site/public', 'tools/fixtures/posts'];
const files = [];
for (const root of roots) {
  try { files.push(...await walk(root)); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
}
const exactFiles = new Set(files.map(file => path.resolve(file)));
const errors = [];
const slugs = new Map();
const ids = new Map();
const posts = [];
let imageCount = 0;
let largest = 0;

for (const file of files.filter(file => imagePattern.test(file))) {
  const { size } = await fs.stat(file);
  imageCount++; largest = Math.max(largest, size);
  if (size > MAX_IMAGE_BYTES) errors.push(`${file}: ${size.toLocaleString('en')} 字节，超过 3 MB。请压缩后重新引用。`);
}

for (const file of files.filter(file => (file.startsWith('content/') || file.startsWith('tools/fixtures/posts/')) && file.endsWith('/index.md'))) {
  const raw = await fs.readFile(file, 'utf8');
  let parsed;
  try { parsed = parseMarkdown(raw, file); }
  catch (error) { errors.push(error.message); continue; }
  const { data, body } = parsed;
  if (file.startsWith('content/posts/') || file.startsWith('tools/fixtures/posts/')) {
    posts.push({ slug: data.slug, draft: data.draft === true, unlisted: data.unlisted === true,
      pinned: data.pinned === true, timestamp: Date.parse(data.date), fixture: file.startsWith('tools/fixtures/posts/') });
  }
  const offset = raw.slice(0, raw.length - body.length).split('\n').length - 1;
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]*$/.test(data.slug ?? '')) errors.push(`${file}: 缺少或无效 slug。`);
  if (slugs.has(data.slug)) errors.push(`${file}: slug 与 ${slugs.get(data.slug)} 重复。`);
  slugs.set(data.slug, file);
  if (data.id) {
    if (ids.has(data.id)) errors.push(`${file}: id 与 ${ids.get(data.id)} 重复。`);
    ids.set(data.id, file);
  }
  const datedContent = file.startsWith('content/posts/') || file === 'content/about/index.md' || file.startsWith('tools/fixtures/posts/');
  if ((datedContent || data.date !== undefined) && (typeof data.date !== 'string' || !/(?:Z|[+-]\d{2}:\d{2})$/.test(data.date) || Number.isNaN(Date.parse(data.date)))) {
    errors.push(`${file}: date 必须是含时区的固定日期。`);
  }
  const ast = markdownToMdast(body, { features: { math: true } });
  try {
    if (data.bgm !== undefined && !Array.isArray(data.bgm)) throw new Error(`${file}: bgm 必须是 key 数组。`);
    for (const key of new Set([...(data.bgm ?? []), ...collectBangumiReferences(ast, file)])) {
      parseBangumiKey(key);
      readBangumiItem(key);
    }
  } catch (error) { errors.push(`${file}: ${error.message}`); }
  const definitions = new Map();
  let heading = false;
  visit(ast, node => {
    if (node.type === 'definition') definitions.set(node.identifier.toLowerCase(), node.url);
    if (node.type === 'heading' && node.depth === 1) heading = true;
  });
  if (!(typeof data.title === 'string' && data.title.trim()) && !heading) errors.push(`${file}: 缺少 title 或一级标题。`);
  function checkImage(url, line = 1) {
    const location = `${file}:${line}`;
    if (typeof url !== 'string' || !url) { errors.push(`${location}: 图片地址为空。`); return; }
    if (/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(url)) {
      errors.push(`${location}: 图片须保存到仓库并使用本地路径：${url}`); return;
    }
    let pathname;
    try { pathname = decodeURIComponent(url.split(/[?#]/)[0]); }
    catch { errors.push(`${location}: 无效图片地址 ${url}`); return; }
    const target = pathname.startsWith('/')
      ? path.resolve('site/public', '.' + pathname)
      : path.resolve(path.dirname(file), pathname);
    if (!target.startsWith(project + path.sep) || !exactFiles.has(target)) {
      errors.push(`${location}: 缺失图片或路径大小写不匹配：${url}`);
    }
  }
  if (data.cover) checkImage(data.cover);
  visit(ast, node => {
    const line = offset + (node.position?.start.line ?? 1);
    if (node.type === 'image') checkImage(node.url, line);
    if (node.type === 'imageReference') checkImage(definitions.get(node.identifier.toLowerCase()), line);
    if (node.type === 'html') {
      visit(htmlToHast(node.value, { fragment: true }), element => {
        if (element.type === 'element' && element.tagName === 'img') checkImage(element.properties?.src, line);
      });
    }
  });
}
if (errors.length) throw new Error('\n' + errors.join('\n'));
if (process.argv.includes('--post-manifest')) console.log(JSON.stringify(posts));
else console.log(`源内容检查通过：${slugs.size} 篇内容，${imageCount} 张图片，最大 ${(largest / 1_000_000).toFixed(2)} MB；路径、固定日期和唯一网址有效。`);

function visit(node, callback) {
  callback(node);
  for (const child of node.children ?? []) visit(child, callback);
}
