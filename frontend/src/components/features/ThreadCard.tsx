import React from 'react';
import { Check, ChevronRight, CircleAlert, Clock, Hand, MessageSquare, RefreshCw } from 'lucide-react';

import type { ConversationSummary } from '../../types';
import { WorkStepsPreview } from './WorkSteps';
import { threadStateLabel } from './chatThreads';

const QUIET = 'text-gray-500 dark:text-gray-400';
const ATTENTION = 'text-amber-700 dark:text-amber-300';
const ACCENT = 'text-primary uiv2:text-v2-accent uiv3:text-v3-accent';

/** What a thread is doing, as an icon with words. */
export const ThreadStateMarker: React.FC<{ thread: ConversationSummary; className?: string }> = ({
  thread,
  className = '',
}) => {
  const looks = {
    running: { Icon: RefreshCw, tone: QUIET },
    waiting: { Icon: Clock, tone: QUIET },
    approval: { Icon: Hand, tone: ATTENTION },
    interrupted: { Icon: CircleAlert, tone: ATTENTION },
    done: { Icon: Check, tone: QUIET },
    empty: { Icon: MessageSquare, tone: QUIET },
    open: { Icon: MessageSquare, tone: thread.unread ? `${ACCENT} font-semibold` : QUIET },
  } as const;
  const { Icon, tone } = looks[thread.state ?? 'open'];
  return (
    <span className={`flex items-center gap-1 text-[11px] ${tone} ${className}`} data-testid="thread-state">
      <Icon size={11} className={thread.state === 'running' ? 'animate-spin' : ''} aria-hidden="true" />
      {threadStateLabel(thread)}
    </span>
  );
};

interface ThreadCardProps {
  thread: ConversationSummary;
  title: string;
  /** Whether the thread is open beside the main chat. */
  isOpen?: boolean;
  onOpen: () => void;
}

/** A thread as the main chat shows it: title, what it is doing, its steps, and the start of its newest reply unless that stands in the chat as a message. */
export const ThreadCard: React.FC<ThreadCardProps> = ({ thread, title, isOpen = false, onOpen }) => (
  <button
    type="button"
    data-testid="thread-card"
    aria-label={`Open thread ${title}, ${threadStateLabel(thread)}`}
    aria-current={isOpen ? 'true' : undefined}
    onClick={onOpen}
    className={`flex w-full items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left transition-colors hover:border-primary/60 uiv2:hover:border-v2-accent uiv3:hover:border-v3-accent ${
      isOpen
        ? 'border-primary bg-primary/5 uiv2:border-v2-accent uiv3:border-v3-accent'
        : 'border-gray-200 bg-white/60 dark:border-gray-700 dark:bg-gray-900/40'
    } ${thread.state === 'done' ? 'opacity-70' : ''}`}
  >
    <span className="min-w-0 flex-1">
      <span className="block truncate text-sm font-semibold text-gray-800 dark:text-gray-100">{title}</span>
      <ThreadStateMarker thread={thread} className="mt-0.5" />
      <WorkStepsPreview thread={thread} />
      {thread.preview && !thread.report && (
        <span className="mt-0.5 line-clamp-2 text-xs text-gray-600 dark:text-gray-300">{thread.preview}</span>
      )}
    </span>
    {thread.state === 'approval' && <span className={`shrink-0 text-xs font-semibold ${ATTENTION}`}>Review</span>}
    <ChevronRight size={15} className="shrink-0 text-gray-400" aria-hidden="true" />
  </button>
);
