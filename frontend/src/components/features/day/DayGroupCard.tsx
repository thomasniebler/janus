import React from 'react';
import { Trash2 } from 'lucide-react';

import { calendarEventItemId } from '../../../hooks/pageContextSections';
import { formatServerDate, formatServerTime } from '../../../lib/serverTime';
import type { CalendarEvent, PlannerSuggestion, Task } from '../../../types';
import { placeOf, type PlannerDeleteTarget } from '../../../hooks/usePlannerItemDelete';
import { Card } from '../../ui/Card';
import { EventCalendarName } from '../planner/EventCalendarName';
import { TaskDetails } from '../planner/TaskOrigin';
import { endOnDay, isContinued, taskDate, type DayGroup } from './dayPlan';
import { SuggestionRow, type SuggestionAnswer } from './SuggestionRow';

const CLOCK: Intl.DateTimeFormatOptions = { hour: '2-digit', minute: '2-digit' };
const mutedClass = 'text-[13px] text-gray-500 dark:text-gray-400';

const DeleteButton: React.FC<{ title: string; onClick: () => void }> = ({ title, onClick }) => (
  <button
    type="button"
    aria-label={`Delete ${title}`}
    onClick={onClick}
    className="-my-1 shrink-0 self-start rounded-full p-2 text-gray-400 hover:bg-gray-500/10 hover:text-accent"
  >
    <Trash2 size={15} />
  </button>
);

/** What stands before an event: its start, or on a later day of a longer event when it ends. */
const eventWhen = (event: CalendarEvent, day: Date | undefined): string | null => {
  if (event.all_day) return 'All day';
  if (!day || !isContinued(event, day)) return formatServerTime(event.start_time, CLOCK);
  const end = endOnDay(event, day);
  const time = end && formatServerTime(end, CLOCK);
  return time ? `until ${time.replace(/\s/g, '\u00a0')}` : 'All day';
};

interface EventRowProps {
  event: CalendarEvent;
  day?: Date;
  showCalendar: boolean;
  onDelete: () => void;
  children?: React.ReactNode;
}

const EventRow: React.FC<EventRowProps> = ({ event, day, showCalendar, onDelete, children }) => (
  <li data-ui-item={`calendar_event:${calendarEventItemId(event)}`} className="flex gap-3 py-2">
    <span className="w-[4.6rem] shrink-0 text-[15px] font-semibold tabular-nums">
      {eventWhen(event, day)}
    </span>
    <div className="min-w-0 flex-1">
      <p className="break-words text-[15px] font-semibold">{event.title}</p>
      {event.location && <p className={mutedClass}>{event.location}</p>}
      {(showCalendar || event.read_only) && <p className={mutedClass}><EventCalendarName event={event} /></p>}
      {children}
    </div>
    {!event.read_only && <DeleteButton title={event.title} onClick={onDelete} />}
  </li>
);

/** What stands at the end of a task's line: its time today, its date when the group is not one day. */
const taskWhen = (task: Task, groupKey: string): string | null => {
  const date = taskDate(task);
  if (!date) return null;
  if (groupKey === 'overdue' || groupKey === 'later') return formatServerDate(date, { day: 'numeric', month: 'short' });
  const isDateOnly = date.getHours() === 0 && date.getMinutes() === 0;
  return isDateOnly ? null : formatServerTime(date, CLOCK);
};

interface TaskRowProps {
  task: Task;
  groupKey: string;
  showOrigin: boolean;
  onDone: () => void;
  onDelete: () => void;
}

const TaskRow: React.FC<TaskRowProps> = ({ task, groupKey, showOrigin, onDone, onDelete }) => (
  <li data-ui-item={`task:${task.id}`} className="flex items-start gap-3 py-1.5">
    {task.read_only ? (
      <span aria-hidden="true" className="mx-1.5 mt-2 h-2 w-2 shrink-0 rounded-full bg-gray-400" />
    ) : (
      <input
        type="checkbox"
        aria-label={`Mark ${task.title} done`}
        checked={false}
        onChange={onDone}
        className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer accent-primary"
      />
    )}
    <div className="min-w-0 flex-1">
      <p className="break-words text-[15px]">{task.title}</p>
      <TaskDetails task={task} showOrigin={showOrigin} className={mutedClass} />
    </div>
    <span className={`shrink-0 ${groupKey === 'overdue' ? 'text-[13px] font-semibold text-accent' : mutedClass}`}>
      {taskWhen(task, groupKey)}
    </span>
    {!task.read_only && <DeleteButton title={task.title} onClick={onDelete} />}
  </li>
);

interface DayGroupCardProps {
  group: DayGroup;
  /** Shown when the group is empty (today always has a card). */
  emptyText?: string;
  /** Suggested changes of the events in this group. */
  suggestions?: PlannerSuggestion[];
  onAnswer?: SuggestionAnswer;
  isAnswering?: boolean;
  /** Tasks from several places are on the page, so each one says where it lives. */
  showOrigin?: boolean;
  /** Events from several calendars are on the page, so Janus's own say so too. */
  showCalendars?: boolean;
  onDone: (task: Task) => void;
  onDelete: (target: PlannerDeleteTarget) => void;
}

/** One day (or "Overdue", "Later", "No date"): its events by time, then its tasks to tick off. */
export const DayGroupCard: React.FC<DayGroupCardProps> = ({ group, emptyText, suggestions = [], onAnswer, isAnswering, showOrigin = false, showCalendars = false, onDone, onDelete }) => {
  const headingId = `day-group-${group.key}`;
  return (
    <Card className="px-5 py-4" role="region" aria-labelledby={headingId}>
      <h2 id={headingId} className="text-base font-bold">{group.label}</h2>
      {group.events.length + group.tasks.length === 0 && emptyText && <p className={`pt-1 ${mutedClass}`}>{emptyText}</p>}
      <ul className="mt-1">
        {group.events.map((event) => (
          <EventRow
            key={calendarEventItemId(event)}
            event={event}
            day={group.day}
            showCalendar={showCalendars}
            onDelete={() => onDelete({ kind: 'event', id: event.id, title: event.title })}
          >
            {onAnswer &&
              // Once per event: on its first day, or today when it is already going on.
              (group.key === 'day-0' || !isContinued(event, group.day)) &&
              suggestions
                .filter((suggestion) => !event.read_only && suggestion.target_event_id === event.id)
                .map((suggestion) => (
                  <SuggestionRow key={suggestion.id} suggestion={suggestion} onAnswer={onAnswer} disabled={isAnswering} eventTitle={event.title} />
                ))}
          </EventRow>
        ))}
        {group.tasks.map((task) => (
          <TaskRow
            key={`${task.source}-${task.id}`}
            task={task}
            groupKey={group.key}
            showOrigin={showOrigin || task.read_only}
            onDone={() => onDone(task)}
            onDelete={() => onDelete({ kind: 'task', id: task.id, title: task.title, place: placeOf(task) })}
          />
        ))}
      </ul>
    </Card>
  );
};
