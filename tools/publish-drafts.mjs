import fs from 'node:fs/promises';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { isMap, isScalar, parseDocument } from 'yaml';
import { walk } from './lib/content.mjs';

const project = fileURLToPath(new URL('../', import.meta.url));

export function publishMarkdown(raw, filename) {
  const match = raw.match(/^(\uFEFF?---[ \t]*\r?\n)([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)/);
  if (!match) throw new Error(`${filename}: 缺少或未闭合 YAML 元信息。`);
  const document = parseDocument(match[2], { uniqueKeys: true });
  if (document.errors.length) throw new Error(`${filename}: ${document.errors[0].message}`);
  if (!isMap(document.contents)) throw new Error(`${filename}: 元信息应为对象。`);
  const draft = document.get('draft', true);
  if (draft === undefined) return raw;
  if (!isScalar(draft) || typeof draft.value !== 'boolean' || draft.anchor) {
    throw new Error(`${filename}: draft 必须直接写 true 或 false，不能使用字符串、锚点或别名。`);
  }
  if (!draft.value) return raw;
  if (!draft.range) throw new Error(`${filename}: 无法定位 draft 值。`);
  const offset = match[1].length;
  return raw.slice(0, offset + draft.range[0]) + 'false' + raw.slice(offset + draft.range[1]);
}

async function replaceDraft({ file, original, updated }) {
  const stat = await fs.lstat(file);
  if (!stat.isFile()) throw new Error(`${file}: 文稿已不再是普通文件。`);
  const temporary = path.join(path.dirname(file), `.publish-draft-${randomUUID()}.tmp`);
  try {
    await fs.writeFile(temporary, updated, { flag: 'wx', mode: stat.mode & 0o777 });
    if (await fs.readFile(file, 'utf8') !== original) {
      throw new Error(`${file}: 扫描后内容发生变化，已保留最新文稿；请重新运行。`);
    }
    await fs.rename(temporary, file);
  } finally {
    await fs.rm(temporary, { force: true });
  }
}

export async function publishDrafts(root = project, { dryRun = false, report = console.log } = {}) {
  root = path.resolve(root);
  const content = path.join(root, 'content');
  if (!(await fs.lstat(content)).isDirectory()) throw new Error(`${content}: 必须是普通目录。`);
  const files = (await walk(content)).filter(file => {
    const relative = path.relative(content, file).split(path.sep).join('/');
    return relative === 'about/index.md' || (relative.startsWith('posts/') && path.basename(file) === 'index.md');
  });
  const changes = [];
  // Validate every document before writing any file.
  for (const file of files) {
    const original = await fs.readFile(file, 'utf8');
    const updated = publishMarkdown(original, path.relative(root, file));
    if (updated !== original) changes.push({ file, original, updated });
  }
  if (!changes.length) {
    report('没有 draft: true 的文稿，无需修改。');
    return [];
  }
  for (const change of changes) {
    if (!dryRun) await replaceDraft(change);
    report(`${dryRun ? '将转为正式' : '已转为正式'}：${path.relative(root, change.file)}`);
  }
  report(dryRun
    ? `预览完成：${changes.length} 篇草稿可转为正式，文件未修改。`
    : `已将 ${changes.length} 篇文稿标记为正式。运行 make build 构建；Git 提交、推送和网站部署仍需另行执行。`);
  return changes.map(change => path.relative(root, change.file));
}

async function main() {
  const args = process.argv.slice(2);
  if (args.some(arg => !['--dry-run', '--help', '-h'].includes(arg))) {
    throw new Error('用法：npm run drafts:publish [-- --dry-run]');
  }
  if (args.includes('--help') || args.includes('-h')) {
    console.log('npm run drafts:publish                 将全部草稿标记为正式\nnpm run drafts:publish -- --dry-run     只列出待修改文稿\n范围：content/posts/**/index.md 与 content/about/index.md；不操作测试样例或生成文件。');
    return;
  }
  await publishDrafts(project, { dryRun: args.includes('--dry-run') });
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error.message); process.exitCode = 1; });
}
