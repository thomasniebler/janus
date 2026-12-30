import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import type { CalendarEvent } from '../types';
import { parseResponse } from './apiValidation';
import api from './httpClient';

const eventCalendarsSchema = z.looseObject({
  /** The calendar the user chose for new events; `null` is Janus itself. */
  default_id: z.string().nullable(),
  calendars: z.array(z.looseObject({ id: z.string(), name: z.string(), color: z.string().nullable() })),
});

export type EventCalendars = z.infer<typeof eventCalendarsSchema>;

/** The calendars new events can go into, besides Janus itself. */
export const eventCalendarsApi = {
  get: () => parseResponse(eventCalendarsSchema)(api.get('/api/planner/event-calendars')),
  choose: (calendarId: string | null) =>
    parseResponse(eventCalendarsSchema)(api.put('/api/planner/event-calendars', { calendar_id: calendarId })),
};

export const EVENT_CALENDARS_KEY = ['planner', 'event-calendars'] as const;

export const useEventCalendars = () =>
  useQuery({ queryKey: EVENT_CALENDARS_KEY, queryFn: async () => (await eventCalendarsApi.get()).data });

/** Where the event being added goes: the user's calendar for new events until they pick another one here. */
export const useEventTarget = () => {
  const { data } = useEventCalendars();
  const [picked, setPicked] = useState<string | null | undefined>(undefined);
  const calendars = data?.calendars ?? [];
  const wanted = picked === undefined ? (data?.default_id ?? null) : picked;
  const target = calendars.some((calendar) => calendar.id === wanted) ? wanted : null;
  return { calendars, target, setTarget: setPicked };
};

/** Whether events come from more than Janus itself, so that each one has to say which calendar it is in. */
export const haveSeveralCalendars = (events: readonly CalendarEvent[] = []): boolean => events.some((event) => event.read_only);
