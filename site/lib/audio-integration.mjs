import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { audioFiles, resolveAudio } from './audio-references.mjs';

// Dev serves the same local files that a build copies into dist/audio/.
export function audioIntegration() {
  let root;
  return {
    name: 'blog-audio-assets',
    hooks: {
      'astro:config:setup': ({ config, updateConfig, addWatchFile }) => {
        root = path.join(fileURLToPath(config.root), 'data/audio');
        // Reload the Markdown processor as well as cached HTML after markup edits.
        addWatchFile(new URL('./site/lib/audio-references.mjs', config.root));
        addWatchFile(new URL('./site/lib/audio-integration.mjs', config.root));
        updateConfig({ vite: { plugins: [{
          name: 'blog-audio-assets',
          configureServer(server) {
            server.watcher.add(root);
            server.middlewares.use((req, res, next) => {
              const pathname = new URL(req.url, 'http://localhost').pathname;
              if (!pathname.startsWith('/audio/') || !['GET', 'HEAD'].includes(req.method)) return next();
              let asset;
              try { asset = resolveAudio(decodeURIComponent(pathname.slice('/audio/'.length)), root); }
              catch { res.statusCode = 404; res.end(); return; }
              const size = fs.statSync(asset.file).size;
              let start = 0, end = size - 1;
              res.setHeader('Content-Type', asset.type);
              res.setHeader('Accept-Ranges', 'bytes');
              // Browsers use byte ranges when seeking before a file has loaded.
              if (req.headers.range) {
                const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range);
                if (range) {
                  start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
                  end = range[1] && range[2] ? Math.min(Number(range[2]), end) : end;
                }
                if (!range || (!range[1] && !range[2]) || start > end || start >= size) {
                  res.statusCode = 416;
                  res.setHeader('Content-Range', `bytes */${size}`);
                  res.end(); return;
                }
                res.statusCode = 206;
                res.setHeader('Content-Range', `bytes ${start}-${end}/${size}`);
              }
              res.setHeader('Content-Length', end - start + 1);
              if (req.method === 'HEAD') { res.end(); return; }
              const stream = fs.createReadStream(asset.file, { start, end });
              stream.on('error', () => res.destroy());
              res.on('close', () => stream.destroy());
              stream.pipe(res);
            });
          },
        }] } });
      },
      'astro:build:done': ({ dir }) => {
        for (const asset of audioFiles(root)) {
          const destination = path.join(fileURLToPath(dir), 'audio', asset.relative);
          fs.mkdirSync(path.dirname(destination), { recursive: true });
          fs.copyFileSync(asset.file, destination);
        }
      },
    },
  };
}
