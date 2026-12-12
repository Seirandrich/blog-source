import { getCollection } from 'astro:content';

export async function visiblePosts() {
  const previewDrafts = import.meta.env.DEV || import.meta.env.BLOG_PREVIEW_DRAFTS === '1';
  const entries = await getCollection('posts', ({ data }) => previewDrafts || !data.draft);
  return entries.sort((a, b) => b.data.date.getTime() - a.data.date.getTime());
}

export function displayDate(date: Date) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: 'long', day: 'numeric',
  }).format(date);
}
