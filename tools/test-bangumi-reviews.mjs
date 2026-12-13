import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { EventEmitter } from 'node:events';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { bangumiReviewsLoader } from '../site/lib/bangumi-reviews-loader.mjs';
import { countReviewTags, filterReviewItems } from '../site/lib/review-filters.mjs';

async function fixture(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'bangumi-reviews-'));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  const directory = path.join(root, 'data/bangumi');
  await fs.mkdir(directory, { recursive: true });
  const original = JSON.parse(await fs.readFile('data/bangumi/56706.json', 'utf8'));
  const save = async (id, fields = {}) => {
    const record = structuredClone(original);
    record.subject_id = id;
    record.subject.cover.local_path = null;
    Object.assign(record.collection, fields);
    await fs.writeFile(path.join(directory, `${id}.json`), JSON.stringify(record));
  };
  const values = new Map([['stale', { id: 'stale' }]]);
  const watcher = new EventEmitter();
  watcher.add = () => {};
  t.after(() => watcher.removeAllListeners());
  const messages = new EventEmitter();
  const context = {
    config: { root: pathToFileURL(root + path.sep) },
    store: { clear: () => values.clear(), set: entry => values.set(entry.id, entry) },
    parseData: async ({ data }) => data,
    watcher,
    logger: { info: text => messages.emit('info', text), error: text => messages.emit('error-message', text) },
  };
  const changed = (event, file, message = 'info') => {
    const result = new Promise(resolve => messages.once(message, resolve));
    watcher.emit(event, path.join(directory, file));
    return result;
  };
  return { root, directory, save, values, context, changed };
}

test('every startup includes all collections, preserving empty comments and ratings without importing reference-only records', async t => {
  const { directory, save, values, context } = await fixture(t);
  await save(1, { comment: '第一行\n<script>纯文本</script>', date: '2024-01-03', rating: null });
  await save(2, { comment: ' \n ', rating: null, tags: [] });
  for (const kind of ['subjects', 'characters', 'persons']) {
    await fs.mkdir(path.join(directory, kind));
    await fs.writeFile(path.join(directory, kind, '3.json'), '{}');
  }
  const loader = bangumiReviewsLoader();
  await loader.load(context);
  assert.deepEqual([...values.keys()], ['1', '2']);
  assert.equal(values.get('2').data.comment, ' \n ');
  assert.equal(values.get('2').data.rating, null);
  assert.deepEqual(values.get('2').data.tags, []);
  assert.equal(values.get('1').data.date, '2024-01-03');
  assert.equal(values.get('1').data.rating, null);
  assert.equal(values.get('1').data.comment, '第一行\n<script>纯文本</script>');
  assert.equal(values.get('1').data.cover, undefined);
  assert.equal(values.get('1').data.title, 'METAL GEAR SOLID V: THE PHANTOM PAIN');
  assert.equal(values.get('1').data.chineseTitle, '潜龙谍影5 幻痛');

  const file = path.join(directory, '1.json');
  const before = await fs.stat(file);
  await save(1, { comment: '再次启动时读取的新短评' });
  await fs.utimes(file, before.atime, before.mtime);
  await save(2, { comment: '原来没有短评，现在有了' });
  await loader.load(context);
  assert.deepEqual([...values.keys()], ['1', '2']);
  assert.equal(values.get('1').data.comment, '再次启动时读取的新短评');
  assert.equal(context.watcher.listenerCount('change'), 1);
  await fs.unlink(file);
  await loader.load(context);
  assert.deepEqual([...values.keys()], ['2']);
});

test('preview keeps collection markers when comments or ratings are empty and updates them when filled', { timeout: 5000 }, async t => {
  const { directory, save, values, context, changed } = await fixture(t);
  await save(1, { comment: '旧短评' });
  await bangumiReviewsLoader().load(context);
  await save(2, { comment: '', rating: null, tags: [] });
  await changed('add', '2.json');
  assert.equal(values.get('2').data.comment, '');
  assert.equal(values.get('2').data.rating, null);
  await save(2, { comment: '新增短评', rating: 8 });
  await changed('change', '2.json');
  assert.equal(values.get('2').data.comment, '新增短评');
  assert.equal(values.get('2').data.rating, 8);
  await save(1, { comment: '修改后的短评', rating: 4 });
  await changed('change', '1.json');
  assert.equal(values.get('1').data.rating, 4);
  assert.equal(values.get('1').data.comment, '修改后的短评');
  await save(1, { comment: '', rating: null, tags: [] });
  await changed('change', '1.json');
  assert.equal(values.get('1').data.comment, '');
  assert.equal(values.get('1').data.rating, null);
  assert.deepEqual(values.get('1').data.tags, []);
  await fs.unlink(path.join(directory, '2.json'));
  await changed('unlink', '2.json');
  assert.deepEqual([...values.keys()], ['1']);
  await fs.unlink(path.join(directory, '1.json'));
  await changed('unlink', '1.json');
  assert.equal(values.size, 0);
});

test('invalid data fails startup; a failed live refresh retains the last complete snapshot and can retry', { timeout: 5000 }, async t => {
  const { directory, save, values, context, changed } = await fixture(t);
  await save(1, { comment: '有效短评' });
  const loader = bangumiReviewsLoader();
  await loader.load(context);
  await fs.writeFile(path.join(directory, '2.json'), '{broken');
  assert.match(await changed('add', '2.json', 'error-message'), /保留上次有效内容/);
  assert.deepEqual([...values.keys()], ['1']);
  await assert.rejects(() => loader.load(context), /无法读取本地记录/);
  await save(2, { comment: '修复后可读取' });
  await loader.load(context);
  assert.equal(values.size, 2);
  await save(2, { private: true });
  await assert.rejects(() => loader.load(context), /公开已完成收藏/);
  assert.equal(values.get('2').data.comment, '修复后可读取');
});

test('tag counts count each collection once, including collections without comments', () => {
  const entries = [
    { tags: ['RPG', 'RPG', '剧情, "科幻"'], comment: '' },
    { tags: ['RPG', 'ARPG'], comment: '评价' },
    { tags: [] },
    { tags: ['', '  '] },
  ];
  assert.deepEqual([...countReviewTags(entries)], [['RPG', 2], ['剧情, "科幻"', 1], ['ARPG', 1]]);
  assert.deepEqual([...countReviewTags([])], []);
  assert.deepEqual(entries[0].tags, ['RPG', 'RPG', '剧情, "科幻"']);
});

test('multiple exact tags, category and normalized text filters intersect without changing date order', () => {
  const entries = [
    { id: 4, type: 'game', tags: ['ARPG'], text: 'FINAL FANTASY 动作' },
    { id: 3, type: 'book', tags: ['RPG'], text: 'Final Fantasy 小说' },
    { id: 2, type: 'game', tags: ['RPG', '剧情, "科幻"'], text: 'Final Fantasy 剧情' },
    { id: 1, type: 'game', tags: [], text: '没有标签' },
  ];
  assert.deepEqual(filterReviewItems(entries, { tags: ['RPG'] }).map(item => item.id), [3, 2]);
  assert.deepEqual(filterReviewItems(entries, { tags: ['RPG', '剧情, "科幻"'] }).map(item => item.id), [2]);
  assert.deepEqual(filterReviewItems(entries, { type: 'game', query: ' ＦＩＮＡＬ ', tags: ['RPG', '剧情, "科幻"'] }).map(item => item.id), [2]);
  assert.deepEqual(filterReviewItems(entries, { type: 'book', tags: ['RPG', '剧情, "科幻"'] }), []);
  assert.deepEqual(filterReviewItems(entries, { tags: ['RPG', 'ARPG'] }), []);
  assert.deepEqual(filterReviewItems(entries, { tags: ['剧情, "科幻"'] }).map(item => item.id), [2]);
  assert.deepEqual(filterReviewItems(entries, { tags: ['RPG', 'RPG'] }).map(item => item.id), [3, 2]);
  assert.deepEqual(filterReviewItems(entries, { tags: ['不存在'] }), []);
  assert.deepEqual(filterReviewItems(entries, { tags: [] }), entries);
  assert.deepEqual(filterReviewItems(entries), entries);
  const counts = countReviewTags(filterReviewItems(entries, { type: 'game', query: 'Final' }));
  assert.deepEqual([...counts], [['ARPG', 1], ['RPG', 1], ['剧情, "科幻"', 1]]);
  assert.deepEqual([...countReviewTags(filterReviewItems(entries, { tags: ['RPG'] }))], [['RPG', 2], ['剧情, "科幻"', 1]]);
  assert.deepEqual([...countReviewTags(filterReviewItems(entries, { tags: ['RPG', '剧情, "科幻"'] }))], [['RPG', 1], ['剧情, "科幻"', 1]]);
  assert.deepEqual([...countReviewTags(filterReviewItems(entries, { type: 'book', tags: ['RPG', '剧情, "科幻"'] }))], []);
  assert.deepEqual([...countReviewTags(filterReviewItems(entries, { tags: [] }))], [['ARPG', 1], ['RPG', 2], ['剧情, "科幻"', 1]]);
});

test('JSON tag edits, added collections and removed collections refresh the derived tag counts', { timeout: 5000 }, async t => {
  const { directory, save, values, context, changed } = await fixture(t);
  const counts = () => [...countReviewTags([...values.values()].map(entry => entry.data))];
  await save(1, { tags: ['旧标签', '共同标签'], comment: '' });
  const loader = bangumiReviewsLoader();
  await loader.load(context);
  assert.deepEqual(counts(), [['旧标签', 1], ['共同标签', 1]]);

  await save(1, { tags: ['新标签', '共同标签'], comment: '' });
  await changed('change', '1.json');
  assert.deepEqual(counts(), [['新标签', 1], ['共同标签', 1]]);
  await save(2, { tags: ['共同标签'], comment: '新增收藏' });
  await changed('add', '2.json');
  assert.deepEqual(counts(), [['新标签', 1], ['共同标签', 2]]);
  await fs.unlink(path.join(directory, '1.json'));
  await changed('unlink', '1.json');
  assert.deepEqual(counts(), [['共同标签', 1]]);
  await save(2, { tags: [] });
  await loader.load(context);
  assert.deepEqual(counts(), []);
});
