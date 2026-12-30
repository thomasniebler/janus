import React from 'react';

import type { CalendarEvent } from '../../../types';

type NamedEvent = Pick<CalendarEvent, 'source_label' | 'calendar_name' | 'calendar_color'>;

/** The calendar an event is in, beside a dot in the calendar's own colour. */
export const EventCalendarName: React.FC<{ event: NamedEvent; className?: string }> = ({ event, className = '' }) => (
  <span title={event.calendar_name ? event.source_label : undefined} className={`inline-flex max-w-full items-baseline gap-1.5 ${className}`}>
    <span
      aria-hidden="true"
      className="h-2.5 w-2.5 shrink-0 rounded-full border border-black/20 bg-gray-400 dark:border-white/30"
      style={event.calendar_color ? { backgroundColor: event.calendar_color } : undefined}
    />
    <span className="sr-only">Calendar: </span>
    <span className="min-w-0 [overflow-wrap:anywhere]">{event.calendar_name ?? event.source_label}</span>
  </span>
);
