import type { EventCalendars } from '../../../lib/eventCalendars';

/** Two calendars Janus may write to. */
export const eventCalendars = (defaultId: string | null = null): EventCalendars => ({
  default_id: defaultId,
  calendars: [
    { id: 'work', name: 'Work', color: '#4285f4' },
    { id: 'family', name: 'Family', color: '#ef6c00' },
  ],
});
