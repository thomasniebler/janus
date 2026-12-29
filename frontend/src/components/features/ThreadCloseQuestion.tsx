import React from 'react';

import type { ConversationSummary } from '../../types';
import { useAnswerClose } from './handovers';
import { BUTTON_CLASS, FIRST_CLASS, OPTION_CLASS } from './ui-blocks/answerButtons';

interface ThreadCloseQuestionProps {
  thread: ConversationSummary;
  /** Names the task, where the question does not stand below it. */
  showTask?: boolean;
  className?: string;
}

/** Asks what becomes of a thread whose task was ticked off while it works; nothing for any other thread. */
export const ThreadCloseQuestion: React.FC<ThreadCloseQuestionProps> = ({ thread, showTask = false, className = '' }) => {
  const answer = useAnswerClose();
  if (!thread.close_asked) return null;
  const button = (label: string, close: boolean, look: string) => (
    <button
      type="button"
      disabled={answer.isPending}
      onClick={() => answer.mutate({ threadId: thread.id, close })}
      className={`${BUTTON_CLASS} ${look}`}
    >
      {label}
    </button>
  );
  return (
    <div role="group" aria-label={`Close the thread of ${thread.todo?.title ?? 'this task'} too?`} className={className}>
      <p className="mb-2 break-words text-[13px]">
        {showTask && thread.todo ? `“${thread.todo.title}” is ticked off.` : 'Ticked off.'}{' '}
        {thread.state === 'approval' ? 'The thread still waits for your approval.' : 'The thread is still working on it.'}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {button('Close both', true, FIRST_CLASS)}
        {button('Keep running', false, OPTION_CLASS)}
      </div>
      {answer.isError && <p role="alert" className="mt-1 text-xs text-red-600 dark:text-red-400">That did not work. Please try again.</p>}
    </div>
  );
};
