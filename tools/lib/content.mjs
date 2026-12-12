import fs from 'node:fs/promises';
import path from 'node:path';
import YAML from 'yaml';

export function parseMarkdown(raw, filename) {
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/);
  if (!match) throw new Error(`${filename}: 缺少 YAML 元信息。`);
  const data = YAML.parse(match[1], { uniqueKeys: true });
  if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error(`${filename}: 元信息应为对象。`);
  return { data, body: raw.slice(match[0].length) };
}

export async function walk(directory) {
  const files = [];
  for (const entry of (await fs.readdir(directory, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name, 'en'))) {
    if (entry.name.startsWith('.')) continue;
    const file = path.join(directory, entry.name);
    if (entry.isDirectory()) files.push(...await walk(file));
    else if (entry.isFile()) files.push(file);
    else throw new Error(`${file}: 内容目录不支持符号链接。`);
  }
  return files;
}
