import { describe, expect, it } from 'vitest';
import { daysUntil, dueLabel, findDay, formatDay, parseServerDate, toDueAt } from './dates';

const saturday = new Date(2026, 11, 26, 15, 30);
const day = (text: string) => {
  const found = findDay(text, saturday);
  return found && [found.day.getFullYear(), found.day.getMonth() + 1, found.day.getDate()].join('-');
};

describe('findDay', () => {
  it.each([
    ['Zahnarzt morgen', '2026-12-27'],
    ['Morgen Zahnarzt', '2026-12-27'],
    ['übermorgen', '2026-12-28'],
    ['Heute noch anrufen', '2026-12-26'],
    ['bis Freitag abgeben', '2027-1-1'],
    ['samstag', '2027-1-2'],
    ['in 3 Tagen', '2026-12-29'],
    ['in einer Woche', '2027-1-2'],
    ['am 28.12. anrufen', '2026-12-28'],
    ['24.12.', '2027-12-24'],
    ['24.12.2026', '2026-12-24'],
    ['5. Januar', '2027-1-5'],
    ['4. Mär 2028', '2028-3-4'],
    ['2027-02-03', '2027-2-3'],
  ])('reads "%s"', (text, expected) => {
    expect(day(text)).toBe(expected);
  });

  it.each(['Jeden Morgen laufen', 'Montagsrunde planen', 'Version 2.5 testen', 'am 31.2. anrufen', 'Fahrrad'])('sees no day in "%s"', (text) => {
    expect(day(text)).toBeNull();
  });
});

describe('due dates', () => {
  it('reads times without a zone as UTC', () => {
    expect(parseServerDate('2026-12-28T11:00:00').toISOString()).toBe('2026-12-28T11:00:00.000Z');
    expect(parseServerDate('2026-12-28').toISOString()).toBe('2026-12-28T00:00:00.000Z');
  });

  it('keeps the day through a round trip and the time when only the day changes', () => {
    const due = toDueAt(new Date(2026, 11, 28));
    expect(daysUntil(parseServerDate(due), saturday)).toBe(2);
    const moved = new Date(toDueAt(new Date(2027, 0, 4), new Date(2026, 11, 28, 9, 15).toISOString()));
    expect(moved).toEqual(new Date(2027, 0, 4, 9, 15));
  });

  it('names the year only when it is not obvious, and the time only when there is one', () => {
    expect(formatDay(new Date(2027, 0, 4), saturday, 'long')).toBe('4. Januar');
    expect(formatDay(new Date(2027, 11, 24), saturday, 'long')).toBe('24. Dezember 2027');
    expect(formatDay(new Date(2026, 11, 28), saturday)).toBe('28. Dez');
    expect(dueLabel(new Date(2026, 11, 28, 12), saturday)).toBe('28. Dezember');
    expect(dueLabel(new Date(2026, 11, 28, 9, 15), saturday)).toBe('28. Dezember, 09:15 Uhr');
  });
});
