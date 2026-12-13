export const POSTS_PER_PAGE = 20;

/** @param {number} page */
export function postPageUrl(page) {
  return page === 1 ? '/' : `/page/${page}/`;
}

/**
 * @template {{ data: { slug: string, date: Date, pinned?: boolean, unlisted?: boolean } }} T
 * @param {T[]} posts Visible posts, with draft filtering already applied.
 */
export function paginatePosts(posts) {
  const listed = posts.filter(post => !post.data.unlisted).sort((a, b) =>
    Number(Boolean(b.data.pinned)) - Number(Boolean(a.data.pinned))
    || b.data.date.getTime() - a.data.date.getTime()
    || (a.data.slug < b.data.slug ? -1 : a.data.slug > b.data.slug ? 1 : 0));
  const totalPages = Math.max(1, Math.ceil(listed.length / POSTS_PER_PAGE));
  return Array.from({ length: totalPages }, (_, index) => ({
    posts: listed.slice(index * POSTS_PER_PAGE, (index + 1) * POSTS_PER_PAGE),
    currentPage: index + 1,
    totalPages,
    totalPosts: listed.length,
    previous: index > 0 ? postPageUrl(index) : undefined,
    next: index + 1 < totalPages ? postPageUrl(index + 2) : undefined,
  }));
}
