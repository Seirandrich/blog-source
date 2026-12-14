import type { CollectionEntry } from 'astro:content';
import { markdownToMdast, htmlToHast, type MdastNode, type HastNode } from 'satteri';
import { bangumiReferenceText } from './bangumi-references.mjs';
import { stripAudioReferences } from './audio-references.mjs';

const omitted = new Set(['image', 'imageReference', 'code', 'definition', 'footnoteDefinition', 'footnoteReference', 'yaml', 'toml']);
const blocks = new Set(['root', 'blockquote', 'list', 'listItem', 'table', 'tableRow']);
const hiddenHtml = new Set(['script', 'style', 'iframe', 'template', 'pre', 'code', 'svg']);
const htmlBlocks = new Set(['p', 'div', 'section', 'article', 'ul', 'ol', 'li', 'table', 'tr', 'td', 'h1', 'h2', 'h3', 'h4']);

function plainText(node: MdastNode | HastNode): string {
  if (omitted.has(node.type)) return '';
  if (node.type === 'text') return bangumiReferenceText(node.value);
  if (node.type === 'inlineCode' || node.type === 'inlineMath' || node.type === 'math') return node.value;
  if (node.type === 'html') return plainText(htmlToHast(node.value, { fragment: true }));
  if (node.type === 'element' && hiddenHtml.has(node.tagName)) return '';
  if (node.type === 'break' || (node.type === 'element' && node.tagName === 'br')) return ' ';
  if ('children' in node) {
    const text = node.children.map(plainText).join(blocks.has(node.type) ? ' ' : '');
    return node.type === 'element' && htmlBlocks.has(node.tagName) ? ` ${text} ` : text;
  }
  return '';
}

function normalized(text: string): string {
  return text.replace(/\s+/gu, ' ').trim();
}

export function postTitle(entry: CollectionEntry<'posts'>): string {
  if (entry.data.title) return entry.data.title;
  const heading = markdownToMdast(entry.body ?? '').children.find(node => node.type === 'heading' && node.depth === 1);
  const title = heading && normalized(plainText(heading));
  if (!title) throw new Error(`${entry.id}: 请填写 title 或正文一级标题。`);
  return title;
}

export function postExcerpt(markdown: string, title: string, limit = 500): string {
  const tree = markdownToMdast(stripAudioReferences(markdown), { features: { math: true } });
  // A repeated article title should not take up space in the body excerpt.
  const body = tree.children.filter(node => !(node.type === 'heading' && node.depth === 1 && normalized(plainText(node)) === title));
  const text = normalized(body.map(plainText).join(' '));
  const characters = Array.from(new Intl.Segmenter('zh-CN', { granularity: 'grapheme' }).segment(text), item => item.segment);
  return characters.length <= limit ? text : characters.slice(0, limit - 1).join('').trimEnd() + '…';
}
