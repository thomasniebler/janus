import { describe, expect, it } from 'vitest';
import { parseQuickTask } from './quickAdd';

const today = new Date(2026, 11, 26);

describe('parseQuickTask', () => {
  it('takes day and urgency out of the title', () => {
    expect(parseQuickTask('Zahnarzt morgen !hoch', today)).toEqual({ title: 'Zahnarzt', day: new Date(2026, 11, 27), urgency: 'high' });
    expect(parseQuickTask('Bis Freitag Bericht schreiben, dann feiern', today).title).toBe('Bericht schreiben, dann feiern');
  });

  it('leaves the day in the title when asked to', () => {
    expect(parseQuickTask('Film „Übermorgen“ morgen !low', today, false)).toEqual({ title: 'Film „Übermorgen“ morgen', day: null, urgency: 'low' });
  });

  it('keeps a line that is nothing but a day as the title', () => {
    expect(parseQuickTask('morgen', today)).toEqual({ title: 'morgen', day: null, urgency: 'normal' });
  });

  it('leaves other exclamation marks alone', () => {
    expect(parseQuickTask('Endlich!hoch hinaus !wichtig', today)).toMatchObject({ title: 'Endlich!hoch hinaus !wichtig', urgency: 'normal' });
  });
});
