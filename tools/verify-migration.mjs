import fs from 'node:fs/promises';
import path from 'node:path';
import assert from 'node:assert/strict';
import { sha256 } from './lib/images.mjs';
import { parseMarkdown } from './lib/content.mjs';

const source = process.argv[2];
if (!source) throw new Error('用法：node tools/verify-migration.mjs /path/to/Gridea');
const manifest = JSON.parse(await fs.readFile('data/migrations/gridea.json', 'utf8'));
const deleted = JSON.parse(await fs.readFile('config/deleted-posts.json', 'utf8'));
const adjustments = JSON.parse(await fs.readFile('data/migrations/gridea-adjustments.json', 'utf8'));
const exists = async file => fs.access(file).then(() => true, error => {
  if (error.code === 'ENOENT') return false;
  throw error;
});
const originals = (await fs.readdir(path.join(source, 'posts'))).filter(name => name.endsWith('.md')).sort();
assert.deepEqual(originals, manifest.articles.map(article => path.basename(article.source)).sort(), '旧文章清单与迁移记录不一致');
const originalImages = (await fs.readdir(path.join(source, 'post-images'))).filter(name => !name.startsWith('.')).sort();
assert.deepEqual(originalImages, [...new Set(manifest.images.filter(image => image.source.startsWith('post-images/')).map(image => path.basename(image.source)))].sort(), '旧图片清单与迁移记录不一致');
let count = 0;
let edited = 0;
for (const article of manifest.articles) {
  const original = await fs.readFile(path.join(source, article.source), 'utf8');
  if (sha256(original) !== article.sourceSha256) throw new Error(`旧文件变化：${article.source}`);
  if (Object.hasOwn(deleted, article.slug)) {
    assert.equal(await exists(article.destination), false, `已删除文章正文仍存在：${article.slug}`);
    continue;
  }
  const imported = await fs.readFile(article.destination, 'utf8');
  const currentBody = parseMarkdown(imported, article.destination).body;
  let body = parseMarkdown(original, article.source).body;
  for (const change of article.changes) {
    if (!body.includes(change.from)) throw new Error(`无法重放正文转换：${article.source}`);
    body = body.replace(change.from, () => change.to);
  }
  assert.equal(sha256(body), article.importedBodySha256, `无法重放初次迁移：${article.source}`);
  const baseline = imported.slice(0, imported.length - currentBody.length) + body;
  assert.equal(sha256(baseline), article.importedSha256, `文章元信息已改变：${article.destination}`);
  for (const change of adjustments.articles[article.slug]?.replacements ?? []) {
    assert.equal(body.split(change.from).length - 1, change.count, `变更次数不匹配：${article.slug}`);
    body = body.replaceAll(change.from, () => change.to);
  }
  if (body !== currentBody) throw new Error(`正文有未记录的变化：${article.source}`);
  if (sha256(imported) !== article.importedSha256) edited++;
  count++;
}
for (const asset of [...manifest.images, ...manifest.attachments]) {
  const change = adjustments.assets[asset.destination];
  const destination = change ? change.destination : asset.destination;
  if (change && destination !== asset.destination) {
    assert.equal(await exists(asset.destination), false, `已删除或合并的旧文件仍存在：${asset.destination}`);
  }
  if (destination !== null) {
    const bytes = await fs.readFile(destination);
    if (sha256(bytes) !== (change?.sha256 ?? asset.sha256)) throw new Error(`迁入资源不一致：${destination}`);
  }
  if (!asset.source.startsWith('https://')) {
    const original = await fs.readFile(path.join(source, asset.source));
    if (sha256(original) !== (asset.sourceSha256 ?? asset.sha256)) throw new Error(`原始资源已变化：${asset.source}`);
  }
}
const oldStatic = (await fs.readdir(path.join(source, 'static'))).filter(name => !name.startsWith('.')).map(name => `static/${name}`).sort();
assert.deepEqual(oldStatic, Object.keys(adjustments.staticPages).sort(), '旧静态页存在未处理项目');
for (const page of Object.values(adjustments.staticPages)) assert.equal(await exists(page.destination), true, `替换页面缺失：${page.destination}`);
console.log(`迁移验收通过：${manifest.articles.length} 份旧文，保留 ${count} 份（${count - edited} 份与初次迁入完全相同，${edited} 份仅有已记录的占位图变更），主动删除 ${Object.keys(deleted).length} 份。`);
console.log(`资源验收通过：${manifest.images.length} 条图片记录和 ${manifest.attachments.length} 条附件记录全部对应，删除、替换、归档及去重均可追溯；旧 404 已按要求替换。`);
