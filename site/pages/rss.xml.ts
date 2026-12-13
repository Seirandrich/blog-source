import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import { postTitle, postExcerpt } from '../lib/summaries';

function escapeXml(text: string): string {
  return text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;').replaceAll("'", '&apos;');
}

export const GET: APIRoute = async ({ site }) => {
  if (!site) throw new Error('RSS 需要在 astro.config.mjs 中设置 site。');
  // Even a local draft preview must only syndicate published, listed articles.
  const posts = (await getCollection('posts', ({ data }) => !data.draft && !data.unlisted))
    .sort((a, b) => b.data.date.getTime() - a.data.date.getTime() || a.data.slug.localeCompare(b.data.slug, 'en'));
  const items = posts.map(entry => {
    const title = postTitle(entry);
    const url = escapeXml(new URL(`/post/${entry.data.slug}/`, site).href);
    const description = `<p>${escapeXml(postExcerpt(entry.body ?? '', title))}</p>`;
    return `    <item>
      <title>${escapeXml(title)}</title>
      <link>${url}</link>
      <guid isPermaLink="true">${url}</guid>
      <pubDate>${entry.data.date.toUTCString()}</pubDate>
      <description>${escapeXml(description)}</description>
${entry.data.tags.map(tag => `      <category>${escapeXml(tag)}</category>`).join('\n')}
    </item>`;
  });
  return new Response(`<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>DuckNest</title>
    <link>${escapeXml(site.href)}</link>
    <description>DuckNest · 文章与随记。</description>
    <language>zh-CN</language>
    <atom:link href="${escapeXml(new URL('/rss.xml', site).href)}" rel="self" type="application/rss+xml" />
${items.join('\n')}
  </channel>
</rss>
`, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } });
};
