import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { glob } from 'astro/loaders';
import { markdownToMdast } from 'satteri';
import { bangumiRecordPath, collectBangumiReferences } from './bangumi-references.mjs';

// Markdown's compiled result also depends on the referenced JSON and renderer.
// Include both so unchanged articles cannot keep outdated data or card markup.
export function bangumiGlob(options) {
  const loader = glob(options);
  return {
    name: 'bangumi-aware-glob',
    async load(context) {
      const root = fileURLToPath(context.config.root);
      const directory = path.join(root, 'data/bangumi');
      const renderer = fs.readFileSync(path.join(root, 'site/lib/bangumi-references.mjs'), 'utf8');
      await loader.load({
        ...context,
        generateDigest(input) {
          if (typeof input !== 'string' || !input.includes('[[bangumi:')) return context.generateDigest(input);
          const keys = collectBangumiReferences(markdownToMdast(input, { features: { math: true } }));
          return context.generateDigest({ markdown: input, renderer,
            bangumi: keys.map(key => [key, fs.readFileSync(bangumiRecordPath(key, directory), 'utf8')]),
          });
        },
      });
      const watcher = context.watcher;
      if (!watcher) return;
      watcher.add(directory);
      const affected = new Set();
      let timer;
      const changed = (file) => {
        const relative = path.relative(directory, file).split(path.sep).join('/');
        const match = /^(?:(subjects|characters|persons)\/)?([1-9]\d*)\.json$/.exec(relative);
        if (!match) return;
        const key = match[1] && match[1] !== 'subjects' ? `${match[1].slice(0, -1)}:${match[2]}` : Number(match[2]);
        for (const entry of context.store.values()) {
          if (!entry.body?.includes('[[bangumi:') || !entry.filePath) continue;
          if (collectBangumiReferences(markdownToMdast(entry.body, { features: { math: true } })).includes(key)) affected.add(path.resolve(root, entry.filePath));
        }
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => {
          for (const article of affected) watcher.emit('change', article);
          affected.clear();
        }, 100);
      };
      watcher.on('change', changed);
      watcher.on('add', changed);
      watcher.on('unlink', changed);
    },
  };
}
