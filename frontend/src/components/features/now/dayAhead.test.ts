import { describe, expect, it } from 'vitest';

import { dayAhead, isDayFull } from './dayAhead';
import { event, NOW, task } from './nowFixtures';

describe('dayAhead', () => {
  it('lists running and later events and due tasks, soonest first', () => {
    const items = dayAhead(
      [
        event(1, 'Over', '2026-12-28T06:00:00Z', '2026-12-28T07:00:00Z'),
        event(2, 'Dentist', '2026-12-28T14:30:00Z', '2026-12-28T15:00:00Z'),
        event(3, 'Running', '2026-12-28T08:00:00Z', '2026-12-28T09:00:00Z'),
      ],
      [
        task(4, 'Late', '2026-12-27T10:00:00Z'),
        task(5, 'Gift', '2026-12-30T10:00:00Z'),
        task(6, 'Someday', null),
        task(7, 'Next month', '2027-01-20T10:00:00Z'),
        task(8, 'Finished', '2026-12-29T10:00:00Z', { status: 'Done' }),
      ],
      NOW
    );

    expect(items.map((item) => [item.title, item.tone])).toEqual([
      ['Late', 'overdue'], ['Running', 'event'], ['Dentist', 'event'], ['Gift', 'task'],
    ]);
    expect(items[0].when).toBe('Overdue');
    expect(items[1].uiItem).toBe('calendar_event:manual-3');
  });

  it('names all-day events as such and finds due subtasks', () => {
    const items = dayAhead(
      [event(1, 'Fair', '2026-12-28T00:00:00Z', '2026-12-28T00:00:00Z', { all_day: true })],
      [task(2, 'Parent', null, { children: [task(3, 'Child', '2026-12-29T10:00:00Z')] })],
      NOW
    );
    expect(items.map((item) => item.title)).toEqual(['Fair', 'Child']);
    expect(items[0].when).toBe('All day');
  });
});

describe('isDayFull', () => {
  it('counts booked hours, not all-day events', () => {
    const morning = event(1, 'Workshop', '2026-12-28T08:00:00Z', '2026-12-28T12:00:00Z');
    const fair = event(2, 'Fair', '2026-12-28T00:00:00Z', '2026-12-29T00:00:00Z', { all_day: true });
    expect(isDayFull([morning, fair])).toBe(false);
    expect(isDayFull([morning, event(3, 'Client', '2026-12-28T13:00:00Z', '2026-12-28T15:00:00Z')])).toBe(true);
  });
});
