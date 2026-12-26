import { describe, expect, it } from 'vitest';
import { addDays, toDueAt } from './dates';
import { groupTasks, sortSteps } from './taskTree';
import { task } from './test/task';

const today = new Date(2026, 11, 26, 15);
const due = (days: number) => toDueAt(addDays(today, days));

describe('groupTasks', () => {
  it('groups by the first open due day and sorts within a group', () => {
    const groups = groupTasks([
      task({ id: 1 }),
      task({ id: 2, due_at: due(7) }),
      task({ id: 3, due_at: due(2) }),
      task({ id: 4, due_at: due(-1) }),
      task({ id: 5, due_at: due(0) }),
      task({ id: 6, due_at: due(1) }),
      task({ id: 7, due_at: due(8) }),
    ], today);

    expect(groups.map(({ name, tasks }) => [name, tasks.map(({ id }) => id)])).toEqual([
      ['Überfällig', [4]], ['Heute', [5]], ['Morgen', [6]], ['Nächste 7 Tage', [3, 2]], ['Später', [7]], ['Ohne Datum', [1]],
    ]);
  });

  it('counts the due day of an open step, not of a finished one', () => {
    const parent = (status: 'Todo' | 'Done') => task({ children: [task({ id: 2, status, due_at: due(0) })] });
    expect(groupTasks([parent('Todo')], today)[0].name).toBe('Heute');
    expect(groupTasks([parent('Done')], today)[0].name).toBe('Ohne Datum');
  });

  it('keeps a finished task with an open step among the open ones', () => {
    expect(groupTasks([task({ status: 'Done', children: [task({ id: 2 })] })], today)[0].name).toBe('Ohne Datum');
    expect(groupTasks([task({ status: 'Done', children: [task({ id: 2, status: 'Done' })] })], today)[0].name).toBe('Erledigt');
  });
});

describe('sortSteps', () => {
  it('follows the chosen order, then age, whatever is done', () => {
    const steps = [task({ id: 3 }), task({ id: 5, sort_order: 1 }), task({ id: 2, status: 'Done' }), task({ id: 4, sort_order: 0 })];
    expect(sortSteps(steps).map(({ id }) => id)).toEqual([4, 5, 2, 3]);
  });
});
