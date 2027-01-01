import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import sharp from 'sharp';
import { MAX_IMAGE_BYTES } from './lib/images.mjs';

const command = fileURLToPath(new URL('./compress-image.mjs', import.meta.url));
const smallPng = await sharp({ create: { width: 24, height: 16, channels: 4,
  background: { r: 20, g: 50, b: 80, alpha: 0.5 } } }).png().toBuffer();
const padded = (buffer, size = MAX_IMAGE_BYTES + 1) => Buffer.concat([buffer, Buffer.alloc(size - buffer.length)]);

async function fixture(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'blog-image-batch-'));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  const posts = path.join(root, 'content/posts');
  await fs.mkdir(path.join(posts, '中文文章/images'), { recursive: true });
  const run = (...args) => spawnSync(process.execPath, [command, ...args], { cwd: root, encoding: 'utf8' });
  return { root, posts, images: path.join(posts, '中文文章/images'), run };
}

test('make build runs batch compression before the build checks regardless of single-image options', () => {
  const result = spawnSync('make', ['-n', 'build', 'INPUT=single.png', 'OUTPUT=copy'], {
    cwd: fileURLToPath(new URL('../', import.meta.url)), encoding: 'utf8',
  });
  assert.equal(result.status, 0, result.stderr);
  const steps = result.stdout.split('\n');
  const batch = steps.findIndex(line => line.includes('node tools/compress-image.mjs "" ""'));
  const build = steps.findIndex(line => line.includes('npm run build'));
  assert.ok(batch >= 0 && batch < build, result.stdout);
});

test('bare command replaces only oversized nested images, preserves paths and skips a second run', async t => {
  const { root, posts, images, run } = await fixture(t);
  const pixels = randomBytes(1100 * 1000 * 4);
  for (let i = 3; i < pixels.length; i += 4) pixels[i] = 128;
  const largePng = await sharp(pixels, { raw: { width: 1100, height: 1000, channels: 4 } })
    .png({ compressionLevel: 0 }).toBuffer();
  assert.ok(largePng.length > MAX_IMAGE_BYTES);
  const png = path.join(images, '配图 示例.PNG');
  await fs.writeFile(png, largePng);
  await fs.chmod(png, 0o640);
  const jpeg = path.join(images, 'rotated.jpeg');
  const oriented = await sharp(smallPng).jpeg().withMetadata({ orientation: 6 }).toBuffer();
  await fs.writeFile(jpeg, padded(oriented));
  const boundary = path.join(images, 'boundary.png');
  const boundaryBytes = padded(smallPng, MAX_IMAGE_BYTES);
  await fs.writeFile(boundary, boundaryBytes);
  const boundaryStat = await fs.stat(boundary);
  const small = path.join(images, 'small.png');
  await fs.writeFile(small, smallPng);
  const outside = path.join(root, 'content/about/large.png');
  await fs.mkdir(path.dirname(outside));
  const outsideBytes = padded(smallPng);
  await fs.writeFile(outside, outsideBytes);
  const markdown = path.join(posts, '中文文章/index.md');
  const originalMarkdown = '---\ncover: ./images/配图 示例.PNG\n---\n![配图](<./images/配图 示例.PNG>)\n![照片](./images/rotated.jpeg)\n';
  await fs.writeFile(markdown, originalMarkdown);

  // The Makefile supplies the same two empty arguments as bare `make image`.
  const result = run('', '');
  assert.equal(result.status, 0, result.stderr);
  assert.match(result.stdout, /压缩替换 2 张/);
  const pngMeta = await sharp(png).metadata();
  assert.equal(pngMeta.format, 'png');
  assert.equal(pngMeta.hasAlpha, true);
  assert.ok(pngMeta.width < 1100);
  assert.equal((await fs.stat(png)).mode & 0o777, 0o640);
  const jpegMeta = await sharp(jpeg).metadata();
  assert.equal(jpegMeta.format, 'jpeg');
  assert.equal(jpegMeta.width, 16);
  assert.equal(jpegMeta.height, 24);
  for (const file of [png, jpeg]) assert.ok((await fs.stat(file)).size <= MAX_IMAGE_BYTES);
  assert.deepEqual(await fs.readFile(boundary), boundaryBytes);
  assert.equal((await fs.stat(boundary)).mtimeMs, boundaryStat.mtimeMs);
  assert.deepEqual(await fs.readFile(small), smallPng);
  assert.deepEqual(await fs.readFile(outside), outsideBytes);
  assert.equal(await fs.readFile(markdown, 'utf8'), originalMarkdown);
  assert.deepEqual((await fs.readdir(images)).sort(), ['boundary.png', 'rotated.jpeg', 'small.png', '配图 示例.PNG'].sort());
  const before = await Promise.all([png, jpeg].map(file => fs.stat(file)));
  const repeated = run();
  assert.equal(repeated.status, 0, repeated.stderr);
  assert.match(repeated.stdout, /压缩替换 0 张/);
  assert.deepEqual((await Promise.all([png, jpeg].map(file => fs.stat(file)))).map(stat => stat.mtimeMs), before.map(stat => stat.mtimeMs));
});

test('animated GIF and WebP retain every frame, frame delay and loop count', async t => {
  const { images, run } = await fixture(t);
  const frames = Buffer.alloc(16 * 32 * 4);
  for (let pixel = 0; pixel < 16 * 32; pixel++) {
    frames[pixel * 4 + (pixel < 16 * 16 ? 0 : 2)] = 255;
    frames[pixel * 4 + 3] = 255;
  }
  const gif = await sharp(frames, { raw: { width: 16, height: 32, channels: 4, pageHeight: 16 } })
    .gif({ loop: 3, delay: [100, 200], keepDuplicateFrames: true }).toBuffer();
  const webp = await sharp(gif, { animated: true }).webp({ loop: 3, delay: [100, 200] }).toBuffer();
  for (const [name, buffer] of [['animated.gif', gif], ['animated.webp', webp]]) {
    await fs.writeFile(path.join(images, name), padded(buffer));
  }
  const result = run();
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /压缩替换 2 张/);
  for (const name of ['animated.gif', 'animated.webp']) {
    const file = path.join(images, name);
    const metadata = await sharp(file, { animated: true }).metadata();
    assert.equal(metadata.format, path.extname(name).slice(1));
    assert.equal(metadata.pages, 2);
    assert.equal(metadata.loop, 3);
    assert.deepEqual(metadata.delay, [100, 200]);
    assert.ok((await fs.stat(file)).size <= MAX_IMAGE_BYTES);
  }
});

test('failed files remain intact and do not stop other images from being compressed', async t => {
  const { images, run } = await fixture(t);
  const invalid = Buffer.alloc(MAX_IMAGE_BYTES + 1, 42);
  const unsupported = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg"><desc>${' '.repeat(MAX_IMAGE_BYTES)}</desc></svg>`);
  await fs.writeFile(path.join(images, 'a-broken.jpg'), invalid);
  await fs.writeFile(path.join(images, 'b-vector.svg'), unsupported);
  await fs.writeFile(path.join(images, 'z-valid.png'), padded(smallPng));
  const result = run();
  assert.equal(result.status, 1);
  assert.match(result.stdout, /压缩替换 1 张.*失败 2 张/);
  assert.deepEqual(await fs.readFile(path.join(images, 'a-broken.jpg')), invalid);
  assert.deepEqual(await fs.readFile(path.join(images, 'b-vector.svg')), unsupported);
  assert.ok((await fs.stat(path.join(images, 'z-valid.png'))).size <= MAX_IMAGE_BYTES);
  assert.ok((await fs.readdir(images)).every(name => !name.startsWith('.compress-image-')));
});

test('single-image copy mode stays compatible and incomplete arguments never trigger a batch', async t => {
  const { root, images, run } = await fixture(t);
  const input = path.join(root, '原图.png');
  const outputStem = path.join(root, '输出目录/压缩 副本');
  await fs.writeFile(input, smallPng);
  const large = path.join(images, 'large.png');
  const original = padded(smallPng);
  await fs.writeFile(large, original);
  assert.equal(run(input, outputStem).status, 0);
  assert.deepEqual(await fs.readFile(input), smallPng);
  assert.deepEqual(await fs.readFile(outputStem + '.png'), smallPng);
  assert.equal(run(input, outputStem).status, 1);
  for (const args of [[input], [input, ''], ['', outputStem], [input, outputStem, 'extra']]) {
    const result = run(...args);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /必须同时提供 INPUT 和 OUTPUT/);
  }
  assert.deepEqual(await fs.readFile(large), original);
});

test('symlinks are rejected before the batch can write outside the articles directory', async t => {
  const { root, images, run } = await fixture(t);
  const outside = path.join(root, 'outside.png');
  const original = padded(smallPng);
  await fs.writeFile(outside, original);
  await fs.symlink(outside, path.join(images, 'linked.png'));
  const result = run();
  assert.equal(result.status, 1);
  assert.match(result.stderr, /符号链接/);
  assert.deepEqual(await fs.readFile(outside), original);
});
