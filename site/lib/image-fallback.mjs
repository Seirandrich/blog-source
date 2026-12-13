import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { htmlToHast, hastToHtml, markdownToMdast } from 'satteri';
import { parseMarkdown, walk } from '../../tools/lib/content.mjs';

export const projectRoot = fileURLToPath(new URL('../../', import.meta.url));
export const fallbackImage = path.join(projectRoot, 'media/shared/cute-carlotta-placeholder.jpg');
export const fallbackUrl = '/_images/cutecarlotta.jpg';
export const htmlImageAssets = new Map();
export const imageExtension = /\.(?:avif|gif|ico|jpe?g|png|svg|webp)$/i;
const warned = new Set();
const remote = /^(?:[a-z][a-z\d+.-]*:|\/\/)/i;

// Check spelling on case-insensitive filesystems too, so macOS and CI agree.
export function exactImageExists(file) {
  try {
    if (!fs.statSync(file).isFile()) return false;
    for (let current = path.resolve(file); path.dirname(current) !== current; current = path.dirname(current)) {
      if (!fs.readdirSync(path.dirname(current)).includes(path.basename(current))) return false;
    }
    return true;
  } catch (error) {
    if (['ENOENT', 'ENOTDIR'].includes(error.code)) return false;
    throw error;
  }
}

export function warnMissingImage(file, url, line, warn = console.warn) {
  const key = `${file}\0${url}`;
  if (warned.has(key)) return;
  warned.add(key);
  const location = path.relative(process.cwd(), file) || file;
  warn(`[图片提示] ${location}${line ? `:${line}` : ''} → ${url || '（未提供图片）'}：图片不存在或路径大小写不匹配，使用 cutecarlotta 占位图。`);
}

export function resolveContentImage(url, file, { root = projectRoot, line, warn = console.warn } = {}) {
  if (typeof url !== 'string' || !url) {
    warnMissingImage(file, url, line, warn);
    return { file: fallbackImage, missing: true };
  }
  if (remote.test(url)) return undefined;
  const pathname = decodeURIComponent(url.split(/[?#]/)[0]);
  const target = pathname.startsWith('/')
    ? path.resolve(root, 'site/public', '.' + pathname)
    : path.resolve(path.dirname(file), pathname);
  if (!target.startsWith(path.resolve(root) + path.sep)) throw new Error(`${file}: 图片路径越过仓库边界：${url}`);
  const missing = !exactImageExists(target);
  if (missing) warnMissingImage(file, url, line, warn);
  else warned.delete(`${file}\0${url}`);
  return { file: missing ? fallbackImage : target, missing };
}

export function relativeImage(file, image) {
  const relative = path.relative(path.dirname(file), image).split(path.sep).join('/');
  return relative.startsWith('.') ? relative : './' + relative;
}

function htmlImageUrl(resolved) {
  if (!resolved) return undefined;
  if (resolved.missing) return fallbackUrl;
  const hash = createHash('sha256').update(fs.readFileSync(resolved.file)).digest('hex').slice(0, 20);
  const url = `/_images/${hash}${path.extname(resolved.file).toLowerCase()}`;
  htmlImageAssets.set(url, resolved.file);
  return url;
}

export function visitTree(node, callback) {
  callback(node);
  for (const child of node.children ?? []) visitTree(child, callback);
}

// Keep raw HTML intact: parsing an entire fragment can close tags which span
// multiple Markdown nodes. Only touch complete image/source opening tags.
export function rewriteHtmlImages(html, resolve) {
  return html.replace(/<(?:img|source)\b(?:[^"'<>]|"[^"]*"|'[^']*')*>/gi, tag => {
    const element = htmlToHast(tag, { fragment: true }).children.find(node => node.type === 'element');
    if (!element) return tag;
    let changed = false;
    const props = element.properties;
    if (element.tagName === 'img') {
      const replacement = resolve(props.src);
      if (replacement !== undefined && replacement !== props.src) { props.src = replacement; changed = true; }
    }
    if (typeof props.srcSet === 'string' && !props.srcSet.includes('data:')) {
      const replacement = props.srcSet.split(',').map(candidate => {
        const [url, ...descriptor] = candidate.trim().split(/\s+/);
        return [resolve(url) ?? url, ...descriptor].join(' ');
      }).join(', ');
      if (replacement !== props.srcSet) { props.srcSet = replacement; changed = true; }
    }
    return changed ? hastToHtml(element) : tag;
  });
}

export function markdownImages(tree) {
  const definitions = new Map();
  visitTree(tree, node => { if (node.type === 'definition') definitions.set(node.identifier.toLowerCase(), node.url); });
  const images = [];
  visitTree(tree, node => {
    const line = node.position?.start.line ?? 1;
    if (node.type === 'image') images.push({ url: node.url, line });
    if (node.type === 'imageReference') images.push({ url: definitions.get(node.identifier.toLowerCase()), line });
    if (node.type === 'html') rewriteHtmlImages(node.value, url => { images.push({ url, line, html: true }); });
  });
  return images;
}

// Runs after Markdown image collection, before Astro marks images for bundling.
// This also covers reference-style images, which are resolved by the parser.
export function imageFallbackPlugin({ root = projectRoot } = {}) {
  return {
    name: 'blog-image-fallback',
    options: { position: true },
    element: { filter: ['img'], visit(node, ctx) {
      if (!ctx.fileURL) return;
      const file = fileURLToPath(ctx.fileURL);
      const original = node.properties.src;
      const resolved = resolveContentImage(original, file, { root, line: node.position?.start.line });
      if (!resolved) return;
      const url = relativeImage(file, resolved.file);
      if (typeof original === 'string') ctx.data.astro?.localImagePaths.delete(decodeURI(original));
      ctx.data.astro?.localImagePaths.add(url);
      ctx.setProperty(node, 'src', url);
    } },
    raw(node, ctx) {
      if (!ctx.fileURL) return;
      const file = fileURLToPath(ctx.fileURL);
      const value = rewriteHtmlImages(node.value, url => {
        if (url === fallbackUrl) return;
        return htmlImageUrl(resolveContentImage(url, file, { root, line: node.position?.start.line }));
      });
      if (value !== node.value) ctx.replaceNode(node, { type: 'raw', value });
    },
  };
}

// Availability is part of the content digest: adding/removing a file must
// invalidate the old fallback/import even when Markdown and JSON are unchanged.
export function imageInventory(root = projectRoot) {
  const files = [];
  function collect(directory) {
    if (!fs.existsSync(directory)) return;
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
      if (entry.name.startsWith('.')) continue;
      const file = path.join(directory, entry.name);
      if (entry.isDirectory()) collect(file);
      else if (entry.isFile() && imageExtension.test(file)) {
        const { size, mtimeMs } = fs.statSync(file);
        files.push([path.relative(root, file), size, mtimeMs]);
      }
    }
  }
  for (const directory of ['content', 'media', 'data/bangumi', 'site/public', 'tools/fixtures/posts']) collect(path.join(root, directory));
  return files.sort((a, b) => a[0].localeCompare(b[0], 'en'));
}

export async function warnSourceImages(root = projectRoot) {
  for (const directory of ['content', 'data/bangumi', ...(process.env.BLOG_SMOKE_TEST === '1' ? ['tools/fixtures/posts'] : [])]) {
    if (!fs.existsSync(path.join(root, directory))) continue;
    for (const file of await walk(path.join(root, directory))) {
      if (file.endsWith('/index.md')) {
        const raw = fs.readFileSync(file, 'utf8');
        const { data, body } = parseMarkdown(raw, file);
        const offset = raw.slice(0, raw.length - body.length).split('\n').length - 1;
        if (data.cover !== undefined) resolveContentImage(data.cover, file, { root });
        for (const { url, line, html } of markdownImages(markdownToMdast(body))) {
          const resolved = resolveContentImage(url, file, { root, line: offset + line });
          if (html) htmlImageUrl(resolved);
        }
      } else if (/\/(?:[1-9]\d*)\.json$/.test(file)) {
        const record = JSON.parse(fs.readFileSync(file, 'utf8'));
        const cover = record.subject?.cover ?? record.cover;
        if (cover?.local_path) resolveContentImage(cover.local_path, file, { root });
      }
    }
  }
}
