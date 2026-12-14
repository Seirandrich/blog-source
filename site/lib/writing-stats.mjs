import { markdownToHtml, htmlToHast } from 'satteri';
import { stripAudioReferences } from './audio-references.mjs';

// Brandon Adler, 2015-02-18: the first game's localization exceeded 700k
// words before release. This is a rounded comparison, not an exact script count.
export const pillarsText = {
  subjectId: 129094,
  words: 700_000,
  source: 'https://forums.obsidian.net/topic/69340-we-no-longer-have-the-portuguese-language/?comment=1571349&do=findComment',
};

const hiddenHtml = new Set(['script', 'style', 'iframe', 'template', 'pre', 'code', 'svg', 'math']);
const htmlBlocks = new Set(['p', 'div', 'section', 'article', 'blockquote', 'ul', 'ol', 'li', 'table', 'tr', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6']);

function plainText(node) {
  // Count the author's prose, never generated Bangumi titles or descriptions.
  if (node.type === 'text') return node.value.replace(/\[\[bangumi:[^\]\n]*\]\]/gu, ' ');
  if (node.type === 'element' && (hiddenHtml.has(node.tagName) || node.properties?.hidden || node.properties?.ariaHidden === 'true'
    || node.properties?.id === 'footnote-label')) return ' ';
  if (node.type === 'element' && node.tagName === 'br') return ' ';
  if (!node.children) return '';
  const text = node.children.map(plainText).join('');
  return node.type === 'element' && htmlBlocks.has(node.tagName) ? ` ${text} ` : text;
}

export function countChineseAndEnglish(text) {
  const prose = text
    .replace(/(?:https?:\/\/|www\.)[^\s<>"“”‘’，。！？；：（）【】]+/giu, ' ')
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/giu, ' ');
  const chinese = [...prose.matchAll(/\p{Script=Han}/gu)].length;
  // Match complete tokens first so accented/other scripts and alphanumeric IDs
  // aren't split into accidental English fragments. Han/Latin adjacency works.
  const tokens = prose.replace(/\p{Script=Han}/gu, ' ').match(/[\p{L}\p{M}\p{N}_]+(?:['’\-][\p{L}\p{M}\p{N}_]+)*/gu) ?? [];
  const english = tokens.filter(token => /^[A-Za-z]+(?:['’\-][A-Za-z]+)*$/.test(token)).length;
  return { chinese, english, total: chinese + english };
}

export function countMarkdownWriting(markdown) {
  // Parse the complete HTML fragment so inline raw HTML also respects hidden
  // elements. Do not run site plugins that add Bangumi cards or image fallbacks.
  const { html } = markdownToHtml(stripAudioReferences(markdown), { features: { math: true, smartPunctuation: false } });
  return countChineseAndEnglish(plainText(htmlToHast(html, { fragment: true })));
}

export function writingStats(posts, reviews) {
  const total = { chinese: 0, english: 0, total: 0 };
  const add = count => {
    for (const key of Object.keys(total)) total[key] += count[key];
  };
  for (const entry of posts) {
    // unlisted posts have published pages. Drafts and smoke fixtures do not
    // count, including during the local preview.
    if (entry.data.draft || entry.filePath?.replaceAll('\\', '/').includes('tools/fixtures/')) continue;
    add(countMarkdownWriting(entry.body ?? ''));
  }
  for (const entry of reviews) add(countChineseAndEnglish(entry.data.comment));
  return total;
}
