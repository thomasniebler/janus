import React from 'react';
import { ArrowLeft, Check, CircleAlert, RotateCcw, X } from 'lucide-react';

import type { ConversationSummary } from '../../types';
import { Button } from '../ui/Button';
import { ThreadStateMarker } from './ThreadCard';
import { WorkStepsFold } from './WorkSteps';
import { TopicChip } from './topics/TopicChip';
import { isDone, isThread } from './chatThreads';

interface ThreadBarProps {
  thread: ConversationSummary;
  title: string;
  /** Leads back to the main chat, or closes the thread shown beside it (`isPane`). */
  onLeave: () => void;
  isPane?: boolean;
  onSetDone: (done: boolean) => void;
  isSaving?: boolean;
  /** Stands before the buttons, such as the button that tells how Janus worked. */
  details?: React.ReactNode;
}

/** The head of an open thread: the way back, its title, state and topic, the mark as done, its steps, and its task. */
export const ThreadBar: React.FC<ThreadBarProps> = ({ thread, title, onLeave, isPane = false, onSetDone, isSaving, details }) => {
  const done = isDone(thread);
  return (
    <div className="border-b border-gray-200 px-3 py-2 dark:border-gray-800" data-testid="thread-bar">
      <div className="relative flex items-center gap-2">
        {!isPane && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="px-2"
            onClick={onLeave}
            aria-label="Back to the main chat"
            title="Back to the main chat"
            icon={<ArrowLeft size={16} />}
          />
        )}
        <div className="min-w-0 flex-1">
          <h3 className="truncate text-sm font-semibold">{title}</h3>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
            <ThreadStateMarker thread={thread} />
            <TopicChip topic={thread.topic} item={{ kind: 'thread', id: thread.id }} />
          </div>
        </div>
        {details}
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={isSaving}
          onClick={() => onSetDone(!done)}
          icon={done ? <RotateCcw size={14} /> : <Check size={14} />}
        >
          {done ? 'Reopen' : 'Done'}
        </Button>
        {isPane && (
          <Button type="button" variant="ghost" size="sm" onClick={onLeave} aria-label="Close thread" icon={<X size={15} />} />
        )}
      </div>
      <WorkStepsFold thread={thread} />
      {thread.brief && (
        <details className="mt-1.5 text-xs text-gray-600 dark:text-gray-300">
          <summary className="cursor-pointer select-none font-medium">Task from the main chat</summary>
          <p className="mt-1 max-h-40 overflow-y-auto whitespace-pre-wrap">{thread.brief}</p>
        </details>
      )}
    </div>
  );
};

/** Shown when the last message has no reply and nothing works on it: a restart or an error ended the reply. */
export const InterruptedNotice: React.FC<{
  conversation: ConversationSummary;
  onContinue: () => void;
  isStarting?: boolean;
}> = ({ conversation, onContinue, isStarting }) => (
  <div
    role="status"
    className="mx-3 mt-3 flex items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-700 dark:border-amber-900/30 dark:bg-amber-900/20 dark:text-amber-300"
  >
    <span className="flex items-center gap-2">
      <CircleAlert size={16} aria-hidden="true" />
      {isThread(conversation) ? 'This thread was interrupted.' : 'The last reply was interrupted.'}
    </span>
    <Button type="button" variant="outline" size="sm" onClick={onContinue} isLoading={isStarting}>
      Continue
    </Button>
  </div>
);
