import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { plannerApi } from '../../api';
import { useEventTarget } from '../../lib/eventCalendars';
import { requestErrorMessage } from '../../lib/requestErrors';
import { EventTargetSelect } from './planner/EventTargetSelect';

const inputClass = 'rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm dark:border-gray-700 dark:bg-gray-900';

/** The Schedule widget's form for a new event, in Janus or in one of the user's calendars. */
export const DashboardEventForm: React.FC = () => {
  const queryClient = useQueryClient();
  const { calendars, target, setTarget } = useEventTarget();
  const [title, setTitle] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');

  const create = useMutation({
    mutationFn: () =>
      plannerApi.createLocalEvent({
        title,
        start_time: new Date(start).toISOString(),
        end_time: new Date(end || start).toISOString(),
        calendar_id: target,
      }),
    onSuccess: async () => {
      setTitle('');
      setStart('');
      setEnd('');
      await Promise.all(
        [['dashboard', 'schedule'], ['planner']].map((queryKey) => queryClient.invalidateQueries({ queryKey }))
      );
    },
  });
  const isComplete = title.trim() !== '' && start !== '';

  return (
    <form
      className="grid gap-2 rounded-xl border border-dashed border-gray-200 p-3 dark:border-gray-700"
      onSubmit={(event) => {
        event.preventDefault();
        if (isComplete) create.mutate();
      }}
    >
      <input
        value={title}
        onChange={(event) => setTitle(event.target.value)}
        placeholder={calendars.length > 0 ? 'Add an event' : 'Add a local event'}
        className={inputClass}
      />
      <div className="grid grid-cols-2 gap-2">
        <input
          type="datetime-local"
          aria-label="Event start"
          value={start}
          onChange={(event) => setStart(event.target.value)}
          className={inputClass}
        />
        <input
          type="datetime-local"
          aria-label="Event end"
          value={end}
          onChange={(event) => setEnd(event.target.value)}
          className={inputClass}
        />
      </div>
      <EventTargetSelect calendars={calendars} value={target} onChange={setTarget} />
      <button
        type="submit"
        disabled={create.isPending || !isComplete}
        className="rounded-lg bg-gray-900 px-3 py-2 text-sm font-medium text-white disabled:opacity-50 dark:bg-gray-100 dark:text-gray-900"
      >
        {create.isPending ? 'Saving…' : 'Add event'}
      </button>
      {create.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">
          {requestErrorMessage(create.error, 'That could not be saved. Please try again.')}
        </p>
      )}
    </form>
  );
};
