import { defineConfig } from 'astro/config';
import { satteri } from '@astrojs/markdown-satteri';
import { mathPlugin } from './site/lib/markdown.mjs';
import { createBangumiReferencePlugins } from './site/lib/bangumi-references.mjs';
import { imageFallbackPlugin } from './site/lib/image-fallback.mjs';
import { imageFallbackIntegration } from './site/lib/image-fallback-integration.mjs';

const previewDrafts = process.env.BLOG_PREVIEW_DRAFTS === '1';
const previewSync = process.env.BLOG_PREVIEW_SYNC === '1';

export default defineConfig({
  site: 'https://seirandrich.github.io',
  srcDir: './site',
  publicDir: './site/public',
  output: 'static',
  outDir: previewDrafts ? './.work/preview-dist' : './dist',
  // A reused dev server reads .astro/data-store.json, not the build cache.
  // Write the forced preview sync there so its watcher can refresh the page.
  cacheDir: previewSync ? './.astro' : previewDrafts ? './.cache/astro-preview' : './.cache/astro',
  trailingSlash: 'always',
  integrations: [imageFallbackIntegration()],
  markdown: {
    processor: satteri({ features: { math: true, smartPunctuation: false }, mdastPlugins: [mathPlugin, ...createBangumiReferencePlugins()], hastPlugins: [imageFallbackPlugin()] }),
  },
  server: { host: '127.0.0.1', port: 4321 },
  vite: {
    server: {
      watch: {
        ignored: /(^|[/\\])\.(tools|venv|work|cache)([/\\]|$)/,
      },
    },
  },
});
