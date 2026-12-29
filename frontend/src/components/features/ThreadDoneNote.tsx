import React from 'react';
import { Check, Undo2 } from 'lucide-react';

import type { ConversationSummary } from '../../types';
import { useSetThreadDone } from './chatThreads';

/** Says that Janus closed a thread by itself, with the way back; nothing for any other thread. */
export const ThreadDoneNote: React.FC<{ thread: ConversationSummary; title: string }> = ({ thread, title }) => {
  const reopen = useSetThreadDone();
  if (thread.state !== 'done' || !thread.done_by_janus) return null;
  return (
    <div className="mt-2 text-[13px]">
      <p className="flex flex-wrap items-center gap-x-3">
        <span className="flex items-center gap-1.5 font-semibold text-primary dark:text-gray-100 uiv2:text-v2-accent uiv3:text-v3-ember uiv4:text-v4-ink">
          <Check size={14} aria-hidden="true" /> {thread.todo?.done ? 'Thread done, task ticked off' : 'Thread done'}
        </span>
        <button
          type="button"
          aria-label={`Undo: ${title} is done`}
          disabled={reopen.isPending}
          onClick={() => reopen.mutate({ id: thread.id, done: false })}
          className="inline-flex min-h-8 items-center gap-1 text-gray-500 hover:underline dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted"
        >
          <Undo2 size={13} aria-hidden="true" /> Undo
        </button>
      </p>
      {reopen.isError && <p role="alert" className="text-red-600 dark:text-red-400">That did not work. Please try again.</p>}
    </div>
  );
};
