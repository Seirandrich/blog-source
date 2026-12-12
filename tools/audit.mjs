import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';

const result = spawnSync('npm', ['audit', '--json', '--fetch-retries=0', '--fetch-timeout=15000'], {
  encoding: 'utf8',
  maxBuffer: 8 * 1024 * 1024,
});

try {
  if (result.error) throw result.error;
  const report = JSON.parse(result.stdout);
  if (report.error) throw new Error(report.error.summary || report.error.message || report.error.code || 'npm 审计请求失败。');
  const counts = report.metadata?.vulnerabilities;
  if (!counts) throw new Error('npm 没有返回完整的审计报告。');
  report._blog = {
    generatedAt: new Date().toISOString(),
    lockfileSha256: createHash('sha256').update(readFileSync('package-lock.json')).digest('hex'),
  };
  mkdirSync('.work', { recursive: true });
  writeFileSync('.work/npm-audit.json', JSON.stringify(report, null, 2) + '\n');
  console.log('报告已保存到 .work/npm-audit.json');
  console.log(JSON.stringify(counts));
  console.log('此命令只读取公告并保存报告，不修改依赖。');
  if (counts.total > 0) process.exitCode = 1;
} catch (error) {
  console.error(`无法获取 npm 审计报告：${error.message}`);
  process.exitCode = 1;
}
