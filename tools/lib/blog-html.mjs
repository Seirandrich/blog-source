import { htmlToHast, markdownToMdast } from 'satteri';

export function escapeMarkdown(value) {
  return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replace(/([\\`*_{}\[\]#!|~$])/g, '\\$1')
    .replace(/^(\s*)([-+=])(?=\s)/gm, '$1\\$2').replace(/^(\s*\d+)([.)])(?=\s)/gm, '$1\\$2');
}

const textOf = node => node.type === 'text' ? node.value : (node.children ?? []).map(textOf).join('');
const BREAK = '\uE000';
const normalize = value => value.replace(/\s+/gu, '').normalize('NFC');

export function htmlText(html) {
  return textOf(htmlToHast(html, { fragment: true }));
}

export function markdownText(markdown) {
  const root = markdownToMdast(markdown);
  const visit = node => {
    if (node.type === 'html') return htmlText(node.value);
    if (['text', 'code', 'inlineCode', 'math', 'inlineMath'].includes(node.type)) return node.value;
    return (node.children ?? []).map(visit).join('');
  };
  return visit(root);
}

export function convertBlogHtml(html, baseUrl, imagePaths) {
  const tree = htmlToHast(html, { fragment: true });
  const warnings = [];
  const parts = node => (node.children ?? []).map(render).join('');
  function finish(value) {
    return value.replace(new RegExp(`(?:[ \\t]*${BREAK}){2,}[ \\t]*`, 'g'), '\n\n')
      .replace(new RegExp(`[ \\t]*${BREAK}[ \\t]*`, 'g'), '  \n')
      .replace(/\n[ \t]*\n(?:[ \t]*\n)+/g, '\n\n').trim();
  }
  function wrap(marker, value) {
    const trimmed = value.trim();
    if (!trimmed) return value;
    // Markdown delimiters touching punctuation within a word may remain
    // literal. Inline HTML preserves the author's exact punctuation and style.
    const tag = { '**': 'strong', '*': 'em', '~~': 'del' }[marker];
    const wrapped = /^[\p{P}\p{S}]|[\p{P}\p{S}]$/u.test(trimmed)
      ? `<${tag}>${trimmed}</${tag}>` : marker + trimmed + marker;
    return value.slice(0, value.indexOf(trimmed)) + wrapped + value.slice(value.indexOf(trimmed) + trimmed.length);
  }
  function href(value, kind = 'link') {
    try {
      const url = new URL(String(value ?? ''), baseUrl);
      if (!['http:', 'https:', ...(kind === 'link' ? ['mailto:'] : [])].includes(url.protocol) || url.username || url.password) return null;
      return url.href.replaceAll('<', '%3C').replaceAll('>', '%3E');
    } catch { return null; }
  }
  function render(node) {
    if (node.type === 'text') return escapeMarkdown(node.value.replace(/[\t\r\n ]+/g, ' '));
    if (node.type === 'comment') return '';
    if (node.type === 'root') return parts(node);
    const tag = node.tagName;
    const props = node.properties ?? {};
    if (['script', 'style', 'form', 'input', 'button'].includes(tag)) {
      warnings.push(`已排除正文中的 ${tag} 控件`);
      return '';
    }
    if (tag === 'br') return BREAK;
    if (tag === 'hr') return '\n\n---\n\n';
    if (tag === 'img') {
      const remote = href(props.src, 'image');
      const image = imagePaths.get(remote);
      if (!image) throw new Error(`正文图片尚未本地化：${remote ?? props.src}`);
      const local = typeof image === 'string' ? image : image.path;
      const alt = typeof image === 'string' ? props.alt ?? '' : image.alt ?? props.alt ?? '';
      return `![${escapeMarkdown(String(alt))}](${local})`;
    }
    if (tag === 'pre') {
      const code = textOf(node);
      const longest = Math.max(2, ...(code.match(/`+/g) ?? []).map(s => s.length));
      const fence = '`'.repeat(longest + 1);
      return `\n\n${fence}\n${code.replace(/\n$/, '')}\n${fence}\n\n`;
    }
    if (tag === 'code') {
      const value = textOf(node).replace(/\r?\n/g, ' ');
      const fence = '`'.repeat(Math.max(0, ...(value.match(/`+/g) ?? []).map(s => s.length)) + 1);
      return `${fence} ${value} ${fence}`;
    }
    if (tag === 'ul' || tag === 'ol') {
      const start = Number(props.start) || 1;
      const lines = (node.children ?? []).filter(n => n.tagName === 'li').map((item, i) => {
        const prefix = tag === 'ul' ? '- ' : `${start + i}. `;
        return prefix + finish(parts(item)).replaceAll('\n', '\n' + ' '.repeat(prefix.length));
      });
      return '\n\n' + lines.join('\n') + '\n\n';
    }
    if (tag === 'table') {
      const rows = [];
      function collect(n) {
        if (n.tagName === 'tr') rows.push(n);
        else for (const child of n.children ?? []) collect(child);
      }
      collect(node);
      if (rows.some(row => row.children.some(cell => Number(cell.properties?.colSpan ?? 1) !== 1 || Number(cell.properties?.rowSpan ?? 1) !== 1))) {
        throw new Error('日志表格含合并单元格，需要核对后转换，未静默丢弃排版');
      }
      const cells = rows.map(row => row.children.filter(n => ['td', 'th'].includes(n.tagName))
        .map(cell => finish(parts(cell)).replaceAll('\n', '<br>')));
      const width = Math.max(0, ...cells.map(row => row.length));
      if (!width) return '';
      const lines = cells.map(row => '| ' + Array.from({ length: width }, (_, i) => row[i] ?? '').join(' | ') + ' |');
      lines.splice(1, 0, '| ' + Array(width).fill('---').join(' | ') + ' |');
      return '\n\n' + lines.join('\n') + '\n\n';
    }
    if (['iframe', 'video', 'audio', 'embed', 'object'].includes(tag)) {
      const url = href(props.src ?? props.data);
      warnings.push(`嵌入的 ${tag} 已保留为原站链接`);
      return (url ? `\n\n[嵌入内容](<${url}>)\n\n` : '') + parts(node);
    }
    let value = parts(node);
    if (tag === 'a') {
      const url = href(props.href);
      if (!url) { warnings.push('已移除不可导航的链接地址，保留文字'); return value; }
      return value.trim() ? `[${value}](<${url}>)` : '';
    }
    if (['strong', 'b'].includes(tag)) return wrap('**', value);
    if (['em', 'i'].includes(tag)) return wrap('*', value);
    if (['del', 's', 'strike'].includes(tag)) return wrap('~~', value);
    if (tag === 'u') return `<u>${value}</u>`;
    if (/^h[1-6]$/.test(tag)) return '\n\n' + '#'.repeat(Number(tag[1])) + ' ' + value.trim() + '\n\n';
    if (tag === 'blockquote' || (tag === 'div' && (props.className ?? []).includes('quote'))) {
      return '\n\n' + finish(value).split('\n').map(line => '> ' + line).join('\n') + '\n\n';
    }
    if (tag === 'span' || tag === 'font') {
      const style = String(props.style ?? '');
      if (/font-weight\s*:\s*(?:bold|[6-9]00)/i.test(style)) value = wrap('**', value);
      if (/font-style\s*:\s*italic/i.test(style)) value = wrap('*', value);
      if (/text-decoration[^;]*line-through/i.test(style)) value = wrap('~~', value);
      if ((props.className ?? []).some(n => /spoiler|mask/i.test(n))) value = `<details><summary>剧透</summary>\n\n${finish(value)}\n\n</details>`;
      return value;
    }
    if (tag === 'details') return `<details>\n\n${finish(value)}\n\n</details>\n\n`;
    if (tag === 'summary') return `<summary>${value}</summary>\n\n`;
    if (['p', 'div', 'section', 'article', 'figure', 'figcaption'].includes(tag)) return '\n\n' + value.trim() + '\n\n';
    return value;
  }
  const markdown = finish(render(tree)) + '\n';
  // Compare text as well as markup. Do not silently accept a conversion that
  // drops a paragraph because source text happened to look like Markdown.
  const sourceText = normalize(textOf(tree));
  const resultText = normalize(markdownText(markdown));
  if (!warnings.length && sourceText !== resultText && !markdown.includes('<details>')) {
    let position = 0;
    while (position < sourceText.length && sourceText[position] === resultText[position]) position++;
    throw new Error(`HTML 转 Markdown 后第 ${position + 1} 字附近核对不一致：原文 ${JSON.stringify(sourceText.slice(position, position + 40))}，转换后 ${JSON.stringify(resultText.slice(position, position + 40))}；已停止该篇导入`);
  }
  return { markdown, warnings, sourceText };
}
