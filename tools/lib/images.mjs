import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import sharp from 'sharp';

export const MAX_IMAGE_BYTES = 3_000_000;
export const imagePattern = /\.(?:avif|gif|ico|jpe?g|png|svg|webp)$/i;
export const sha256 = (data) => createHash('sha256').update(data).digest('hex');

// Work on a copy; callers choose the destination. Never recompress source files.
export async function compressImage(input) {
  const original = await fs.readFile(input);
  const meta = await sharp(original, { animated: true }).metadata();
  if ((meta.pages ?? 1) > 1) {
    if (original.length > MAX_IMAGE_BYTES) throw new Error(`${input}: 动图超过 3 MB，请单独处理。`);
    return result(original, path.extname(input), 'original');
  }
  const pipeline = () => sharp(original).rotate();
  // Preserve small images and exact pixel detail when lossless encoding fits.
  if (original.length <= 150_000 && (!meta.orientation || meta.orientation === 1)) {
    return result(original, path.extname(input), 'original');
  }
  if (meta.format === 'png' && meta.width * meta.height <= 6_000_000) {
    const lossless = await pipeline().webp({ lossless: true, effort: 3 }).toBuffer();
    if (lossless.length <= MAX_IMAGE_BYTES && lossless.length < original.length) {
      return result(lossless, '.webp', 'lossless');
    }
  }
  for (const quality of [90, 85, 80]) {
    const encoded = await pipeline().webp({ quality, effort: 4 }).toBuffer();
    if (encoded.length <= MAX_IMAGE_BYTES) {
      if (original.length <= MAX_IMAGE_BYTES && original.length <= encoded.length && (!meta.orientation || meta.orientation === 1)) {
        return result(original, path.extname(input), 'original');
      }
      return result(encoded, '.webp', `webp-q${quality}`);
    }
  }
  for (const edge of [3200, 2560, 1920, 1280]) {
    const encoded = await pipeline().resize({ width: edge, height: edge, fit: 'inside', withoutEnlargement: true })
      .webp({ quality: 85, effort: 4 }).toBuffer();
    if (encoded.length <= MAX_IMAGE_BYTES) return result(encoded, '.webp', `webp-q85-max${edge}`);
  }
  throw new Error(`${input}: 无法压缩到 3 MB。`);

  async function result(buffer, extension, method) {
    const output = await sharp(buffer, { animated: true }).metadata();
    return { buffer, extension: extension.toLowerCase(), method,
      before: original.length, after: buffer.length,
      sourceSha256: sha256(original), sha256: sha256(buffer),
      originalWidth: meta.width, originalHeight: meta.height,
      width: output.width, height: output.height };
  }
}
