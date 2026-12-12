import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import sharp from 'sharp';
import { markdownToHtml } from 'satteri';
import { createBangumiReferencePlugins } from '../site/lib/bangumi-references.mjs';
import { convertBlogHtml } from './lib/blog-html.mjs';
import { sha256 } from './lib/images.mjs';
import { parseMarkdown } from './lib/content.mjs';
import { migrateBlogs } from './migrate-bangumi-blogs.mjs';

test('preserves paragraphs, literals, emphasis, quotes, lists and images', () => {
  const html = '第一行<br>第二行<br><br>新段 **不是原站加粗** $5 &amp; &lt;x&gt;<b>重点</b><span style="text-decoration:line-through">删除线</span>'
    + '<blockquote>引用<br>下一行</blockquote><ul><li>甲</li><li>乙</li></ul><img src="//lain.bgm.tv/test.png">';
  const result = convertBlogHtml(html, 'https://bangumi.tv/blog/1', new Map([['https://lain.bgm.tv/test.png', './images/test.png']]));
  assert.match(result.markdown, /第一行  \n第二行\n\n新段/);
  assert.match(result.markdown, /\\\*\\\*不是原站加粗/);
  assert.match(result.markdown, /\*\*重点\*\*/);
  assert.match(result.markdown, /~~删除线~~/);
  assert.match(result.markdown, /> 引用/);
  assert.match(result.markdown, /!\[\]\(\.\/images\/test.png\)/);
  assert.equal(result.warnings.length, 0);
});

test('tables, code, and dangerous or missing resources are handled explicitly', () => {
  const html = '<table><tr><th>列一</th><th>列二</th></tr><tr><td>甲</td><td>乙</td></tr></table><pre><code>a &lt; b\n`code`</code></pre>';
  assert.match(convertBlogHtml(html, 'https://bangumi.tv/blog/1', new Map()).markdown, /\| 列一 \| 列二 \|/);
  assert.throws(() => convertBlogHtml('<img src="/missing.jpg">', 'https://bangumi.tv/blog/1', new Map()), /尚未本地化/);
  const unsafe = convertBlogHtml('<a href="javascript:alert(1)">保留文字</a><script>bad()</script>', 'https://bangumi.tv/blog/1', new Map());
  assert.equal(unsafe.markdown.trim(), '保留文字');
  assert.equal(unsafe.warnings.length, 2);
  assert.match(convertBlogHtml('游戏<span style="text-decoration:line-through">, 点评</span>.', 'https://bangumi.tv/blog/1', new Map()).markdown, /<del>, 点评<\/del>/);
});

async function fixture(callback) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'blog-migrate-test-'));
  try {
    const work = path.join(root, '.work/bangumi-blogs');
    await fs.mkdir(path.join(work, 'images'), { recursive: true });
    await fs.mkdir(path.join(root, 'content/posts'), { recursive: true });
    await fs.mkdir(path.join(root, 'config'));
    await fs.writeFile(path.join(root, 'config/deleted-posts.json'), '{}');
    const picture = await sharp({ create: { width: 20, height: 10, channels: 3, background: '#469' } }).png().toBuffer();
    await fs.writeFile(path.join(work, 'images/test.png'), picture);
    const article = { id: 1, username: 'seiran', url: 'https://bangumi.tv/blog/1', title: '导入标题', date: '2024-02-29T23:04:00+08:00',
      tags: ['游戏'], subjects: [], body_html: '我的正文<br><br><img src="//lain.bgm.tv/test.png">', images: ['https://lain.bgm.tv/test.png'],
      assets: [{ url: 'https://lain.bgm.tv/test.png', file: 'images/test.png', sha256: sha256(picture) }] };
    const raw = JSON.stringify(article);
    await fs.writeFile(path.join(work, 'article.json'), raw);
    const manifest = { schema_version: 1, username: 'seiran', discovered_ids: [1], complete: true, failures: [],
      articles: [{ id: 1, file: 'article.json', sha256: sha256(raw) }] };
    await fs.writeFile(path.join(work, 'manifest.json'), JSON.stringify(manifest));
    await callback(root, work, article);
  } finally { await fs.rm(root, { recursive: true, force: true }); }
}

test('one-time import preserves date, stores local image and never overwrites edits', async () => fixture(async root => {
  const report = await migrateBlogs(root, { log() {} });
  assert.equal(report.complete, true);
  const file = path.join(root, report.articles[0].destination);
  const raw = await fs.readFile(file, 'utf8');
  const { data, body } = parseMarkdown(raw, file);
  assert.equal(data.draft, true);
  assert.equal(data.date, '2024-02-29T23:04:00+08:00');
  assert.deepEqual(data.tags, ['杂谈']);
  assert.deepEqual(data.source.tags, ['游戏']);
  assert.ok((await fs.stat(path.join(root, report.articles[0].images[0].file))).size < 3_000_000);
  assert.ok(body.includes('./images/'));
  await fs.writeFile(file, raw + '\n本地新增的文字\n');
  const before = await fs.stat(file);
  const again = await migrateBlogs(root, { log() {} });
  assert.equal(again.articles[0].status, 'kept');
  assert.equal((await fs.stat(file)).mtimeMs, before.mtimeMs);
  assert.ok((await fs.readFile(file, 'utf8')).endsWith('本地新增的文字\n'));
}));

test('corrupt image and possible duplicate cannot silently create a post', async () => fixture(async (root, work) => {
  await fs.writeFile(path.join(work, 'images/test.png'), 'corrupt');
  let report = await migrateBlogs(root, { log() {} });
  assert.equal(report.complete, false);
  assert.match(report.failures[0].reason, /摘要不符/);
  const old = path.join(root, 'content/posts/old');
  await fs.mkdir(old);
  await fs.writeFile(path.join(old, 'index.md'), '---\ntitle: 导入标题\nslug: old\ndate: 2020-01-01T00:00:00+08:00\n---\n旧内容');
  report = await migrateBlogs(root, { log() {} });
  assert.equal(report.articles[0].status, 'needs_duplicate_review');
  assert.deepEqual(await fs.readdir(path.join(root, 'content/posts')), ['old']);
}));

test('related subjects render as local cards; unavailable profiles stay readable and explicit', async () => fixture(async (root, work, article) => {
  article.subjects = [{ id: 101, name: '已有资料' }, { id: 102, name: '尚无资料' }];
  const raw = JSON.stringify(article);
  await fs.writeFile(path.join(work, 'article.json'), raw);
  const manifestFile = path.join(work, 'manifest.json');
  const manifest = JSON.parse(await fs.readFile(manifestFile, 'utf8'));
  manifest.articles[0].sha256 = sha256(raw);
  await fs.writeFile(manifestFile, JSON.stringify(manifest));
  const directory = path.join(root, 'data/bangumi');
  await fs.mkdir(path.join(directory, 'subjects'), { recursive: true });
  await fs.mkdir(path.join(directory, 'thumbnails'));
  await fs.copyFile(path.join(work, 'images/test.png'), path.join(directory, 'thumbnails/subject-101.png'));
  await fs.writeFile(path.join(directory, 'subjects/101.json'), JSON.stringify({
    schema_version: 1, entity_type: 'subject', entity_id: 101, subject_type: 'book',
    name: '已有资料', name_cn: '', info: '', cover: { local_path: '../thumbnails/subject-101.png' },
  }));
  const report = await migrateBlogs(root, { log() {} });
  const file = path.join(root, report.articles[0].destination);
  const { data, body } = parseMarkdown(await fs.readFile(file, 'utf8'), file);
  const html = markdownToHtml(body, { fileURL: pathToFileURL(file), mdastPlugins: createBangumiReferencePlugins({ directory }) }).html;
  assert.deepEqual(data.bgm, [101]);
  assert.deepEqual(report.pending_subject_ids, [102]);
  assert.equal(report.complete, false);
  assert.match(html, /<h2[^>]*>关联条目<\/h2>/);
  assert.match(html, /<aside class="bangumi-card" data-bangumi-id="101">/);
  assert.match(html, /thumbnails\/subject-101.png/);
  assert.match(html, /href="https:\/\/bangumi.tv\/subject\/102">尚无资料<\/a>/);
  assert.ok(!html.includes('[[bangumi:'));
}));
