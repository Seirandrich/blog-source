/** Iroccian month order from The Iroccian Calendar; mapping rules in docs/eora-calendar.md. */
export const EORA_DAYS_PER_YEAR = 334;
export const BEIJING_OFFSET_MS = 8 * 60 * 60 * 1000;

export const EORA_WEEKDAYS = [
  'Godandag', 'Cönyngsdag', 'Mecwynsdag', 'Folcsdag', 'Rytlingsdag',
] as const;

export const EORA_PERIODS = [
  { name: 'New Year', label: '新年', days: 1, kind: 'festival' },
  { name: 'Fonivèrno', label: '深冬', days: 20, kind: 'month' },
  { name: 'Tarivèrno', label: '晚冬', days: 20, kind: 'month' },
  { name: 'Inprima', label: '春晓', days: 3, kind: 'festival' },
  { name: 'Préprima', label: '初春', days: 20, kind: 'month' },
  { name: 'Majprima', label: '仲春', days: 20, kind: 'month' },
  { name: 'Fonprima', label: '深春', days: 20, kind: 'month' },
  { name: 'Tarprima', label: '晚春', days: 20, kind: 'month' },
  { name: 'Inestu', label: '夏临', days: 3, kind: 'festival' },
  { name: 'Préëstu', label: '初夏', days: 20, kind: 'month' },
  { name: 'Majestu', label: '仲夏', days: 20, kind: 'month' },
  { name: 'Mid Year', label: '仲年', days: 1, kind: 'festival' },
  { name: 'Fonestu', label: '深夏', days: 20, kind: 'month' },
  { name: 'Tarestu', label: '晚夏', days: 20, kind: 'month' },
  { name: 'Inauton', label: '秋降', days: 3, kind: 'festival' },
  { name: 'Préauton', label: '初秋', days: 20, kind: 'month' },
  { name: 'Majauton', label: '仲秋', days: 20, kind: 'month' },
  { name: 'Fonauton', label: '深秋', days: 20, kind: 'month' },
  { name: 'Tarauton', label: '晚秋', days: 20, kind: 'month' },
  { name: 'Inivèrno', label: '冬暮', days: 3, kind: 'festival' },
  { name: 'Préïvèrno', label: '初冬', days: 20, kind: 'month' },
  { name: 'Majivèrno', label: '仲冬', days: 20, kind: 'month' },
] as const;

export interface EoraDate {
  gregorianYear: number;
  dayOfYear: number;
  period: (typeof EORA_PERIODS)[number];
  dayOfPeriod: number;
  dayDurationMs: number;
  nextChange: number;
}

function yearStart(year: number): number {
  // setUTCFullYear also handles years 0–99 without Date.UTC's 1900 offset.
  const start = new Date(0);
  start.setUTCFullYear(year, 0, 1);
  return start.getTime() - BEIJING_OFFSET_MS;
}

/** Map the actual instant, including its time of day, to the local year's 334 days. */
export function getEoraDate(date: Date): EoraDate {
  const timestamp = date.getTime();
  if (!Number.isFinite(timestamp)) throw new RangeError('Eora 日期需要有效的时间。');

  const gregorianYear = new Date(timestamp + BEIJING_OFFSET_MS).getUTCFullYear();
  const start = yearStart(gregorianYear);
  const end = yearStart(gregorianYear + 1);
  const duration = end - start;
  // Multiply before dividing to keep millisecond boundaries exact.
  const dayIndex = Math.floor(((timestamp - start) * EORA_DAYS_PER_YEAR) / duration);
  let remaining = dayIndex;
  for (const period of EORA_PERIODS) {
    if (remaining < period.days) {
      return {
        gregorianYear,
        dayOfYear: dayIndex + 1,
        period,
        dayOfPeriod: remaining + 1,
        dayDurationMs: duration / EORA_DAYS_PER_YEAR,
        // The first representable millisecond belonging to the next Eora day.
        nextChange: start + Math.ceil(((dayIndex + 1) * duration) / EORA_DAYS_PER_YEAR),
      };
    }
    remaining -= period.days;
  }
  throw new RangeError('Eora 日历表未覆盖当前日序。');
}

export function formatEoraDate(date: EoraDate): string {
  if (date.period.kind === 'festival') return date.period.name;
  return `${date.dayOfPeriod} ${date.period.name}, ${date.gregorianYear}`;
}

/** Each 20-day month has four weeks; festivals sit outside the weekday cycle. */
export function formatEoraWeekday(date: EoraDate): string {
  if (date.period.kind !== 'month') return '';
  return EORA_WEEKDAYS[(date.dayOfPeriod - 1) % EORA_WEEKDAYS.length];
}

export function describeEoraDate(date: EoraDate): string {
  const label = date.period.days === 1
    ? date.period.label
    : `${date.period.label}第 ${date.dayOfPeriod} 日`;
  return `依洛齐奥历 · ${label} · 年内第 ${date.dayOfYear} / ${EORA_DAYS_PER_YEAR} 天`;
}
