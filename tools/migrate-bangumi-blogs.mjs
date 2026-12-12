// One-time import. Markdown becomes authoritative; reruns never update posts.
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';
import YAML from 'yaml';
import { compressImage, sha256 } from './lib/images.mjs';
import { walk, parseMarkdown } from './lib/content.mjs';
import { convertBlogHtml, htmlText, markdownText, escapeMarkdown } from './lib/blog-html.mjs';
import { readBangumiItem } from '../site/lib/bangumi-references.mjs';

const exists = async file => fs.access(file).then(() => true, error => {
  if (error.code === 'ENOENT') return false;
  throw error;
});
const normalize = value => value.normalize('NFKC').replace(/[\p{P}\p{Z}\s]/gu, '').toLowerCase();
const json = value => JSON.stringify(value, null, 2) + '\n';

async function cachedFile(work, relative, expectedSha) {
  if (typeof relative !== 'string' || relative.split('/').includes('..') || path.isAbsolute(relative)) throw new Error('下载缓存路径无效');
  const file = path.join(work, relative);
  const actual = await fs.realpath(file);
  if (!actual.startsWith(await fs.realpath(work) + path.sep)) throw new Error('下载缓存路径越过临时目录');
  const content = await fs.readFile(file);
  if (sha256(content) !== expectedSha) throw new Error(`下载缓存摘要不符：${relative}`);
  return { file, content };
}

export async function migrateBlogs(root, { log = console.log } = {}) {
  const work = path.join(root, '.work/bangumi-blogs');
  const manifest = JSON.parse(await fs.readFile(path.join(work, 'manifest.json'), 'utf8'));
  if (manifest.schema_version !== 1 || manifest.username !== 'seiran' || !Array.isArray(manifest.articles)
      || !Array.isArray(manifest.discovered_ids) || !Array.isArray(manifest.failures)) throw new Error('日志下载清单格式或账号不符');
  const seen = new Set();
  const posts = [];
  const sourceRoot = path.join(root, 'content/posts');
  for (const file of await walk(sourceRoot)) {
    if (!file.endsWith('/index.md')) continue;
    const { data, body } = parseMarkdown(await fs.readFile(file, 'utf8'), file);
    posts.push({ file, data, text: normalize(markdownText(body)) });
  }
  const deleted = JSON.parse(await fs.readFile(path.join(root, 'config/deleted-posts.json'), 'utf8'));
  const report = { schema_version: 1, kind: 'bangumi_blog_one_time_migration',
    username: manifest.username, fetched_at: manifest.fetched_at,
    discovered_ids: manifest.discovered_ids, downloads_complete: manifest.complete,
    articles: [], failures: [...manifest.failures] };
  const reports = path.join(root, 'data/imports/bangumi');
  await fs.mkdir(reports, { recursive: true });
  const reportFile = path.join(reports, 'blogs-migration.json');
  const previous = await exists(reportFile) ? JSON.parse(await fs.readFile(reportFile, 'utf8')) : null;
  const imageCache = new Map();

  for (const row of manifest.articles) {
    let stage;
    try {
      if (!Number.isSafeInteger(row.id) || row.id <= 0 || seen.has(row.id) || !manifest.discovered_ids.includes(row.id)) throw new Error('日志下载 ID 无效或重复');
      seen.add(row.id);
      const { content } = await cachedFile(work, row.file, row.sha256);
      const article = JSON.parse(content);
      if (article.id !== row.id || article.username !== manifest.username || article.url !== `https://bangumi.tv/blog/${row.id}`
          || typeof article.title !== 'string' || !article.title.trim() || typeof article.body_html !== 'string'
          || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00\+08:00$/.test(article.date) || Number.isNaN(Date.parse(article.date))
          || !Array.isArray(article.subjects) || !Array.isArray(article.tags) || !article.tags.every(t => typeof t === 'string')
          || !Array.isArray(article.images) || !Array.isArray(article.assets)) throw new Error('日志缓存元信息不完整');
      const info = { id: article.id, title: article.title, source_url: article.url, date: article.date };
      const linked = posts.filter(p => p.data.source?.kind === 'bangumi-blog' && p.data.source.id === article.id);
      if (linked.length > 1) throw new Error('多篇本地文章关联了同一个 Bangumi 日志 ID，请先核对');
      if (linked.length) {
        const old = previous?.articles.find(r => r.id === article.id);
        report.articles.push({ ...old, ...info, status: 'kept', destination: path.relative(root, linked[0].file) });
        log(`日志 ${row.id}：已有 Markdown，保留。`);
        continue;
      }
      if (Object.values(deleted).some(p => normalize(p.title) === normalize(article.title))) {
        report.articles.push({ ...info, status: 'excluded_by_author' });
        log(`日志 ${row.id}：与作者删除清单匹配，不恢复。`);
        continue;
      }
      const remoteText = normalize(htmlText(article.body_html));
      const duplicates = posts.filter(p => normalize(p.data.title ?? '') === normalize(article.title)
        || (remoteText.length > 100 && (p.text === remoteText || p.text.endsWith(remoteText))));
      if (duplicates.length) {
        report.articles.push({ ...info, status: 'needs_duplicate_review', possible_matches: duplicates.map(p => path.relative(root, p.file)) });
        log(`日志 ${row.id}：可能与旧文章重复，已记入清单，暂不创建第二篇。`);
        continue;
      }
      const slug = `bangumi-blog-${row.id}`;
      const relative = `content/posts/${slug}`;
      const destination = path.join(root, relative);
      if (posts.some(p => p.data.slug === slug) || await exists(destination)) throw new Error(`${relative} 已存在，未覆盖`);
      const paths = new Map();
      const images = [];
      const buffers = new Map();
      for (const asset of article.assets) {
        if (!article.images.includes(asset.url) || paths.has(asset.url)) throw new Error('配图清单有重复或未知地址');
        const { file } = await cachedFile(work, asset.file, asset.sha256);
        let converted = imageCache.get(asset.sha256);
        if (!converted) {
          converted = await compressImage(file);
          imageCache.set(asset.sha256, converted);
        }
        const imageFile = `images/${converted.sha256.slice(0, 20)}${converted.extension}`;
        paths.set(asset.url, asset.replacement ? { path: './' + imageFile, alt: asset.replacement.alt } : './' + imageFile);
        buffers.set(imageFile, converted.buffer);
        images.push({ source_url: asset.url, file: `${relative}/${imageFile}`, source_sha256: asset.sha256,
          sha256: converted.sha256, source_bytes: asset.replacement ? null : converted.before, bytes: converted.after,
          method: asset.replacement ? 'author_approved_placeholder' : converted.method,
          ...(asset.replacement ? { replacement: asset.replacement, original_downloaded: false } : {}) });
      }
      if (paths.size !== article.images.length) throw new Error('配图尚未全部下载，未创建不完整文章');
      const converted = convertBlogHtml(article.body_html, article.url, paths);
      const bgm = [], pendingSubjects = [];
      for (const subject of article.subjects) {
        if (!Number.isSafeInteger(subject.id) || subject.id <= 0 || typeof subject.name !== 'string') throw new Error('关联作品格式无效');
        try { readBangumiItem(subject.id, path.join(root, 'data/bangumi')); bgm.push(subject.id); }
        catch (error) {
          // Missing profiles remain explicit links, never invented collections.
          if (await exists(path.join(root, 'data/bangumi', `${subject.id}.json`))
              || await exists(path.join(root, 'data/bangumi/subjects', `${subject.id}.json`))) throw error;
          pendingSubjects.push(subject);
        }
      }
      let body = converted.markdown;
      const placeholders = images.filter(image => image.replacement);
      if (placeholders.length) body += '\n<!-- 作者指定小珂占位；原图未下载，以下地址仅供日后补图：\n' + placeholders.map(image => image.source_url).join('\n') + '\n-->\n';
      if (article.subjects.length) {
        body += '\n## 关联条目\n\n' + article.subjects.map(subject => bgm.includes(subject.id)
          ? `[[bangumi:${subject.id}]]`
          : `[${escapeMarkdown(subject.name)}](https://bangumi.tv/subject/${subject.id})`).join('\n\n') + '\n';
      }
      const data = { id: `bangumi-blog:${article.id}`, title: article.title, slug, date: article.date,
        tags: ['杂谈'], bgm: [...new Set(bgm)], draft: true,
        source: { kind: 'bangumi-blog', id: article.id, url: article.url, username: article.username,
          date_precision: 'minute', tags: article.tags } };
      const markdown = '---\n' + YAML.stringify(data, { lineWidth: 0 }) + '---\n\n' + body;
      await fs.mkdir(sourceRoot, { recursive: true });
      stage = await fs.mkdtemp(path.join(work, `.stage-${row.id}-`));
      for (const [file, buffer] of buffers) {
        await fs.mkdir(path.dirname(path.join(stage, file)), { recursive: true });
        await fs.writeFile(path.join(stage, file), buffer, { flag: 'wx' });
      }
      await fs.writeFile(path.join(stage, 'index.md'), markdown, { flag: 'wx' });
      // Reserve the destination and move the fully prepared files individually.
      // A concurrent author-created directory causes EEXIST instead of overwrite.
      await fs.mkdir(destination);
      try {
        for (const file of await fs.readdir(stage)) await fs.rename(path.join(stage, file), path.join(destination, file));
      } catch (error) { throw new Error(`${relative} 写入未完成，请核对该目录：${error.message}`); }
      report.articles.push({ ...info, status: 'created', destination: `${relative}/index.md`,
        markdown_sha256: sha256(markdown), source_text_sha256: sha256(converted.sourceText),
        source_subject_ids: article.subjects.map(s => s.id), bgm: data.bgm, pending_subjects: pendingSubjects,
        images, placeholder_count: placeholders.length, warnings: converted.warnings });
      posts.push({ file: path.join(destination, 'index.md'), data, text: remoteText });
      log(`日志 ${row.id}：已迁入草稿，配图 ${images.length} 张${pendingSubjects.length ? `，关联资料待补 ${pendingSubjects.length} 项` : ''}。`);
    } catch (error) {
      report.failures.push({ id: row.id, reason: error.message });
      log(`日志 ${row.id} 尚未迁入：${error.message}`);
    } finally {
      if (stage) await fs.rm(stage, { recursive: true, force: true });
      await fs.writeFile(reportFile, json(report));
    }
  }
  const pending = report.articles.filter(r => r.status === 'needs_duplicate_review' || r.pending_subjects?.length || r.warnings?.length);
  report.content_complete = manifest.complete && !report.failures.length
    && !report.articles.some(r => r.status === 'needs_duplicate_review')
    && report.articles.length === manifest.discovered_ids.length;
  report.placeholder_count = report.articles.reduce((sum, r) => sum + (r.placeholder_count ?? 0), 0);
  report.pending_subject_ids = [...new Set(report.articles.flatMap(r => (r.pending_subjects ?? []).map(s => s.id)))];
  report.complete = report.content_complete && !pending.length;
  await fs.writeFile(reportFile, json(report));
  log(`迁移清单：${reportFile}`);
  log(`已处理 ${report.articles.length}/${manifest.discovered_ids.length} 篇；已有文章均未覆盖。新文章为草稿，尚未提交或发布。`);
  return report;
}

async function main(args) {
  if (args.includes('--help') || args.includes('-h')) {
    console.log('一次性迁入 seiran 的公开日志。\n用法：npm run blog:migrate [-- --offline | --resume]\n默认：下载后转为 Markdown 草稿；已有日志跳过，不同步修改。\n--offline  只转换已下载内容，不联网\n--resume   续传失败下载后转换\n本地正文、图片和来源信息进入 Git；原始 HTML 只在 .work。');
    return 0;
  }
  if (args.some(arg => !['--offline', '--resume'].includes(arg)) || args.includes('--offline') && args.includes('--resume')) throw new Error('只支持 --offline 或 --resume；使用 --help 查看用法');
  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
  if (!args.includes('--offline')) {
    const fetched = spawnSync('bash', ['tools/env.sh', 'run', 'python', '-B', 'tools/bangumi_blogs.py', ...(args.includes('--resume') ? ['--resume'] : [])], { cwd: root, stdio: 'inherit' });
    if (fetched.error) throw fetched.error;
    if (fetched.status !== 0) {
      console.error('下载尚未完整结束。已下载内容保留，可用 --resume 重试；本次未写入文章。');
      return 1;
    }
  }
  const report = await migrateBlogs(root);
  return report.complete ? 0 : 2;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { process.exitCode = await main(process.argv.slice(2)); }
  catch (error) { console.error(`日志迁移未完成：${error.message}`); process.exitCode = 1; }
}
