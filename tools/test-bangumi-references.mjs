import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { markdownToHtml, markdownToMdast } from 'satteri';
import { collectBangumiReferences, createBangumiReferencePlugins, readBangumiSubject, readBangumiItem, bangumiRecordPath, bangumiReferenceText } from '../site/lib/bangumi-references.mjs';

const fileURL = pathToFileURL(path.resolve('content/posts/example/index.md'));
const render = async (source, directory) => markdownToHtml(source, { fileURL, mdastPlugins: createBangumiReferencePlugins({ directory }), features: { smartPunctuation: false } }).html;

test('standalone references use the local cover and never insert collection comments or ratings', async () => {
  const result = await render('[[bangumi:56706]]\n\n本目录自己的 **评语**。');
  assert.match(result, /<aside class="bangumi-card" data-bangumi-id="56706">/);
  assert.match(result, /src="\.\.\/\.\.\/\.\.\/data\/bangumi\/thumbnails\/56706.jpg"/);
  assert.match(result, /本目录自己的 <strong>评语<\/strong>/);
  const { record } = readBangumiSubject(56706);
  assert.ok(!result.includes(record.collection.comment));
  assert.ok(!result.includes('lain.bgm.tv'));
});

test('inline references resolve the title; code and existing links remain literal', async () => {
  const result = await render('正文 [[bangumi:56706]]。\n\n`[[bangumi:999999999]]`\n\n```md\n[[bangumi:999999999]]\n```\n\n[普通链接](https://bangumi.tv/subject/56706)\n\n[包含 [[bangumi:999999999]] 的标题](https://example.com/)');
  assert.match(result, /正文 <a href="https:\/\/bangumi.tv\/subject\/56706">METAL GEAR SOLID V: THE PHANTOM PAIN<\/a>/);
  assert.match(result, /<code>\[\[bangumi:999999999\]\]<\/code>/);
  assert.match(result, />普通链接<\/a>/);
  assert.equal((result.match(/bangumi-card/g) ?? []).length, 0);
});

test('missing, malformed or unsafe keys fail with source context', async () => {
  for (const source of ['[[bangumi:0]]', '[[bangumi:001]]', '[[bangumi:abc]]', '[[bangumi:9007199254740993]]', '[[bangumi:56706]', '[[bangumi:999999999]]']) {
    await assert.rejects(() => render(source), /条目引用|Bangumi/);
  }
});

test('references form a deduplicated article index and readable summaries', () => {
  const source = '[[bangumi:56706]]\n\n再次 [[bangumi:56706]]；`[[bangumi:999999999]]`\n\n[外链](https://bangumi.tv/subject/123)';
  assert.deepEqual(collectBangumiReferences(markdownToMdast(source)), [56706]);
  assert.equal(bangumiReferenceText('游玩 [[bangumi:56706]]'), '游玩 METAL GEAR SOLID V: THE PHANTOM PAIN');
});

test('character references use a separate namespace and local thumbnail', async () => {
  const source = '[[bangumi:character:100656]]\n\n正文 [[bangumi:character:100656]]；`[[bangumi:character:0]]`';
  const result = await render(source);
  assert.match(result, /data-bangumi-type="character"/);
  assert.match(result, /alt="Arueshalae"/);
  assert.match(result, /thumbnails\/character-100656.jpg/);
  assert.match(result, /href="https:\/\/bangumi.tv\/character\/100656"/);
  assert.deepEqual(collectBangumiReferences(markdownToMdast(source)), ['character:100656']);
  assert.notEqual(bangumiRecordPath('character:100656'), bangumiRecordPath(100656));
  assert.equal(readBangumiItem('character:100656').record.collection, undefined);
  assert.equal(bangumiReferenceText('引用 [[bangumi:character:100656]]'), '引用 Arueshalae');
  for (const invalid of ['character:0', 'character:001', 'character:../1', 'person:9007199254740993', 'unknown:100656']) {
    await assert.rejects(() => render(`[[bangumi:${invalid}]]`), /条目引用|Bangumi/);
  }
});

test('uncollected subjects render with local covers and yield to a later real collection', async () => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'bangumi-subject-reference-'));
  try {
    await fs.mkdir(path.join(directory, 'subjects'));
    await fs.mkdir(path.join(directory, 'thumbnails'));
    await fs.copyFile(path.resolve('data/bangumi/thumbnails/56706.jpg'), path.join(directory, 'thumbnails/subject-56706.jpg'));
    const reference = { schema_version: 1, entity_type: 'subject', entity_id: 56706, subject_type: 'game',
      name: '外部作品', name_cn: '目录引用作品', info: '独立作品简介',
      cover: { local_path: '../thumbnails/subject-56706.jpg' } };
    const referencePath = path.join(directory, 'subjects/56706.json');
    await fs.writeFile(referencePath, JSON.stringify(reference));
    assert.equal(bangumiRecordPath(56706, directory), referencePath);
    const result = await render('[[bangumi:56706]]\n\n目录自己的评语。', directory);
    assert.match(result, /data-bangumi-id="56706"/);
    assert.match(result, /alt="外部作品"/);
    assert.match(result, /thumbnails\/subject-56706.jpg/);
    assert.match(result, /<p>游戏<\/p>/);
    assert.equal(readBangumiItem(56706, directory).record.collection, undefined);
    reference.info = '同步后更新的简介';
    await fs.writeFile(referencePath, JSON.stringify(reference));
    assert.match(await render('[[bangumi:56706]]', directory), /同步后更新的简介/);
    const collection = structuredClone(readBangumiSubject(56706).record);
    collection.subject.cover.local_path = null;
    await fs.writeFile(path.join(directory, '56706.json'), JSON.stringify(collection));
    assert.equal(bangumiRecordPath(56706, directory), path.join(directory, '56706.json'));
    assert.match(await render('[[bangumi:56706]]', directory), /METAL GEAR SOLID V: THE PHANTOM PAIN/);
    collection.collection.private = true;
    await fs.writeFile(path.join(directory, '56706.json'), JSON.stringify(collection));
    await assert.rejects(() => render('[[bangumi:56706]]', directory), /公开已完成/);
  } finally { await fs.rm(directory, { recursive: true, force: true }); }
});

test('metadata is escaped and thumbnail paths cannot cross the database boundary', async () => {
  const directory = await fs.mkdtemp(path.join(os.tmpdir(), 'bangumi-reference-'));
  try {
    const record = structuredClone(readBangumiSubject(56706).record);
    record.subject.name = '<script>not executable</script>';
    record.subject.cover.local_path = null;
    await fs.writeFile(path.join(directory, '56706.json'), JSON.stringify(record));
    const result = await render('[[bangumi:56706]]', directory);
    assert.match(result, /&lt;script&gt;/);
    assert.ok(!result.includes('<script>'));
    assert.ok(!result.includes('<img'));
    record.subject.cover.local_path = '../outside.jpg';
    await fs.writeFile(path.join(directory, '56706.json'), JSON.stringify(record));
    await assert.rejects(() => render('[[bangumi:56706]]', directory), /缩略图路径/);
    record.collection.private = true;
    await fs.writeFile(path.join(directory, '56706.json'), JSON.stringify(record));
    await assert.rejects(() => render('[[bangumi:56706]]', directory), /公开已完成/);
  } finally { await fs.rm(directory, { recursive: true, force: true }); }
});
