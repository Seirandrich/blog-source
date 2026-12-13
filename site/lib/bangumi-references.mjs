import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { exactImageExists, fallbackImage, warnMissingImage } from './image-fallback.mjs';

const types = { anime: '动画', real: '三次元', game: '游戏', book: '书籍', music: '音乐' };
const tokens = () => /\[\[bangumi:([^\]\n]*)\]\]/gu;
const literalNodes = new Set(['code', 'inlineCode', 'html', 'link', 'linkReference', 'image', 'imageReference', 'definition']);

export function parseBangumiKey(value) {
  if (typeof value !== 'string' && typeof value !== 'number') throw new Error('无效 Bangumi key');
  const match = /^(?:(character|person):)?([1-9]\d*)$/.exec(String(value));
  if (!match || !Number.isSafeInteger(Number(match[2]))) throw new Error(`无效 Bangumi key：${value}`);
  const kind = match[1] ?? 'subject', id = Number(match[2]);
  return { kind, id, key: kind === 'subject' ? id : `${kind}:${id}` };
}

export function bangumiRecordPath(key, directory = path.resolve('data/bangumi')) {
  const { kind, id } = parseBangumiKey(key);
  if (kind === 'subject' && !fs.existsSync(path.join(directory, `${id}.json`))) return path.join(directory, 'subjects', `${id}.json`);
  return path.join(directory, kind === 'subject' ? '' : `${kind}s`, `${id}.json`);
}

function localImage(relative, key, kind, directory, file, referenceOnly = false) {
  if (relative == null) return undefined;
  const prefix = kind === 'subject' && !referenceOnly ? 'thumbnails/' : `\\.\\./thumbnails/${kind}-`;
  if (!new RegExp(`^${prefix}${key}\\.(jpg|jpeg|png|webp|gif|avif)$`).test(relative)) throw new Error(`${file}：缩略图路径或 key 不符`);
  const image = path.resolve(path.dirname(file), relative);
  if (!exactImageExists(image)) {
    warnMissingImage(file, relative);
    return fallbackImage;
  }
  const stat = fs.statSync(image);
  const root = fs.realpathSync(directory) + path.sep;
  if (!fs.realpathSync(image).startsWith(root) || !stat.isFile() || stat.size <= 0 || stat.size > 3_000_000) throw new Error(`${file}：缩略图无效、越界或超过 3 MB`);
  return image;
}

export function readBangumiSubject(key, directory = path.resolve('data/bangumi')) {
  if (!/^[1-9]\d*$/.test(String(key)) || !Number.isSafeInteger(Number(key))) throw new Error(`无效 Bangumi key：${key}`);
  const file = path.join(directory, `${key}.json`);
  let record;
  try { record = JSON.parse(fs.readFileSync(file, 'utf8')); }
  catch (error) { throw new Error(`Bangumi ${key}：无法读取本地记录 ${file}（${error.code ?? 'JSON 格式错误'}）`); }
  const { subject, collection } = record;
  if (record.schema_version !== 1 || record.subject_id !== Number(key) || !subject || !collection || collection.private !== false || collection.status !== 'done'
    || !types[subject.type] || typeof subject.name !== 'string' || !subject.name || typeof subject.name_cn !== 'string' || typeof subject.info !== 'string') {
    throw new Error(`${file}：不是有效的公开已完成收藏记录`);
  }
  const image = localImage(subject.cover?.local_path, key, 'subject', directory, file);
  return { record, key: Number(key), kind: 'subject', info: subject.info, title: subject.name, type: types[subject.type], image,
    url: `https://bangumi.tv/subject/${key}` };
}

export function readBangumiItem(key, directory = path.resolve('data/bangumi')) {
  const { kind, id } = parseBangumiKey(key);
  if (kind === 'subject' && fs.existsSync(path.join(directory, `${id}.json`))) return readBangumiSubject(id, directory);
  const file = bangumiRecordPath(key, directory);
  let record;
  try { record = JSON.parse(fs.readFileSync(file, 'utf8')); }
  catch { throw new Error(`Bangumi ${key}：无法读取本地记录 ${file}`); }
  if (record.schema_version !== 1 || record.entity_type !== kind || record.entity_id !== id
      || typeof record.name !== 'string' || !record.name || typeof record.name_cn !== 'string' || typeof record.info !== 'string'
      || !record.cover || record.collection !== undefined
      || (kind === 'subject' ? !types[record.subject_type] : record.subject_type !== undefined)) throw new Error(`${file}：不是有效的引用资料`);
  return { record, key: id, kind, info: record.info, title: record.name,
    type: kind === 'subject' ? types[record.subject_type] : kind === 'character' ? '角色' : '人物', url: `https://bangumi.tv/${kind}/${id}`,
    image: localImage(record.cover.local_path, id, kind, directory, file, true) };
}

function references(text, where) {
  const found = [...text.matchAll(tokens())];
  for (const match of found) {
    try { parseBangumiKey(match[1]); }
    catch { throw new Error(`${where}：无效条目引用 ${match[0]}`); }
  }
  if (text.replace(tokens(), '').includes('[[bangumi:')) throw new Error(`${where}：条目引用缺少结尾 ]]`);
  return found;
}

export function collectBangumiReferences(tree, filename = 'Markdown') {
  const ids = new Set();
  function visit(node) {
    if (literalNodes.has(node.type)) return;
    if (node.type === 'text') for (const match of references(node.value, `${filename}:${node.position?.start.line ?? '?'}`)) ids.add(parseBangumiKey(match[1]).key);
    for (const child of node.children ?? []) visit(child);
  }
  visit(tree);
  return [...ids];
}

export function bangumiReferenceText(text) {
  return text.replace(tokens(), (_, key) => readBangumiItem(key).title);
}

export function createBangumiReferencePlugins({ directory = path.resolve('data/bangumi') } = {}) {
  const textNode = value => ({ type: 'text', value });
  const paragraph = children => ({ type: 'paragraph', children });
  const link = item => ({ type: 'link', url: item.url, children: [textNode(item.title)] });
  function itemFor(key, node, ctx) {
    try { return readBangumiItem(key, directory); }
    catch (error) { throw new Error(`${ctx.fileURL ?? 'Markdown'}:${node.position?.start.line ?? '?'}: ${error.message}`); }
  }
  return [
    {
      name: 'bangumi-card',
      options: { position: true },
      paragraph(node, ctx) {
        if (node.children.length !== 1 || node.children[0].type !== 'text') return;
        const value = node.children[0].value.trim();
        if (!/^\[\[bangumi:[^\]\n]*\]\]$/.test(value)) return;
        const match = references(value, String(ctx.fileURL ?? 'Markdown'))[0];
        const item = itemFor(match[1], node, ctx);
        const children = [];
        if (item.image) {
          if (!ctx.fileURL) throw new Error('条目图片需要 Markdown 文件路径');
          const relative = path.relative(path.dirname(fileURLToPath(ctx.fileURL)), item.image).split(path.sep).join('/');
          children.push(paragraph([{ type: 'image', url: relative, alt: item.title, title: null }]));
        }
        children.push(paragraph([{ type: 'strong', children: [link(item)] }]));
        children.push(paragraph([textNode(item.type)]));
        if (item.info) children.push(paragraph([textNode(item.info)]));
        ctx.replaceNode(node, { type: 'blockquote', data: { hName: 'aside', bangumiCard: true,
          hProperties: { className: ['bangumi-card'], 'data-bangumi-id': String(item.key),
            ...(item.kind === 'subject' ? {} : { 'data-bangumi-type': item.kind }) } }, children });
      },
    },
    {
      name: 'bangumi-inline',
      options: { position: true },
      text(node, ctx) {
        let parent = ctx.parent(node);
        while (parent) {
          if (literalNodes.has(parent.type) || parent.data?.bangumiCard) return;
          parent = ctx.parent(parent);
        }
        const matches = references(node.value, `${ctx.fileURL ?? 'Markdown'}:${node.position?.start.line ?? '?'}`);
        if (!matches.length) return;
        let offset = 0;
        const result = [];
        for (const match of matches) {
          if (match.index > offset) result.push(textNode(node.value.slice(offset, match.index)));
          result.push(link(itemFor(match[1], node, ctx)));
          offset = match.index + match[0].length;
        }
        if (offset < node.value.length) result.push(textNode(node.value.slice(offset)));
        ctx.replaceNode(node, result);
      },
    },
  ];
}
