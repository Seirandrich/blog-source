import { getCollection } from 'astro:content';

export const reviewTypes = { book: '书籍', anime: '动画', game: '游戏', music: '音乐', real: '三次元' };

export async function getReviews() {
  return (await getCollection('bangumiReviews')).map(entry => entry.data)
    .sort((a, b) => b.date.localeCompare(a.date) || b.subjectId - a.subjectId);
}
