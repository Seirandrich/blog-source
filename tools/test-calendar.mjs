import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import test from 'node:test';
import {
  EORA_DAYS_PER_YEAR, EORA_PERIODS, EORA_WEEKDAYS, describeEoraDate, formatEoraDate, formatEoraWeekday, getEoraDate,
} from '../site/lib/eora-calendar.ts';

const at = value => getEoraDate(new Date(value));

test('日历表完整覆盖 334 天，节日处在正确的位置', () => {
  assert.equal(EORA_PERIODS.reduce((sum, period) => sum + period.days, 0), 334);
  assert.equal(EORA_PERIODS.filter(period => period.kind === 'month' && period.days === 20).length, 16);
  const ranges = [];
  let first = 1;
  for (const period of EORA_PERIODS) {
    if (period.kind === 'festival') ranges.push([period.name, first, first + period.days - 1]);
    first += period.days;
  }
  assert.deepEqual(ranges, [
    ['New Year', 1, 1], ['Inprima', 42, 44], ['Inestu', 125, 127],
    ['Mid Year', 168, 168], ['Inauton', 209, 211], ['Inivèrno', 292, 294],
  ]);
});

test('新年按北京时间开始，公历零点并不总是 Eora 的换日时刻', () => {
  assert.equal(at('2025-12-31T15:59:59.999Z').dayOfYear, 334);
  assert.equal(at('2025-12-31T16:00:00.000Z').dayOfYear, 1);
  assert.equal(at('2026-01-01T00:00:00+08:00').gregorianYear, 2026);
  assert.equal(at('2026-01-02T00:00:00+08:00').dayOfYear, 1);
  assert.equal(at('2026-01-02T02:13:39.161+08:00').dayOfYear, 1);
  const second = at('2026-01-02T02:13:39.162+08:00');
  assert.equal(second.dayOfYear, 2);
  assert.equal(second.period.name, 'Fonivèrno');
  assert.equal(second.dayOfPeriod, 1);
  assert.equal(at('2026-12-31T23:59:59.999+08:00').dayOfYear, 334);
  assert.equal(at('2027-01-01T00:00:00+08:00').dayOfYear, 1);
});

test('仲年始于全年精确中点，平年和闰年分别归一化', () => {
  assert.equal(at('2026-07-02T11:59:59.999+08:00').dayOfYear, 167);
  assert.equal(at('2026-07-02T12:00:00+08:00').period.name, 'Mid Year');
  assert.equal(at('2024-07-01T23:59:59.999+08:00').dayOfYear, 167);
  assert.equal(at('2024-07-02T00:00:00+08:00').period.name, 'Mid Year');
  assert.equal(at('2024-02-29T12:00:00+08:00').dayOfYear, 55);
  for (const [year, days] of [[2026, 365], [2024, 366], [2000, 366], [2100, 365]]) {
    assert.equal(at(`${year}-01-01T00:00:00+08:00`).dayDurationMs, days * 86_400_000 / 334);
  }
});

test('逐个验证平年、闰年和世纪年的所有换日边界，无遗漏或第 335 天', () => {
  for (const year of [2026, 2024, 2000, 2100]) {
    let instant = Date.parse(`${year}-01-01T00:00:00+08:00`);
    const expectedDays = EORA_PERIODS.flatMap(period =>
      Array.from({ length: period.days }, (_, index) => [period.name, index + 1]));
    for (let index = 0; index < EORA_DAYS_PER_YEAR; index++) {
      const current = at(instant);
      assert.equal(current.gregorianYear, year);
      assert.equal(current.dayOfYear, index + 1);
      assert.deepEqual([current.period.name, current.dayOfPeriod], expectedDays[index]);
      assert.ok(current.nextChange > instant);
      assert.equal(at(current.nextChange - 1).dayOfYear, index + 1);
      instant = current.nextChange;
    }
    assert.equal(instant, Date.parse(`${year + 1}-01-01T00:00:00+08:00`));
    assert.equal(at(instant).dayOfYear, 1);
  }
});

test('普通日期显示日月年，单日节日和三日节日只显示名称', () => {
  assert.equal(formatEoraDate(at('2026-01-01T00:00:00+08:00')), 'New Year');
  assert.equal(formatEoraDate(at('2026-07-02T12:00:00+08:00')), 'Mid Year');
  assert.equal(formatEoraDate(at('2026-12-12T12:00:00+08:00')), '3 Majivèrno, 2026');
  assert.equal(formatEoraDate(at('2027-01-01T00:00:00+08:00')), 'New Year');
  assert.match(describeEoraDate(at('2026-12-12T12:00:00+08:00')), /仲冬第 3 日/);
  const spring = at('2026-02-16T00:00:00+08:00');
  assert.equal(formatEoraDate(spring), 'Inprima');
});

test('相同时刻不受运行电脑的时区影响', () => {
  const moduleUrl = new URL('../site/lib/eora-calendar.ts', import.meta.url).href;
  const code = `import { getEoraDate } from ${JSON.stringify(moduleUrl)}; console.log(JSON.stringify(getEoraDate(new Date('2026-12-31T16:00:00Z'))));`;
  const results = ['UTC', 'America/Los_Angeles', 'Asia/Shanghai'].map(TZ => {
    const result = spawnSync(process.execPath, ['--input-type=module', '-e', code], {
      env: { ...process.env, TZ }, encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr);
    return result.stdout;
  });
  assert.equal(new Set(results).size, 1);
});

test('每月按五日名称循环四周，节日只显示名称且不参与星期轮换', () => {
  assert.deepEqual(EORA_WEEKDAYS, ['Godandag', 'Cönyngsdag', 'Mecwynsdag', 'Folcsdag', 'Rytlingsdag']);
  for (const year of [2026, 2024, 2000, 2100]) {
    let instant = Date.parse(`${year}-01-01T00:00:00+08:00`);
    for (const period of EORA_PERIODS) {
      const weekdays = [];
      for (let day = 1; day <= period.days; day++) {
        const current = at(instant);
        weekdays.push(formatEoraWeekday(current));
        if (period.kind === 'festival') assert.equal(formatEoraDate(current), period.name);
        instant = current.nextChange;
      }
      assert.deepEqual(weekdays, period.kind === 'month'
        ? [...EORA_WEEKDAYS, ...EORA_WEEKDAYS, ...EORA_WEEKDAYS, ...EORA_WEEKDAYS]
        : Array(period.days).fill(''));
    }
    assert.equal(formatEoraWeekday(at(instant)), '');
    assert.equal(formatEoraWeekday(at(at(instant).nextChange)), 'Godandag');
  }
  assert.equal(formatEoraWeekday(at('2026-12-14T15:00:00+08:00')), 'Rytlingsdag');
});

test('无效日期明确失败，早期年份不被误当作二十世纪', () => {
  assert.throws(() => at('invalid'), RangeError);
  assert.equal(at('0099-01-01T00:00:00+08:00').gregorianYear, 99);
  assert.equal(at('0099-01-01T00:00:00+08:00').dayOfYear, 1);
});
