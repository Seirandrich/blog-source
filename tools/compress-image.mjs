import fs from 'node:fs/promises';
import path from 'node:path';
import { compressImage } from './lib/images.mjs';

const [input, outputStem] = process.argv.slice(2);
if (!input || !outputStem) throw new Error('用法：node tools/compress-image.mjs 原图路径 输出路径（不带扩展名）');
const image = await compressImage(input);
const output = outputStem + image.extension;
if (path.resolve(input) === path.resolve(output)) throw new Error('输出不能覆盖原图，请使用另一个文件名。');
await fs.mkdir(path.dirname(output), { recursive: true });
await fs.writeFile(output, image.buffer, { flag: 'wx' });
console.log(`${output}: ${(image.before / 1_000_000).toFixed(2)} → ${(image.after / 1_000_000).toFixed(2)} MB (${image.width}×${image.height}, ${image.method})`);
