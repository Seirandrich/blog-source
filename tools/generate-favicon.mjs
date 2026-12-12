import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';
import sharp from 'sharp';

const source = new URL('../media/branding/ishida-mitsunari-emblem.jpg', import.meta.url);
const destination = new URL('../site/public/favicon.ico', import.meta.url);
const sizes = [16, 32, 48, 64, 128, 256];
const original = await fs.readFile(source);
const images = await Promise.all(sizes.map(size => sharp(original)
  .resize(size, size, { fit: 'contain', background: '#010147' })
  .ensureAlpha()
  .png()
  .toBuffer()));

// An ICO directory points to one PNG image per size; zero means 256 pixels.
const directory = Buffer.alloc(6 + 16 * sizes.length);
directory.writeUInt16LE(1, 2);
directory.writeUInt16LE(sizes.length, 4);
let offset = directory.length;
for (const [index, size] of sizes.entries()) {
  const entry = 6 + 16 * index;
  directory[entry] = size % 256;
  directory[entry + 1] = size % 256;
  directory.writeUInt16LE(1, entry + 4);
  directory.writeUInt16LE(32, entry + 6);
  directory.writeUInt32LE(images[index].length, entry + 8);
  directory.writeUInt32LE(offset, entry + 12);
  offset += images[index].length;
}

const icon = Buffer.concat([directory, ...images]);
await fs.writeFile(destination, icon);
console.log(`site/public/favicon.ico：${sizes.join(' / ')} px，${icon.length} 字节`);
console.log(`SHA-256：${createHash('sha256').update(icon).digest('hex')}`);
