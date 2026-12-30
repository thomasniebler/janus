import React from 'react';

import type { EventCalendars } from '../../../lib/eventCalendars';
import { Select } from '../../ui/Input';

interface EventTargetSelectProps {
  calendars: EventCalendars['calendars'];
  /** `null`: the event stays in Janus. */
  value: string | null;
  onChange: (calendarId: string | null) => void;
  /** Shown above the field; without it each entry says that it is a calendar. */
  label?: string;
  disabled?: boolean;
}

/** Which calendar a new event goes into. Without a calendar Janus may write to there is nothing to choose. */
export const EventTargetSelect: React.FC<EventTargetSelectProps> = ({ calendars, value, onChange, label, disabled }) => {
  if (calendars.length === 0) return null;
  return (
    <Select
      label={label}
      aria-label={label ? undefined : 'Calendar for the event'}
      title="Calendar for the event"
      value={value ?? ''}
      onChange={(event) => onChange(event.target.value || null)}
      disabled={disabled}
    >
      <option value="">{label ? 'Only in Janus' : 'Calendar: only in Janus'}</option>
      {calendars.map((calendar) => (
        <option key={calendar.id} value={calendar.id}>
          {label ? calendar.name : `Calendar: ${calendar.name}`}
        </option>
      ))}
    </Select>
  );
};
