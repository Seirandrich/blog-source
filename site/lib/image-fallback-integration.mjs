import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { walk } from '../../tools/lib/content.mjs';
import { exactImageExists, fallbackImage, fallbackUrl, htmlImageAssets, imageExtension, rewriteHtmlImages, warnMissingImage, warnSourceImages } from './image-fallback.mjs';

export function imageFallbackIntegration() {
  return {
    name: 'blog-image-fallback',
    hooks: {
      'astro:config:setup': async ({ config, updateConfig }) => {
        const root = fileURLToPath(config.root);
        await warnSourceImages(root);
        updateConfig({ vite: { plugins: [{
          name: 'blog-missing-image-import',
          enforce: 'pre',
          resolveId(source, importer) {
            if (!importer || (!source.startsWith('.') && !source.startsWith(root))) return;
            // Astro resolves these relative to the original content file,
            // rather than the generated module which carries the import.
            if (source.includes('astroContentImageFlag')) return;
            const [filename, suffix = ''] = source.split(/(?=[?#])/s, 2);
            if (!imageExtension.test(filename)) return;
            const target = path.resolve(path.dirname(importer.split('?')[0]), filename);
            if (exactImageExists(target)) return;
            warnMissingImage(importer, source);
            return fallbackImage + suffix;
          },
          configureServer(server) {
            server.middlewares.use((req, res, next) => {
              const pathname = decodeURIComponent(new URL(req.url, 'http://localhost').pathname);
              const asset = htmlImageAssets.get(pathname);
              if (asset && exactImageExists(asset)) {
                const extension = path.extname(asset).slice(1).toLowerCase();
                const subtype = { jpg: 'jpeg', svg: 'svg+xml', ico: 'x-icon' }[extension] ?? extension;
                res.setHeader('Content-Type', `image/${subtype}`);
                return fs.createReadStream(asset).pipe(res);
              }
              if (pathname !== fallbackUrl) {
                if (!imageExtension.test(pathname) || pathname.startsWith('/@') || pathname.startsWith('/_astro/')) return next();
                if (exactImageExists(path.join(root, 'site/public', pathname)) || exactImageExists(path.join(root, pathname))) return next();
                warnMissingImage(req.headers.referer ?? '开发预览', pathname);
              }
              res.setHeader('Content-Type', 'image/jpeg');
              fs.createReadStream(fallbackImage).pipe(res);
            });
            let refreshTimer;
            const refresh = file => {
              if (!imageExtension.test(file)) return;
              clearTimeout(refreshTimer);
              refreshTimer = setTimeout(() => {
                server.moduleGraph.invalidateAll();
                server.ws.send({ type: 'full-reload' });
              }, 200);
            };
            for (const event of ['add', 'change', 'unlink']) server.watcher.on(event, refresh);
            server.httpServer?.once('close', () => {
              clearTimeout(refreshTimer);
              for (const event of ['add', 'change', 'unlink']) server.watcher.off(event, refresh);
            });
          },
        }] } });
      },
      'astro:build:done': async ({ dir }) => {
        const output = fileURLToPath(dir);
        const destination = path.join(output, fallbackUrl.slice(1));
        fs.mkdirSync(path.dirname(destination), { recursive: true });
        fs.copyFileSync(fallbackImage, destination);
        for (const [url, source] of htmlImageAssets) {
          if (exactImageExists(source)) fs.copyFileSync(source, path.join(output, url));
        }
        // Literal HTML/CSS URLs do not go through Astro's asset imports.
        for (const file of await walk(output)) {
          if (!/\.(html|css)$/.test(file)) continue;
          const original = fs.readFileSync(file, 'utf8');
          const resolve = url => {
            if (typeof url === 'string' && /^(?:[a-z][a-z\d+.-]*:|\/\/|#)/i.test(url)) return;
            const pathname = decodeURIComponent((url ?? '').split(/[?#]/)[0]);
            const target = pathname.startsWith('/') ? path.join(output, pathname) : path.resolve(path.dirname(file), pathname);
            if (exactImageExists(target)) return;
            warnMissingImage(file, url);
            return fallbackUrl;
          };
          const rewritten = file.endsWith('.html') ? rewriteHtmlImages(original, resolve)
            : original.replace(/url\(\s*(['"]?)([^'"\s)]+)\1\s*\)/gi, (match, _quote, url) => {
              if (!imageExtension.test(url.split(/[?#]/)[0])) return match;
              const replacement = resolve(url);
              return replacement ? `url("${replacement}")` : match;
            });
          if (rewritten !== original) fs.writeFileSync(file, rewritten);
        }
      },
    },
  };
}
