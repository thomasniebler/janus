import { calendarEventItemId } from '../../../hooks/pageContextSections';
import { flattenTaskTree } from '../../../lib/taskTree';
import type { CalendarEvent, Email, Task } from '../../../types';
import type { DayAheadItem } from './dayAhead';

const SHOWN_MAILS = 3;

/** The important mails the home page lists. */
export const shownMail = (emails: Email[] | undefined): Email[] => (emails ?? []).slice(0, SHOWN_MAILS);

/** The events and tasks behind the listed day-ahead items: all that Janus may see and point at. */
export const shownPlan = (
  items: readonly DayAheadItem[],
  events: readonly CalendarEvent[] | undefined,
  tasks: readonly Task[] | undefined
): { events: CalendarEvent[]; tasks: Task[] } => {
  const shown = new Set(items.map((item) => item.uiItem));
  return {
    events: (events ?? []).filter((event) => shown.has(`calendar_event:${calendarEventItemId(event)}`)),
    // Without its subtasks: each one is listed, or not, on its own.
    tasks: flattenTaskTree(tasks ?? [])
      .filter((task) => shown.has(`task:${task.id}`))
      .map((task) => ({ ...task, children: [] })),
  };
};
