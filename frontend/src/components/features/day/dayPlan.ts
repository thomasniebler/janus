import { parseServerDate } from '../../../lib/serverTime';
import type { CalendarEvent, PlannerSuggestion, Task } from '../../../types';

/** Days with their own group on the Day page, today included; tasks due after them are listed under "Later". */
export const DAYS_SHOWN = 14;

const DAY_LABEL: Intl.DateTimeFormatOptions = { weekday: 'short', day: 'numeric', month: 'short' };

export const startOfDay = (value: Date): Date => new Date(value.getFullYear(), value.getMonth(), value.getDate());

export interface DayGroup {
  key: string;
  label: string;
  /** The day's midnight; groups that are not one day have none. */
  day?: Date;
  events: CalendarEvent[];
  tasks: Task[];
}

export interface DayPlan {
  /** Overdue (when there is any), today (always), the following days that have something, then "Later". */
  groups: DayGroup[];
  undated: Task[];
}

/** An all-day event covers calendar dates: imported ones are stored as UTC midnights, which are not local ones. */
const eventDate = (event: CalendarEvent, value: string): Date | null => {
  const midnight = /^(\d{4}-\d{2}-\d{2})[T ]00:00/.exec(value);
  return parseServerDate(event.all_day && midnight ? midnight[1] : value);
};

/** Whether the event began before this day and is only going on. */
export const isContinued = (event: CalendarEvent, day: Date | undefined): boolean => {
  const start = eventDate(event, event.start_time);
  return day !== undefined && start !== null && start < day;
};

/** The time an event ends on this day, or null when it goes on past it. */
export const endOnDay = (event: CalendarEvent, day: Date): Date | null => {
  const end = eventDate(event, event.end_time);
  return end !== null && end < new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1) ? end : null;
};

/** When a task is up: its due date, or the time it is scheduled for. */
export const taskDate = (task: Task): Date | null => parseServerDate(task.due_at ?? task.scheduled_for);

const byTime = (a: Date | null, b: Date | null): number => (a?.getTime() ?? 0) - (b?.getTime() ?? 0);

const dayLabel = (day: Date, offset: number): string => {
  const date = day.toLocaleDateString(undefined, DAY_LABEL);
  if (offset === 0) return `Today, ${date}`;
  return offset === 1 ? `Tomorrow, ${date}` : date;
};

/** Sorts events and open tasks into days, by the viewer's calendar. */
export const planDays = (events: readonly CalendarEvent[], tasks: readonly Task[], now: Date): DayPlan => {
  const today = startOfDay(now);
  const open = tasks.filter((task) => task.status !== 'Done').sort((a, b) => byTime(taskDate(a), taskDate(b)));
  const placed = events
    .map((event) => ({ event, start: eventDate(event, event.start_time), end: eventDate(event, event.end_time) }))
    .filter(({ start, end }) => start !== null && ((end !== null && end > today) || start >= today))
    .sort((a, b) => Number(b.event.all_day) - Number(a.event.all_day) || byTime(a.start, b.start));

  const days = Array.from({ length: DAYS_SHOWN }, (_, offset): DayGroup => {
    const day = new Date(today.getFullYear(), today.getMonth(), today.getDate() + offset);
    const next = new Date(today.getFullYear(), today.getMonth(), today.getDate() + offset + 1);
    const isOnDay = (date: Date | null) => date !== null && date >= day && date < next;
    return {
      key: `day-${offset}`,
      label: dayLabel(day, offset),
      day,
      // An event stands on every day it covers; one that ends at midnight does not reach the next day.
      events: placed
        .filter(({ start, end }) => isOnDay(start) || (start! < day && end !== null && end > day))
        .map(({ event }) => event),
      tasks: open.filter((task) => isOnDay(taskDate(task))),
    };
  });
  const lastDay = new Date(today.getFullYear(), today.getMonth(), today.getDate() + DAYS_SHOWN);
  const extra = (key: string, label: string, matches: (date: Date) => boolean): DayGroup[] => {
    const matching = open.filter((task) => {
      const date = taskDate(task);
      return date !== null && matches(date);
    });
    return matching.length > 0 ? [{ key, label, events: [], tasks: matching }] : [];
  };

  return {
    groups: [
      ...extra('overdue', 'Overdue', (date) => date < today),
      ...days.filter((day, offset) => offset === 0 || day.events.length + day.tasks.length > 0),
      ...extra('later', 'Later', (date) => date >= lastDay),
    ],
    undated: open.filter((task) => taskDate(task) === null),
  };
};

/** Suggested changes of an event on the page belong under that event; the rest are listed on their own. */
export const splitSuggestions = (suggestions: readonly PlannerSuggestion[], events: readonly CalendarEvent[]) => {
  const own = new Set(events.filter((event) => !event.read_only).map((event) => event.id));
  const isForEvent = (suggestion: PlannerSuggestion) =>
    suggestion.suggestion_type === 'event_update' && own.has(suggestion.target_event_id ?? -1);
  return { forEvents: suggestions.filter(isForEvent), others: suggestions.filter((suggestion) => !isForEvent(suggestion)) };
};
