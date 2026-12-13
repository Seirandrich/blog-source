import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readBangumiSubject } from './bangumi-references.mjs';
import { relativeImage } from './image-fallback.mjs';

// Always rebuild this derived collection from the JSON files, even when Astro
// restores a content cache from a previous preview or build.
/** @returns {import('astro/loaders').Loader} */
export function bangumiReviewsLoader() {
  let cleanup;
  return {
    name: 'bangumi-reviews',
    async load({ config, store, parseData, watcher, logger }) {
      cleanup?.();
      const root = fileURLToPath(config.root);
      const directory = path.join(root, 'data/bangumi');

      async function reload() {
        const files = fs.readdirSync(directory).filter(file => /^[1-9]\d*\.json$/.test(file)).sort();
        const entries = [];
        for (const file of files) {
          const id = file.slice(0, -5);
          const { record, title, url, image } = readBangumiSubject(id, directory);
          const { subject, collection } = record;
          const filePath = path.join(directory, file);
          const data = await parseData({ id, filePath, data: {
            subjectId: record.subject_id,
            title,
            chineseTitle: subject.name_cn,
            type: subject.type,
            url,
            cover: image ? relativeImage(filePath, image) : undefined,
            rating: collection.rating,
            comment: collection.comment,
            date: collection.date,
            tags: collection.tags,
          } });
          entries.push({ id, data, filePath: path.relative(root, filePath).split(path.sep).join('/') });
        }
        // Validate the entire new snapshot before replacing the last good one.
        store.clear();
        for (const entry of entries) store.set(entry);
        const commentCount = entries.filter(entry => entry.data.comment.trim()).length;
        logger.info(`已从本地重新读取并重建 ${entries.length} 条收藏，其中 ${commentCount} 条有短评，${entries.length - commentCount} 条仅作收藏标记。`);
      }

      await reload();
      if (!watcher) return;
      let timer;
      let pending = Promise.resolve();
      const changed = file => {
        const relative = path.relative(directory, file).split(path.sep).join('/');
        if (!/^(?:[1-9]\d*\.json|thumbnails\/[1-9]\d*\.(?:jpg|jpeg|png|webp|gif|avif))$/.test(relative)) return;
        clearTimeout(timer);
        timer = setTimeout(() => {
          pending = pending.then(reload).catch(error => logger.error(`短评更新失败，保留上次有效内容：${error.message}`));
        }, 150);
      };
      watcher.add(directory);
      for (const event of ['add', 'change', 'unlink']) watcher.on(event, changed);
      cleanup = () => {
        clearTimeout(timer);
        for (const event of ['add', 'change', 'unlink']) watcher.off(event, changed);
      };
    },
  };
}
