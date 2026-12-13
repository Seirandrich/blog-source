import test from 'node:test';
import assert from 'node:assert/strict';
import { paginatePosts } from '../site/lib/post-pagination.mjs';

const post = (id, options = {}) => ({ data: {
  slug: `post-${String(id).padStart(3, '0')}`, date: new Date(Date.UTC(2026, 0, id + 1)), ...options,
} });

test('empty, single and exact full pages have no extra trailing page', () => {
  for (const [count, lengths] of [[0, [0]], [1, [1]], [20, [20]], [21, [20, 1]], [40, [20, 20]], [41, [20, 20, 1]]]) {
    const pages = paginatePosts(Array.from({ length: count }, (_, id) => post(id)));
    assert.deepEqual(pages.map(page => page.posts.length), lengths);
    assert.ok(pages.every(page => page.totalPosts === count && page.totalPages === lengths.length));
    assert.equal(pages[0].previous, undefined);
    assert.equal(pages.at(-1).next, undefined);
  }
});

test('pagination preserves pin/date order, excludes hidden posts and lists each post once', () => {
  const input = [post(90, { unlisted: true, pinned: true }), ...Array.from({ length: 41 }, (_, id) => post(id, { pinned: id < 2 }))];
  const originalOrder = input.map(entry => entry.data.slug);
  const pages = paginatePosts(input);
  const slugs = pages.flatMap(page => page.posts.map(entry => entry.data.slug));
  assert.deepEqual(slugs, [1, 0, ...Array.from({ length: 39 }, (_, index) => 40 - index)].map(id => post(id).data.slug));
  assert.equal(new Set(slugs).size, 41);
  assert.deepEqual(input.map(entry => entry.data.slug), originalOrder);
  assert.deepEqual(pages.map(({ previous, next }) => [previous, next]), [
    [undefined, '/page/2/'], ['/', '/page/3/'], ['/page/2/', undefined],
  ]);
});

test('equal dates have a stable order regardless of collection enumeration', () => {
  const date = new Date('2026-01-01T00:00:00+08:00');
  const entries = [post(2, { date }), post(1, { date })];
  assert.deepEqual(paginatePosts(entries), paginatePosts([...entries].reverse()));
});
