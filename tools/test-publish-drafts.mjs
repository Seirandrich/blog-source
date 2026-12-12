import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { publishDrafts, publishMarkdown } from './publish-drafts.mjs';

const article = draft => `---\ntitle: 草稿\ndate: 2024-12-27T22:37:06+08:00\ntags: [杂谈]\n${draft}\nunlisted: true\n---\n\n# 正文\n\n\`draft: true\`\n`;

async function workspace(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'blog-publish-drafts-'));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  const write = async (relative, text) => {
    const file = path.join(root, relative);
    await fs.mkdir(path.dirname(file), { recursive: true });
    await fs.writeFile(file, text);
    return file;
  };
  return { root, write };
}

test('publishing changes only the top-level boolean, preserving prose, comments and line endings', () => {
  for (const newline of ['\n', '\r\n']) {
    const source = ('\uFEFF---\ntitle: 中文标题\nsummary: |\n  draft: true\nsettings:\n  draft: true\ndraft: TRUE # 待发布\ndate: 2024-12-27T22:37:06+08:00\ntags: [杂谈]\nunlisted: true\n---\n\n```yaml\ndraft: true\n```\n![配图](./照片.png)\n').replaceAll('\n', newline);
    assert.equal(publishMarkdown(source, 'article.md'), source.replace('draft: TRUE # 待发布', 'draft: false # 待发布'));
  }
  for (const source of [article('draft: false'), article('# draft: true')]) {
    assert.equal(publishMarkdown(source, 'article.md'), source);
  }
});

test('ambiguous flags and malformed metadata are rejected without rewriting', () => {
  for (const flag of ['draft: "true"', 'draft: true\ndraft: false', 'draft: &shared true\nother: *shared', 'state: &shared true\ndraft: *shared']) {
    assert.throws(() => publishMarkdown(article(flag), 'broken.md'), /broken\.md/);
  }
  assert.throws(() => publishMarkdown('# 没有元信息\n\ndraft: true', 'broken.md'), /元信息/);
});

test('dry-run leaves all files intact; publishing covers articles and about but excludes fixtures and other files', async t => {
  const { root, write } = await workspace(t);
  const draft = article('draft: true # 保留注释');
  const first = await write('content/posts/first/index.md', draft);
  const about = await write('content/about/index.md', draft);
  const published = await write('content/posts/published/index.md', article('draft: false'));
  const implicit = await write('content/posts/implicit/index.md', article('# 没有 draft 字段'));
  const excluded = await Promise.all([
    write('tools/fixtures/posts/sample/index.md', draft),
    write('.work/bangumi-catalog/123/index.md', draft),
    write('content/posts/first/reference.md', draft),
    write('content/posts/first/image.png', 'image bytes'),
  ]);
  const files = [first, about, published, implicit, ...excluded];
  const before = new Map(await Promise.all(files.map(async file => [file, { bytes: await fs.readFile(file), mtime: (await fs.stat(file)).mtimeMs }])));
  const report = [];
  const expected = ['content/about/index.md', 'content/posts/first/index.md'];
  assert.deepEqual(await publishDrafts(root, { dryRun: true, report: line => report.push(line) }), expected);
  assert.match(report.at(-1), /文件未修改/);
  for (const file of files) {
    assert.deepEqual(await fs.readFile(file), before.get(file).bytes);
    assert.equal((await fs.stat(file)).mtimeMs, before.get(file).mtime);
  }
  assert.deepEqual(await publishDrafts(root, { report: () => {} }), expected);
  for (const file of [first, about]) {
    assert.equal(await fs.readFile(file, 'utf8'), draft.replace('draft: true # 保留注释', 'draft: false # 保留注释'));
  }
  for (const file of [published, implicit, ...excluded]) {
    assert.deepEqual(await fs.readFile(file), before.get(file).bytes);
    assert.equal((await fs.stat(file)).mtimeMs, before.get(file).mtime);
  }
  const after = (await fs.stat(first)).mtimeMs;
  assert.deepEqual(await publishDrafts(root, { report: () => {} }), []);
  assert.equal((await fs.stat(first)).mtimeMs, after);
  assert.deepEqual((await fs.readdir(path.dirname(first))).sort(), ['image.png', 'index.md', 'reference.md']);
});

test('invalid metadata elsewhere stops the batch before the first write', async t => {
  const { root, write } = await workspace(t);
  const draft = article('draft: true');
  const first = await write('content/posts/a/index.md', draft);
  await write('content/posts/z/index.md', article('draft: true\ndraft: false'));
  await assert.rejects(() => publishDrafts(root, { report: () => {} }), /z.*index\.md/);
  assert.equal(await fs.readFile(first, 'utf8'), draft);
});

test('symbolic links are refused without changing their targets', async t => {
  const { root, write } = await workspace(t);
  const target = await write('outside/index.md', article('draft: true'));
  await fs.mkdir(path.join(root, 'content/posts'), { recursive: true });
  await fs.symlink(path.dirname(target), path.join(root, 'content/posts/linked'));
  await assert.rejects(() => publishDrafts(root, { report: () => {} }), /符号链接/);
  assert.equal(await fs.readFile(target, 'utf8'), article('draft: true'));
});
