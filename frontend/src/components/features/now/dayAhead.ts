import { useQuery } from '@tanstack/react-query';

import { dashboardApi } from '../../../api';
import { calendarEventItemId } from '../../../hooks/pageContextSections';
import { haveSeveralCalendars } from '../../../lib/eventCalendars';
import { formatServerDate, formatServerTime, parseServerDate } from '../../../lib/serverTime';
import { flattenTaskTree } from '../../../lib/taskTree';
import type { CalendarEvent, Task } from '../../../types';

const DAY_MS = 24 * 60 * 60 * 1000;
/** From this much booked time on, a day counts as too full. */
const FULL_DAY_MS = 6 * 60 * 60 * 1000;

/** The same queries (and keys) as the dashboard's Schedule and Active Tasks widgets. */
export const useSchedule = () =>
  useQuery({
    queryKey: ['dashboard', 'schedule'],
    queryFn: async () => (await dashboardApi.getSchedule()).data,
    refetchInterval: 30000,
  });

export const useOpenTasks = () =>
  useQuery({
    queryKey: ['dashboard', 'tasks'],
    queryFn: async () => (await dashboardApi.getTasks()).data,
    refetchInterval: 30000,
  });

export interface DayAheadItem {
  key: string;
  /** `data-ui-item` value Janus uses to point at the item (JAN-251). */
  uiItem: string;
  when: string;
  title: string;
  tone: 'event' | 'task' | 'overdue';
  /** The event, when it has to say which calendar it is in. */
  inCalendar?: CalendarEvent;
}

const time = (value: string) => formatServerTime(value, { hour: '2-digit', minute: '2-digit' }) ?? '';

const isAhead = (event: CalendarEvent, now: Date): boolean => {
  const end = parseServerDate(event.end_time);
  return event.all_day || (end !== null && end > now);
};

const taskWhen = (due: Date, now: Date): string => {
  if (due < now) return 'Overdue';
  if (due.toDateString() === now.toDateString()) return time(due.toISOString());
  return formatServerDate(due, { weekday: 'short', day: 'numeric', month: 'short' }) ?? '';
};

/** What is still ahead: the rest of today's events, and open tasks due within a week or overdue; soonest first. */
export const dayAhead = (events: readonly CalendarEvent[], tasks: readonly Task[], now: Date): DayAheadItem[] => {
  const items: Array<DayAheadItem & { at: number }> = [];
  const showCalendars = haveSeveralCalendars(events);
  for (const event of events) {
    if (!isAhead(event, now)) continue;
    const id = calendarEventItemId(event);
    items.push({
      key: `event-${id}`,
      uiItem: `calendar_event:${id}`,
      when: event.all_day ? 'All day' : time(event.start_time),
      title: event.title,
      tone: 'event',
      inCalendar: showCalendars ? event : undefined,
      at: parseServerDate(event.start_time)?.getTime() ?? 0,
    });
  }
  for (const task of flattenTaskTree(tasks)) {
    const due = parseServerDate(task.due_at);
    if (!due || task.status === 'Done' || due.getTime() > now.getTime() + 7 * DAY_MS) continue;
    items.push({
      key: `task-${task.source}-${task.id}`,
      uiItem: `task:${task.id}`,
      when: taskWhen(due, now),
      title: task.title,
      tone: due < now ? 'overdue' : 'task',
      at: due.getTime(),
    });
  }
  return items.sort((a, b) => a.at - b.at).map(({ key, uiItem, when, title, tone, inCalendar }) => ({ key, uiItem, when, title, tone, inCalendar }));
};

/** Whether the user still has something to do today: an event ahead, or an open task that is due today or overdue. */
export const hasMoreToday = (events: readonly CalendarEvent[], tasks: readonly Task[], now: Date): boolean => {
  const dayEnd = new Date(now);
  dayEnd.setHours(24, 0, 0, 0);
  return (
    events.some((event) => isAhead(event, now)) ||
    flattenTaskTree(tasks).some((task) => {
      const due = parseServerDate(task.due_at);
      return due !== null && task.status !== 'Done' && due < dayEnd;
    })
  );
};

/** Whether today's timed events add up to a day with too little room left. */
export const isDayFull = (events: readonly CalendarEvent[]): boolean => {
  const booked = events
    .filter((event) => !event.all_day)
    .map((event) => (parseServerDate(event.end_time)?.getTime() ?? 0) - (parseServerDate(event.start_time)?.getTime() ?? 0))
    .reduce((total, length) => total + Math.max(0, length), 0);
  return booked >= FULL_DAY_MS;
};
