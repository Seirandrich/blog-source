import { getCollection } from 'astro:content';
import { markdownToMdast } from 'satteri';
import { collectBangumiReferences } from './bangumi-references.mjs';
import { paginatePosts } from './post-pagination.mjs';

export async function visiblePosts() {
  const previewDrafts = import.meta.env.DEV || import.meta.env.BLOG_PREVIEW_DRAFTS === '1';
  const entries = await getCollection('posts', ({ data }) => previewDrafts || !data.draft);
  return entries.map(entry => ({ ...entry, data: { ...entry.data,
    bgm: [...new Set([...entry.data.bgm, ...collectBangumiReferences(markdownToMdast(entry.body ?? '', { features: { math: true } }), entry.id)])],
  } })).sort((a, b) => b.data.date.getTime() - a.data.date.getTime());
}

export async function homePostPages() {
  return paginatePosts(await visiblePosts());
}

export function displayDate(date: Date) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: 'long', day: 'numeric',
  }).format(date);
}
