import fs from 'node:fs/promises';
import path from 'node:path';
import { compressImage } from './lib/images.mjs';
import { compressPostImages } from './lib/image-batch.mjs';

async function main() {
  const args = process.argv.slice(2);
  // Make passes two empty values when INPUT and OUTPUT are both omitted.
  if (args.length === 0 || (args.length === 2 && args.every(arg => arg === ''))) {
    const result = await compressPostImages();
    if (result.failures.length) process.exitCode = 1;
    return;
  }
  const [input, outputStem] = args;
  if (args.length !== 2 || !input || !outputStem) {
    throw new Error('用法：make image（批量原位压缩 content/posts）或 make image INPUT="原图路径" OUTPUT="输出路径（不带扩展名）"；单图模式必须同时提供 INPUT 和 OUTPUT。');
  }
  const image = await compressImage(input);
  const output = outputStem + image.extension;
  if (path.resolve(input) === path.resolve(output)) throw new Error('输出不能覆盖原图，请使用另一个文件名。');
  await fs.mkdir(path.dirname(output), { recursive: true });
  await fs.writeFile(output, image.buffer, { flag: 'wx' });
  console.log(`${output}: ${(image.before / 1_000_000).toFixed(2)} → ${(image.after / 1_000_000).toFixed(2)} MB (${image.width}×${image.height}, ${image.method})`);
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
