import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { plannerApi } from '../../../api';
import { Button } from '../../ui/Button';
import { Card } from '../../ui/Card';
import { Input } from '../../ui/Input';
import { useEventTarget } from '../../../lib/eventCalendars';
import { requestErrorMessage } from '../../../lib/requestErrors';
import { EventTargetSelect } from '../planner/EventTargetSelect';
import { PLAN_QUERY_KEYS } from './dayQueries';

const HOUR_MS = 60 * 60 * 1000;

/** The end the user typed, on the start's day (or the next one when it is earlier), else an hour after the start. */
const eventEnd = (start: Date, until: string): Date => {
  if (!until) return new Date(start.getTime() + HOUR_MS);
  const [hours, minutes] = until.split(':').map(Number);
  const end = new Date(start);
  end.setHours(hours, minutes, 0, 0);
  if (end < start) end.setDate(end.getDate() + 1);
  return end;
};

/** Adds a task or an event of the user's own; an event needs a time, a task may have one. The rest of the form appears with the title. */
export const DayAddForm: React.FC = () => {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState('');
  const [when, setWhen] = useState('');
  const [until, setUntil] = useState('');
  const { calendars, target, setTarget } = useEventTarget();

  const add = useMutation({
    mutationFn: async (kind: 'task' | 'event') => {
      const start = when ? new Date(when) : null;
      if (kind === 'event' && start) {
        await plannerApi.createLocalEvent({
          title: title.trim(),
          start_time: start.toISOString(),
          end_time: eventEnd(start, until).toISOString(),
          calendar_id: target,
        });
      } else {
        await plannerApi.createLocalTask({ title: title.trim(), due_at: start?.toISOString() ?? null });
      }
    },
    onSuccess: async () => {
      setTitle('');
      setWhen('');
      setUntil('');
      await Promise.all(PLAN_QUERY_KEYS.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
    },
  });
  const hasTitle = title.trim() !== '';

  return (
    <Card className="p-3">
      <form
        aria-label="Add to your plan"
        className="flex flex-wrap items-center gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (hasTitle && !add.isPending) add.mutate('task');
        }}
      >
        <div className="min-w-[12rem] flex-[3]">
          <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Add a task or an event" aria-label="Title" />
        </div>
        {hasTitle && (
          <>
            <div className="min-w-[12.5rem] flex-1">
              <Input type="datetime-local" value={when} onChange={(event) => setWhen(event.target.value)} aria-label="When" />
            </div>
            {when && (
              <div className="w-32">
                <Input type="time" value={until} onChange={(event) => setUntil(event.target.value)} aria-label="Until" title="End of an event" />
              </div>
            )}
            <Button type="submit" disabled={add.isPending}>
              Add task
            </Button>
            {when && calendars.length > 0 && (
              <div className="min-w-[10rem] flex-1">
                <EventTargetSelect calendars={calendars} value={target} onChange={setTarget} />
              </div>
            )}
            <Button
              type="button"
              variant="secondary"
              disabled={!when || add.isPending}
              title={when ? undefined : 'An event needs a time'}
              onClick={() => add.mutate('event')}
            >
              Add event
            </Button>
          </>
        )}
      </form>
      {add.isError && (
        <p role="alert" className="px-1 pt-2 text-sm text-red-600 dark:text-red-400">
          {requestErrorMessage(add.error, 'That could not be saved. Please try again.')}
        </p>
      )}
    </Card>
  );
};
