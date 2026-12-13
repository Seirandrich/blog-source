/** @param {string} value */
export function normalizeReviewSearch(value) {
  return value.normalize('NFKC').toLocaleLowerCase();
}

/** @param {Iterable<{ tags: readonly string[] }>} items */
export function countReviewTags(items) {
  const counts = new Map();
  for (const item of items) {
    for (const tag of new Set(item.tags)) {
      if (tag.trim()) counts.set(tag, (counts.get(tag) ?? 0) + 1);
    }
  }
  return /** @type {Map<string, number>} */ (counts);
}

/**
 * @template {{ type: string, tags: readonly string[], text: string }} T
 * @param {T[]} items
 * @param {{ type?: string, query?: string, tags?: readonly string[] }} [filters]
 * @returns {T[]}
 */
export function filterReviewItems(items, { type = 'all', query = '', tags = [] } = {}) {
  const needle = normalizeReviewSearch(query.trim());
  return items.filter(item => (type === 'all' || item.type === type)
    && tags.every(tag => item.tags.includes(tag))
    && (!needle || normalizeReviewSearch(item.text).includes(needle)));
}
