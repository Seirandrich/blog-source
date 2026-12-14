import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { glob } from 'astro/loaders';
import { markdownToMdast } from 'satteri';
import { bangumiRecordPath, collectBangumiReferences } from './bangumi-references.mjs';
import { imageExtension, imageInventory, relativeImage, resolveContentImage } from './image-fallback.mjs';

// Markdown's compiled result also depends on the referenced JSON and renderer.
// Include both so unchanged articles cannot keep outdated data or card markup.
export function bangumiGlob(options) {
  const loader = glob(options);
  let cleanup;
  return {
    name: 'bangumi-aware-glob',
    async load(context) {
      cleanup?.();
      const root = fileURLToPath(context.config.root);
      const directory = path.join(root, 'data/bangumi');
      const renderer = fs.readFileSync(path.join(root, 'site/lib/bangumi-references.mjs'), 'utf8');
      const imageRenderer = fs.readFileSync(path.join(root, 'site/lib/image-fallback.mjs'), 'utf8');
      const audioRenderer = fs.readFileSync(path.join(root, 'site/lib/audio-references.mjs'), 'utf8');
      let images = imageInventory(root);
      await loader.load({
        ...context,
        parseData(entry) {
          if (entry.data.cover !== undefined) {
            const resolved = resolveContentImage(entry.data.cover, entry.filePath, { root });
            if (resolved) entry = { ...entry, data: { ...entry.data, cover: relativeImage(entry.filePath, resolved.file) } };
          }
          return context.parseData(entry);
        },
        generateDigest(input) {
          const keys = typeof input === 'string' && input.includes('[[bangumi:')
            ? collectBangumiReferences(markdownToMdast(input, { features: { math: true } })) : [];
          return context.generateDigest({ markdown: input, renderer, imageRenderer, audioRenderer, images,
            bangumi: keys.map(key => [key, fs.readFileSync(bangumiRecordPath(key, directory), 'utf8')]),
          });
        },
      });
      const watcher = context.watcher;
      if (!watcher) return;
      watcher.add(directory);
      for (const location of ['content', 'media', 'site/public', 'tools/fixtures/posts']) watcher.add(path.join(root, location));
      const affected = new Set();
      let timer;
      let imagesChanged = false;
      const changed = (file) => {
        const relative = path.relative(directory, file).split(path.sep).join('/');
        const match = /^(?:(subjects|characters|persons)\/)?([1-9]\d*)\.json$/.exec(relative);
        const imageChanged = imageExtension.test(file);
        if (!match && !imageChanged) return;
        if (imageChanged) imagesChanged = true;
        const key = match && (match[1] && match[1] !== 'subjects' ? `${match[1].slice(0, -1)}:${match[2]}` : Number(match[2]));
        for (const entry of context.store.values()) {
          if (!entry.filePath) continue;
          if (imageChanged || (entry.body?.includes('[[bangumi:') && collectBangumiReferences(markdownToMdast(entry.body, { features: { math: true } })).includes(key))) affected.add(path.resolve(root, entry.filePath));
        }
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => {
          if (imagesChanged) images = imageInventory(root);
          imagesChanged = false;
          for (const article of affected) watcher.emit('change', article);
          affected.clear();
        }, 100);
      };
      watcher.on('change', changed);
      watcher.on('add', changed);
      watcher.on('unlink', changed);
      cleanup = () => {
        clearTimeout(timer);
        for (const event of ['change', 'add', 'unlink']) watcher.off(event, changed);
      };
    },
  };
}
