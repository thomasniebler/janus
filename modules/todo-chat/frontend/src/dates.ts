/** Janus stores times in UTC and sends them without a zone. */
export function parseServerDate(value: string): Date {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return new Date(`${value}T00:00:00Z`);
  return new Date(/(Z|[+-]\d{2}:?\d{2})$/.test(value) ? value : `${value}Z`);
}

export function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate());
}

export function addDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days);
}

/** Whole days from `today` to `date`, negative in the past. */
export function daysUntil(date: Date, today: Date): number {
  return Math.round((startOfDay(date).getTime() - startOfDay(today).getTime()) / 86_400_000);
}

/** A due day as Janus stores it. A new one is due at noon, so no time zone moves it to another day. */
export function toDueAt(day: Date, previous: string | null = null): string {
  const time = previous ? parseServerDate(previous) : null;
  return new Date(day.getFullYear(), day.getMonth(), day.getDate(), time?.getHours() ?? 12, time?.getMinutes() ?? 0).toISOString();
}

export function formatDay(date: Date, today: Date, month: 'short' | 'long' = 'short'): string {
  const near = date.getFullYear() === today.getFullYear() || Math.abs(daysUntil(date, today)) < 180;
  return date.toLocaleDateString('de-DE', { day: 'numeric', month, year: near ? undefined : 'numeric' }).replace(/\.$/, '');
}

/** The full due date, with its time unless that only stands for the whole day. */
export function dueLabel(date: Date, today: Date): string {
  const time = date.toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' });
  const midnightUtc = date.getUTCHours() === 0 && date.getUTCMinutes() === 0;
  return formatDay(date, today, 'long') + (time === '12:00' || time === '00:00' || midnightUtc ? '' : `, ${time} Uhr`);
}

const MONTHS = ['jan', 'feb', 'mär', 'apr', 'mai', 'jun', 'jul', 'aug', 'sep', 'okt', 'nov', 'dez'];
const WEEKDAYS = ['sonntag', 'montag', 'dienstag', 'mittwoch', 'donnerstag', 'freitag', 'samstag'];

export type FoundDay = { day: Date; start: number; end: number };

/** Finds the first day named in `text`, such as "morgen", "am Freitag", "in 3 Tagen" or "28.12.". */
export function findDay(text: string, today: Date): FoundDay | null {
  const before = '(?<=^|\\s)(?:(?:am|bis|ab)\\s+)?';
  const after = '(?=$|[\\s,;!?])';
  const rules: [RegExp, (match: RegExpExecArray) => Date | null][] = [
    // "Morgen" with a capital letter is the time of day, except at the start.
    [new RegExp(`${before}(heute|morgen|übermorgen|(?<=^)(?:Heute|Morgen)|Übermorgen)${after}`), (match) => addDays(today, ['heute', 'morgen', 'übermorgen'].indexOf(match[1].toLowerCase()))],
    [new RegExp(`${before}(?:nächsten\\s+)?(${WEEKDAYS.join('|')})${after}`, 'i'), (match) => addDays(today, ((WEEKDAYS.indexOf(match[1].toLowerCase()) - today.getDay() + 6) % 7) + 1)],
    [new RegExp(`${before}in\\s+(\\d{1,3})\\s+tag(?:en)?${after}`, 'i'), (match) => addDays(today, Number(match[1]))],
    [new RegExp(`${before}in\\s+(\\d{1,2}|einer)\\s+wochen?${after}`, 'i'), (match) => addDays(today, 7 * (Number(match[1]) || 1))],
    [new RegExp(`${before}(\\d{1,2})\\.(\\d{1,2})\\.(\\d{4})?${after}`, 'i'), (match) => calendarDay(Number(match[1]), Number(match[2]), match[3] ? Number(match[3]) : null, today)],
    [new RegExp(`${before}(\\d{1,2})\\.?\\s+(${MONTHS.join('|')})(?:[a-zä]*)\\.?(?:\\s+(\\d{4}))?${after}`, 'i'), (match) => calendarDay(Number(match[1]), MONTHS.indexOf(match[2].toLowerCase()) + 1, match[3] ? Number(match[3]) : null, today)],
    [new RegExp(`${before}(\\d{4})-(\\d{2})-(\\d{2})${after}`, 'i'), (match) => calendarDay(Number(match[3]), Number(match[2]), Number(match[1]), today)],
  ];
  const found = rules.flatMap(([pattern, toDay]) => {
    const match = pattern.exec(text);
    const day = match && toDay(match);
    return match && day ? [{ day, start: match.index, end: match.index + match[0].length }] : [];
  });
  return found.sort((a, b) => a.start - b.start)[0] ?? null;
}

/** Without a year, the next time this day comes round. */
function calendarDay(day: number, month: number, year: number | null, today: Date): Date | null {
  const inYear = (candidate: number) => {
    const date = new Date(candidate, month - 1, day);
    return date.getMonth() === month - 1 && date.getDate() === day ? date : null;
  };
  if (year !== null) return inYear(year);
  const date = inYear(today.getFullYear());
  return date && daysUntil(date, today) >= 0 ? date : inYear(today.getFullYear() + 1);
}
