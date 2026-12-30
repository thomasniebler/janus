import React from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { CalendarPlus } from 'lucide-react';

import { EVENT_CALENDARS_KEY, eventCalendarsApi, useEventCalendars } from '../../../lib/eventCalendars';
import { Card, CardContent, CardHeader } from '../../ui/Card';
import { EventTargetSelect } from './EventTargetSelect';

/** The calendar new events go into; shown once Janus may write to one. */
export const NewEventsCard: React.FC = () => {
  const queryClient = useQueryClient();
  const { data } = useEventCalendars();
  const choose = useMutation({
    mutationFn: eventCalendarsApi.choose,
    onSuccess: ({ data: saved }) => queryClient.setQueryData(EVENT_CALENDARS_KEY, saved),
  });
  if (!data || data.calendars.length === 0) return null;

  return (
    <Card>
      <CardHeader>
        <h2 className="flex items-center gap-2 text-lg font-bold">
          <CalendarPlus size={20} className="text-primary" />
          New events
        </h2>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <EventTargetSelect
          label="New events go into"
          calendars={data.calendars}
          value={choose.isPending ? choose.variables : data.default_id}
          onChange={(calendarId) => choose.mutate(calendarId)}
          disabled={choose.isPending}
        />
        <p className="text-gray-500 dark:text-gray-400">
          You can pick another calendar for each event. The list has the ticked Google calendars you may write to.
        </p>
        {choose.isError && (
          <p role="alert" className="text-red-600 dark:text-red-400">
            That could not be saved. Please try again.
          </p>
        )}
      </CardContent>
    </Card>
  );
};
