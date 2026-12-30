import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Undo2 } from 'lucide-react';
import { Link } from 'react-router-dom';

import { senderName } from '../../../lib/mailText';
import { formatServerDate, parseServerDate } from '../../../lib/serverTime';
import { REMINDERS_KEY, remindersApi, useReminders, type Reminder } from '../../../lib/taskBackendsApi';
import { startOfDay } from '../day/dayPlan';
import { MUTED_CLASS } from '../side-panel/panelStyles';

const ReminderRow: React.FC<{ reminder: Reminder; onDone: () => void }> = ({ reminder, onDone }) => {
  const due = parseServerDate(reminder.due_at);
  const isOverdue = due !== null && due < startOfDay(new Date());
  return (
    <li className="flex gap-3 py-1.5">
      <input
        type="checkbox"
        aria-label={`Mark ${reminder.title} done`}
        checked={false}
        onChange={onDone}
        className="mt-0.5 h-5 w-5 shrink-0 cursor-pointer accent-primary"
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <span className="min-w-0 break-words text-[15px]">{reminder.title}</span>
          <span className={`shrink-0 ${isOverdue ? 'text-[13px] font-semibold text-accent' : MUTED_CLASS}`}>
            {formatServerDate(due, { day: 'numeric', month: 'short' })}
          </span>
        </div>
        {reminder.notes && <p className={`break-words ${MUTED_CLASS}`}>{reminder.notes}</p>}
        {reminder.source_email_id !== null && reminder.source_sender && (
          <Link to={`/emails?email=${reminder.source_email_id}`} className={`block truncate hover:underline ${MUTED_CLASS}`}>
            From {senderName(reminder.source_sender)}: {reminder.source_subject || '(no subject)'}
          </Link>
        )}
      </div>
    </li>
  );
};

/** What Janus took from mail to remind the user of, each with its mail and a box to tick it off. */
export const ReminderList: React.FC<{ frame: (list: React.ReactNode) => React.ReactNode }> = ({ frame }) => {
  const queryClient = useQueryClient();
  const { data: reminders = [] } = useReminders();
  const [done, setDone] = useState<Reminder | null>(null);
  const change = useMutation({
    mutationFn: ({ reminder, isDone }: { reminder: Reminder; isDone: boolean }) =>
      isDone ? remindersApi.complete(reminder.id) : remindersApi.reopen(reminder.id),
    onSuccess: (_response, { reminder, isDone }) => {
      setDone(isDone ? reminder : null);
      return queryClient.invalidateQueries({ queryKey: REMINDERS_KEY });
    },
  });
  if (reminders.length === 0 && !done) return null;
  return frame(
    <>
      {change.isError && (
        <p role="alert" className="text-sm text-red-600 dark:text-red-400">That could not be saved. Please try again.</p>
      )}
      <ul>
        {reminders.map((reminder) => (
          <ReminderRow key={reminder.id} reminder={reminder} onDone={() => change.mutate({ reminder, isDone: true })} />
        ))}
      </ul>
      {done && (
        <p role="status" className="flex flex-wrap items-center gap-x-3 text-[13px]">
          <span className="min-w-0 break-words">Done: {done.title}</span>
          <button
            type="button"
            aria-label={`Undo: ${done.title}`}
            onClick={() => change.mutate({ reminder: done, isDone: false })}
            className={`inline-flex min-h-8 items-center gap-1 hover:underline ${MUTED_CLASS}`}
          >
            <Undo2 size={13} aria-hidden="true" /> Undo
          </button>
        </p>
      )}
    </>
  );
};
