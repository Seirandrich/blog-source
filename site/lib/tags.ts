export function tagArchiveId(tag: string): string {
  return `tag-${tag}`;
}

export function tagArchiveUrl(tag: string): string {
  return `/archives/#${encodeURIComponent(tagArchiveId(tag))}`;
}
