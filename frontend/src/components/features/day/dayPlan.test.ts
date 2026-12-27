import { describe, expect, it } from 'vitest';

import { event, task } from '../now/nowFixtures';
import { planDays, splitSuggestions } from './dayPlan';
import { suggestion } from './dayFixtures';

/** Local time on a day of December 2026 (or later: day 32 is January 1st), as the ISO text the API sends. */
const at = (day: number, hour: number, minute = 0) => new Date(2026, 11, day, hour, minute).toISOString();
const NOW = new Date(2026, 11, 27, 22, 30);

const summary = (plan: ReturnType<typeof planDays>) =>
  Object.fromEntries(plan.groups.map((group) => [group.key, [...group.events, ...group.tasks].map((item) => item.title)]));

describe('planDays', () => {
  it('sorts events and open tasks into days, with overdue first and undated apart', () => {
    const plan = planDays(
      [event(1, 'Meeting', at(28, 15), at(28, 16)), event(2, 'Dentist', at(28, 10), at(28, 11)), event(3, 'Breakfast', at(27, 9), at(27, 10))],
      [
        task(1, 'Late', at(26, 12)),
        task(2, 'Slides', at(28, 14)),
        task(3, 'Someday', null),
        task(4, 'Finished', at(28, 9), { status: 'Done' }),
        task(5, 'Tax', at(60, 9)),
        task(6, 'Scheduled', null, { scheduled_for: at(30, 9) }),
      ],
      NOW
    );
    expect(summary(plan)).toEqual({
      overdue: ['Late'],
      'day-0': ['Breakfast'],
      'day-1': ['Dentist', 'Meeting', 'Slides'],
      'day-3': ['Scheduled'],
      later: ['Tax'],
    });
    expect(plan.undated.map((item) => item.title)).toEqual(['Someday']);
    expect(plan.groups[1].label).toMatch(/^Today, /);
    expect(plan.groups[2].label).toMatch(/^Tomorrow, /);
  });

  it('always shows today, and puts an event on every day it covers', () => {
    const plan = planDays([event(1, 'Trip', at(25, 8), at(29, 18)), event(2, 'Over', at(26, 8), at(26, 9))], [], NOW);
    expect(summary(plan)).toEqual({ 'day-0': ['Trip'], 'day-1': ['Trip'], 'day-2': ['Trip'] });
    const party = planDays([event(3, 'Party', at(28, 20), at(29, 0))], [], NOW);
    expect(summary(party)).toEqual({ 'day-0': [], 'day-1': ['Party'] });
    expect(summary(planDays([], [], NOW))).toEqual({ 'day-0': [] });
  });

  it('puts an all-day event on its calendar date, ahead of timed ones', () => {
    const plan = planDays(
      [
        event(1, 'Early', at(28, 0, 30), at(28, 1)),
        event(2, 'Holiday', '2026-12-28T00:00:00', '2026-12-29T00:00:00', { all_day: true }),
        event(4, 'Fair', '2026-12-29T00:00:00', '2026-12-31T00:00:00', { all_day: true }),
        event(3, 'Yesterday', '2026-12-26T00:00:00', '2026-12-27T00:00:00', { all_day: true }),
      ],
      [],
      NOW
    );
    expect(summary(plan)).toEqual({ 'day-0': [], 'day-1': ['Holiday', 'Early'], 'day-2': ['Fair'], 'day-3': ['Fair'] });
  });
});

describe('splitSuggestions', () => {
  it('puts a change under its event only when that event is on the page and not imported', () => {
    const own = event(1, 'Dentist', at(28, 10), at(28, 11));
    const imported = event(2, 'Standup', at(28, 10), at(28, 11), { read_only: true });
    const change = (id: number, target: number) => suggestion(id, 'x', { suggestion_type: 'event_update', target_event_id: target });
    const { forEvents, others } = splitSuggestions([change(1, 1), change(2, 2), change(3, 99), suggestion(4, 'New')], [own, imported]);
    expect(forEvents.map((item) => item.id)).toEqual([1]);
    expect(others.map((item) => item.id)).toEqual([2, 3, 4]);
  });
});
