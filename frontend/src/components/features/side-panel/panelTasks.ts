import type { ConversationSummary, Task } from '../../../types';
import { formatServerDate, formatServerTime } from '../../../lib/serverTime';
import { startOfDay, taskDate } from '../day/dayPlan';

export interface TaskGroup {
  label: string;
  tasks: Task[];
}

/** What Janus changed about a task since the last message was sent, and the way back. */
export interface TaskChange {
  label: string;
  /** What the task was like; absent for a new one, which Undo deletes. */
  before?: Task;
}

const DAY = 24 * 60 * 60 * 1000;
const LABELS = ['Overdue', 'Today', 'Tomorrow', 'This week', 'Later', 'No date'] as const;
type GroupLabel = (typeof LABELS)[number];

/** Whole days from today to a date, by the viewer's calendar (a day of a clock change has 23 or 25 hours). */
const daysAhead = (date: Date, now: Date): number =>
  Math.round((startOfDay(date).getTime() - startOfDay(now).getTime()) / DAY);

const groupOf = (task: Task, now: Date): GroupLabel => {
  const date = taskDate(task);
  if (!date) return 'No date';
  const days = daysAhead(date, now);
  if (days < 0) return 'Overdue';
  if (days === 0) return 'Today';
  if (days === 1) return 'Tomorrow';
  return days < 7 ? 'This week' : 'Later';
};

/** A task before its subtasks, wherever both are in the list. */
const withSubtasksBelow = (tasks: Task[]): Task[] => {
  const ids = new Set(tasks.map((task) => task.id));
  const isBelow = (task: Task) => !task.read_only && task.parent_task_id != null && ids.has(task.parent_task_id);
  const branch = (task: Task): Task[] => [
    task,
    ...(task.read_only ? [] : tasks.filter((other) => isBelow(other) && other.parent_task_id === task.id).flatMap(branch)),
  ];
  return tasks.filter((task) => !isBelow(task)).flatMap(branch);
};

/** The tasks by when they are up; groups without a task are left out. */
export const groupTasks = (tasks: readonly Task[], now: Date): TaskGroup[] => {
  const sorted = [...tasks].sort((a, b) => (taskDate(a)?.getTime() ?? 0) - (taskDate(b)?.getTime() ?? 0));
  return LABELS.map((label) => ({
    label,
    tasks: withSubtasksBelow(sorted.filter((task) => groupOf(task, now) === label)),
  })).filter((group) => group.tasks.length > 0);
};

/** What stands at the end of a task's line: its time today and tomorrow, its weekday this week, else its date. */
export const taskWhen = (task: Task, now: Date): string | null => {
  const date = taskDate(task);
  if (!date) return null;
  const days = daysAhead(date, now);
  if (days === 0 || days === 1) {
    const isDateOnly = date.getHours() === 0 && date.getMinutes() === 0;
    return isDateOnly ? null : formatServerTime(date, { hour: '2-digit', minute: '2-digit' });
  }
  return days > 1 && days < 7
    ? date.toLocaleDateString(undefined, { weekday: 'short' })
    : formatServerDate(date, { day: 'numeric', month: 'short' });
};

const movedFrom = (task: Task, now: Date): string => {
  const date = taskDate(task);
  if (!date) return 'Got a date';
  const days = daysAhead(date, now);
  return `Moved from ${days === 0 ? 'today' : days === 1 ? 'tomorrow' : taskWhen(task, now)}`;
};

const changeOf = (before: Task | undefined, after: Task, now: Date): TaskChange | null => {
  if (!before) return { label: 'New' };
  if ((before.due_at ?? null) !== (after.due_at ?? null) || (before.scheduled_for ?? null) !== (after.scheduled_for ?? null)) {
    return { label: movedFrom(before, now), before };
  }
  if (before.title !== after.title) return { label: `Was: ${before.title}`, before };
  return before.status !== after.status ? { label: after.status, before } : null;
};

/**
 * What became of the user's own tasks between two lists of the open ones, by id. A task that left the
 * list is done; `finished` holds those, as they were. Tasks of connected planners are left out: only a
 * task of Janus can be put back from here.
 */
export const compareTasks = (before: readonly Task[], after: readonly Task[], now: Date) => {
  const old = new Map(before.filter((task) => !task.read_only).map((task) => [task.id, task]));
  const own = after.filter((task) => !task.read_only);
  const changes = new Map<number, TaskChange>();
  for (const task of own) {
    const change = changeOf(old.get(task.id), task, now);
    if (change) changes.set(task.id, change);
    old.delete(task.id);
  }
  const finished = [...old.values()];
  for (const task of finished) changes.set(task.id, { label: 'Done', before: task });
  return { changes, finished };
};

/**
 * Ticked-off tasks that left the list while their thread still works, so that the panel can ask about it:
 * `known` as they were when they were ticked here, `unknown` with nothing but their title.
 */
export const tasksInQuestion = (conversations: ConversationSummary[], listed: readonly Task[], ticked: Task[]) => {
  const todos = conversations.flatMap(({ close_asked: isAsked, todo }) =>
    isAsked && todo && !listed.some((task) => !task.read_only && task.id === todo.id) ? [todo] : []
  );
  const known = ticked.filter((task) => todos.some((todo) => todo.id === task.id));
  const unknown = todos
    .filter((todo) => !known.some((task) => task.id === todo.id))
    .map((todo): Task => ({
      id: todo.id, kind: 'task', source: 'manual', source_label: 'Janus', read_only: false, title: todo.title, status: 'Done', due_at: null, scheduled_for: null,
    }));
  return { known, unknown };
};

/** What to save to put a task back as it was. */
export const undoPatch = (before: Task) => ({
  title: before.title,
  status: before.status,
  due_at: before.due_at ?? null,
  scheduled_for: before.scheduled_for ?? null,
});
