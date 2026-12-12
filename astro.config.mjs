import { defineConfig } from 'astro/config';

const previewDrafts = process.env.BLOG_PREVIEW_DRAFTS === '1';

export default defineConfig({
  site: 'https://seirandrich.github.io',
  srcDir: './site',
  publicDir: './site/public',
  output: 'static',
  outDir: previewDrafts ? './.work/preview-dist' : './dist',
  cacheDir: previewDrafts ? './.cache/astro-preview' : './.cache/astro',
  trailingSlash: 'always',
  server: { host: '127.0.0.1', port: 4321 },
  vite: {
    server: {
      watch: {
        ignored: /(^|[/\\])\.(tools|venv|work|cache)([/\\]|$)/,
      },
    },
  },
});
