import { describe, expect, it } from 'vitest';

import { dayAhead, hasMoreToday, isDayFull } from './dayAhead';
import { event, NOW, task } from '../day/dayFixtures';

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

  it('says which calendar an event is in once there are several', () => {
    const own = event(1, 'Own', '2026-12-28T14:00:00Z', '2026-12-28T15:00:00Z');
    const imported = event(2, 'Zoo', '2026-12-28T16:00:00Z', '2026-12-28T17:00:00Z', { read_only: true, calendar_name: 'Family' });
    expect(dayAhead([own], [], NOW)[0].inCalendar).toBeUndefined();
    expect(dayAhead([own, imported], [], NOW).map((item) => item.inCalendar)).toEqual([own, imported]);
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

describe('hasMoreToday', () => {
  it.each([
    ['nothing', [], [], false],
    ['an event ahead', [event(1, 'Dentist', '2026-12-28T14:30:00Z', '2026-12-28T15:00:00Z')], [], true],
    ['only events that are over', [event(1, 'Over', '2026-12-28T06:00:00Z', '2026-12-28T07:00:00Z')], [], false],
    ['a task due later today', [], [task(1, 'Today', '2026-12-28T12:00:00Z')], true],
    ['an overdue subtask', [], [task(1, 'Parent', null, { children: [task(2, 'Late', '2026-12-20T10:00:00Z')] })], true],
    ['a finished task', [], [task(1, 'Done', '2026-12-28T12:00:00Z', { status: 'Done' })], false],
    ['tasks for later or without a date', [], [task(1, 'Later', '2026-12-30T10:00:00Z'), task(2, 'Someday', null)], false],
  ])('%s', (_name, events, tasks, expected) => {
    expect(hasMoreToday(events, tasks, NOW)).toBe(expected);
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
