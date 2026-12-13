import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import sharp from 'sharp';
import { walk } from './content.mjs';
import { imagePattern, MAX_IMAGE_BYTES } from './images.mjs';

const formats = { '.jpg': 'jpeg', '.jpeg': 'jpeg', '.png': 'png', '.webp': 'webp', '.avif': 'avif', '.gif': 'gif' };

async function encode(original, file) {
  const format = formats[path.extname(file).toLowerCase()];
  if (!format) throw new Error('原位压缩支持 JPEG、PNG、WebP、AVIF 和 GIF，请单独处理此格式。');
  const metadata = await sharp(original, { animated: true }).metadata();
  const expectedFormat = format === 'avif' ? 'heif' : format;
  if (metadata.format !== expectedFormat) throw new Error('实际图片格式与扩展名不一致。');
  const animated = (metadata.pages ?? 1) > 1;
  if (animated && !['gif', 'webp'].includes(format)) throw new Error('此格式暂不支持保留多帧，请单独处理。');
  const animation = animated ? { loop: metadata.loop, delay: metadata.delay } : {};

  async function attempt(quality, edge) {
    let pipeline = sharp(original, { animated: true });
    if (!animated) pipeline = pipeline.rotate();
    if (edge) pipeline = pipeline.resize({ width: edge, height: edge, fit: 'inside', withoutEnlargement: true });
    if (format === 'jpeg') pipeline = pipeline.jpeg({ quality, mozjpeg: true });
    else if (format === 'png') pipeline = pipeline.png({ compressionLevel: 9, adaptiveFiltering: true });
    else if (format === 'webp') pipeline = pipeline.webp({ quality, effort: 4, ...animation });
    else if (format === 'avif') pipeline = pipeline.avif({ quality, effort: 4 });
    else pipeline = pipeline.gif({ effort: 3, keepDuplicateFrames: true, ...animation });
    const buffer = await pipeline.toBuffer();
    if (buffer.length > MAX_IMAGE_BYTES) return null;
    const output = await sharp(buffer, { animated: true }).metadata();
    if (output.format !== expectedFormat || !output.width || !output.height
      || (animated && ((output.pages ?? 1) !== metadata.pages
        || output.loop !== metadata.loop || JSON.stringify(output.delay) !== JSON.stringify(metadata.delay)))) {
      throw new Error('压缩结果的格式、尺寸或动画信息校验失败。');
    }
    return { buffer, width: output.width, height: output.pageHeight ?? output.height };
  }

  for (const quality of (['png', 'gif'].includes(format) ? [90] : [90, 85, 80])) {
    const result = await attempt(quality);
    if (result) return result;
  }
  let edge = Math.min(3200, Math.floor(Math.max(metadata.width, metadata.pageHeight ?? metadata.height) * 0.8));
  while (edge >= 64) {
    const result = await attempt(85, edge);
    if (result) return result;
    edge = Math.floor(edge * 0.8);
  }
  throw new Error('无法在保留格式与动画信息的前提下压缩到 3 MB。');
}

export async function compressPostImages(root = process.cwd(), { report = console.log } = {}) {
  root = await fs.realpath(root);
  const directory = path.join(root, 'content/posts');
  if (!(await fs.lstat(directory)).isDirectory() || await fs.realpath(directory) !== directory) {
    throw new Error('content/posts 必须是项目内的普通目录，不能是符号链接。');
  }
  const files = (await walk(directory)).filter(file => imagePattern.test(file));
  const result = { scanned: files.length, compressed: 0, skipped: 0, failures: [] };
  for (const file of files) {
    const relative = path.relative(root, file);
    let temporary;
    try {
      const stat = await fs.lstat(file);
      if (!stat.isFile()) throw new Error('图片已不再是普通文件。');
      if (stat.size <= MAX_IMAGE_BYTES) { result.skipped++; continue; }
      const original = await fs.readFile(file);
      if (original.length <= MAX_IMAGE_BYTES) { result.skipped++; continue; }
      const image = await encode(original, file);
      temporary = path.join(path.dirname(file), `.compress-image-${randomUUID()}.tmp`);
      await fs.writeFile(temporary, image.buffer, { flag: 'wx', mode: stat.mode & 0o777 });
      await fs.chmod(temporary, stat.mode & 0o777);
      if (!(await fs.lstat(file)).isFile() || !(await fs.readFile(file)).equals(original)) {
        throw new Error('压缩期间文件被其他编辑修改，请重新运行。');
      }
      await fs.rename(temporary, file);
      result.compressed++;
      report(`已替换 ${relative}: ${(original.length / 1_000_000).toFixed(2)} → ${(image.buffer.length / 1_000_000).toFixed(2)} MB (${image.width}×${image.height})`);
    } catch (error) {
      result.failures.push({ file: relative, message: error.message });
      report(`失败，保留原图 ${relative}: ${error.message}`);
    } finally {
      if (temporary) await fs.rm(temporary, { force: true });
    }
  }
  report(`扫描 content/posts：${result.scanned} 张图片，压缩替换 ${result.compressed} 张，无需压缩 ${result.skipped} 张，失败 ${result.failures.length} 张。`);
  return result;
}
