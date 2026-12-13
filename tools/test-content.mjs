import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import sharp from 'sharp';
import { compressImage, MAX_IMAGE_BYTES } from './lib/images.mjs';
import { parseMarkdown } from './lib/content.mjs';

for (const newline of ['\n', '\r\n']) {
  const title = 'HKSpeedRun: GitS, Gunpla, et al.';
  const source = ['---', `title: ${title}`, '---', '# 正文'].join(newline);
  assert.throws(() => parseMarkdown(source, 'article.md'), error => {
    assert.match(error.message, /article\.md:2:8: YAML 元信息格式错误/);
    assert.match(error.message, /at line 2, column 8/);
    assert.equal(error.cause.code, 'BLOCK_AS_IMPLICIT_KEY');
    return true;
  });
  const valid = source.replace(`title: ${title}`, `title: "${title}"`);
  assert.deepEqual(parseMarkdown(valid, 'article.md'), { data: { title }, body: '# 正文' });
  const duplicate = ['---', 'title: first', 'title: second', '---', '正文'].join(newline);
  assert.throws(() => parseMarkdown(duplicate, 'duplicate.md'), /duplicate\.md:3:1: YAML 元信息格式错误/);
}

const project = process.cwd();
await fs.mkdir('.work', { recursive: true });
const temporary = await fs.mkdtemp(path.join(project, '.work/content-check-'));
try {
  const directory = path.join(temporary, 'content/posts/sample');
  await fs.mkdir(directory, { recursive: true });
  const header = '---\nslug: sample\ndate: 2020-01-01T00:00:00+08:00\n---\n# Sample\n';
  const image = await sharp({ create: { width: 24, height: 16, channels: 4, background: { r: 20, g: 50, b: 80, alpha: 0.5 } } }).png().toBuffer();
  await fs.writeFile(path.join(directory, '配图 示例.png'), image);
  const write = body => fs.writeFile(path.join(directory, 'index.md'), header + body);
  const run = () => spawnSync(process.execPath, [path.join(project, 'tools/check-content.mjs')], { cwd: temporary, encoding: 'utf8' });
  await write('![中文](<./配图 示例.png>)\n![reference][pic]\n\n[pic]: <./配图 示例.png>');
  assert.equal(run().status, 0, '中文、空格和引用式图片应通过');
  await write('![missing](./missing.png)');
  let checked = run();
  assert.equal(checked.status, 0, checked.stderr);
  assert.match(checked.stderr, /图片提示.*missing.png.*cutecarlotta/);
  await fs.writeFile(path.join(directory, 'Exact.PNG'), image);
  await write('![case](./exact.png)');
  checked = run();
  assert.equal(checked.status, 0, checked.stderr);
  assert.match(checked.stderr, /图片提示.*exact.png.*cutecarlotta/);
  await write('<img src="./missing.png" alt="raw HTML">');
  checked = run();
  assert.equal(checked.status, 0, checked.stderr);
  assert.match(checked.stderr, /图片提示.*missing.png.*cutecarlotta/);
  await write('![中文](<./配图 示例.png>)');
  const large = path.join(directory, 'large.png');
  await fs.writeFile(large, Buffer.alloc(MAX_IMAGE_BYTES));
  assert.equal(run().status, 0, '恰好 3 MB 应通过');
  await fs.appendFile(large, 'x');
  assert.match(run().stderr, /超过 3 MB/);
  await fs.unlink(large);
  await fs.mkdir(path.join(temporary, 'content/posts/duplicate'));
  await fs.writeFile(path.join(temporary, 'content/posts/duplicate/index.md'), header);
  assert.match(run().stderr, /slug.*重复/);
  const oriented = path.join(temporary, 'rotated.jpg');
  await sharp(image).jpeg().withMetadata({ orientation: 6 }).toFile(oriented);
  const compressed = await compressImage(oriented);
  assert.equal(compressed.width, 16);
  assert.equal(compressed.height, 24);
  assert.ok(compressed.after <= MAX_IMAGE_BYTES);
  const transparent = await compressImage(path.join(directory, '配图 示例.png'));
  assert.equal((await sharp(transparent.buffer).metadata()).hasAlpha, true);
  console.log('防错检查通过：YAML 错误定位与带冒号标题、缺图/大小写提示且继续、引用式及 HTML 图片、3 MB 边界、重复网址、EXIF 旋转和透明度。');
} finally {
  await fs.rm(temporary, { recursive: true, force: true });
}
