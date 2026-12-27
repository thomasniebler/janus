import { describe, expect, it } from 'vitest';

import { panelTask } from './panelFixtures';
import { compareTasks, groupTasks, undoPatch } from './panelTasks';

/** A Wednesday, in the viewer's own time zone like the page. */
const NOW = new Date(2026, 11, 23, 12);
const at = (days: number, hour = 12) => new Date(2026, 11, 23 + days, hour).toISOString();

describe('groupTasks', () => {
  it('sorts tasks by when they are up and leaves out empty groups', () => {
    const tasks = [
      panelTask(1, 'someday'),
      panelTask(2, 'late', { due_at: at(-1) }),
      panelTask(3, 'tomorrow', { scheduled_for: at(1, 0) }),
      panelTask(4, 'in six days', { due_at: at(6, 23) }),
      panelTask(5, 'in seven days', { due_at: at(7, 0) }),
      panelTask(6, 'in two days', { due_at: at(2) }),
    ];
    expect(groupTasks(tasks, NOW).map((group) => [group.label, group.tasks.map((task) => task.title)])).toEqual([
      ['Overdue', ['late']],
      ['Tomorrow', ['tomorrow']],
      ['This week', ['in two days', 'in six days']],
      ['Later', ['in seven days']],
      ['No date', ['someday']],
    ]);
  });

  it('puts subtasks below their task, and never below a task of another planner with the same id', () => {
    const tasks = [
      panelTask(2, 'child', { parent_task_id: 1 }),
      panelTask(3, 'grandchild', { parent_task_id: 2 }),
      panelTask(4, 'other'),
      panelTask(1, 'parent'),
      panelTask(4, 'imported', { read_only: true, source: 'imported' }),
      panelTask(5, 'child of a task elsewhere', { parent_task_id: 99 }),
    ];
    expect(groupTasks(tasks, NOW)[0].tasks.map((task) => task.title)).toEqual([
      'other', 'parent', 'child', 'grandchild', 'imported', 'child of a task elsewhere',
    ]);
  });
});

describe('compareTasks', () => {
  const moved = panelTask(1, 'Tax papers', { due_at: at(1) });
  const before = [moved, panelTask(2, 'Bill'), panelTask(3, 'Slides'), panelTask(4, 'Same')];
  const imported = panelTask(9, 'Jira', { read_only: true, source: 'imported' });

  it('says what is new, moved, renamed and done', () => {
    const after = [{ ...moved, due_at: at(2) }, panelTask(3, 'Slides for Monday'), panelTask(4, 'Same'), panelTask(5, 'Tyres')];
    const { changes, finished } = compareTasks([...before, imported], after, NOW);
    expect(Object.fromEntries([...changes].map(([id, change]) => [id, change.label]))).toEqual({
      1: 'Moved from tomorrow',
      2: 'Done',
      3: 'Was: Slides',
      5: 'New',
    });
    expect(finished.map((task) => task.id)).toEqual([2]);
    expect(changes.get(5)?.before).toBeUndefined();
    expect(undoPatch(changes.get(1)!.before!)).toEqual({ title: 'Tax papers', status: 'To Do', due_at: at(1), scheduled_for: null });
  });

  it('reports nothing for the same list', () => {
    expect(compareTasks(before, before, NOW).changes.size).toBe(0);
  });
});
