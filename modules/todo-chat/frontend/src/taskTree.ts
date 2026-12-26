import { daysUntil, parseServerDate } from './dates';
import type { PlannerTask } from './types';

export function flattenTasks(tasks: PlannerTask[]): PlannerTask[] {
  return tasks.flatMap((task) => [task, ...flattenTasks(task.children ?? [])]);
}

export function findTask(tasks: PlannerTask[], id: number | null): PlannerTask | null {
  return flattenTasks(tasks).find((task) => task.id === id) ?? null;
}

export const isDone = (task: PlannerTask) => task.status === 'Done';
export const isUrgent = (task: PlannerTask) => task.urgency === 'high' || task.urgency === 'critical';

/** Neither the task nor any step below it is open. */
export const isFinished = (task: PlannerTask) => flattenTasks([task]).every(isDone);

/** The first open due day of a task or any step below it. */
export function earliestDue(task: PlannerTask): Date | null {
  const days = flattenTasks([task]).filter((item) => !isDone(item) && item.due_at).map((item) => parseServerDate(item.due_at as string));
  return days.length ? new Date(Math.min(...days.map((day) => day.getTime()))) : null;
}

export type TaskGroup = { name: string; tasks: PlannerTask[] };

const GROUPS: [string, number][] = [['Überfällig', -1], ['Heute', 0], ['Morgen', 1], ['Nächste 7 Tage', 7], ['Später', Infinity]];

export function groupTasks(tasks: PlannerTask[], today: Date): TaskGroup[] {
  const groups = new Map<string, { task: PlannerTask; due: number }[]>([...GROUPS.map(([name]) => name), 'Ohne Datum', 'Erledigt'].map((name) => [name, []]));
  for (const task of tasks) {
    const due = earliestDue(task);
    const name = isFinished(task) ? 'Erledigt' : due ? (GROUPS.find(([, last]) => daysUntil(due, today) <= last) as [string, number])[0] : 'Ohne Datum';
    groups.get(name)?.push({ task, due: due?.getTime() ?? 0 });
  }
  return [...groups].filter(([, items]) => items.length).map(([name, items]) => ({ name, tasks: items.sort((a, b) => a.due - b.due).map(({ task }) => task) }));
}

/** Steps in a lasting order: a step that is checked off stays where it is. */
export function sortSteps(steps: PlannerTask[]): PlannerTask[] {
  return [...steps].sort((a, b) => (a.sort_order ?? Number.MAX_SAFE_INTEGER) - (b.sort_order ?? Number.MAX_SAFE_INTEGER) || a.id - b.id);
}
