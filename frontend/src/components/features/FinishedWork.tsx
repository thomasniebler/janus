import React, { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Check, CircleHelp } from 'lucide-react';

import { toChatMessages } from '../../contexts/chatFrames';
import { episodeApi, type Episode } from '../../lib/episodeApi';
import { formatServerDate } from '../../lib/serverTime';
import type { ConversationSummary } from '../../types';
import { ChatMessageRow } from './ChatMessageRow';
import { episodesQueryKey } from './chatWindow';
import { conversationTitle } from './conversationTitle';

/** Lines shown above the transcript before "earlier ones" is pressed. */
const SHOWN_ABOVE = 5;
const MUTED = 'text-gray-500 dark:text-gray-400 uiv2:text-v2-text-muted uiv3:text-v3-text-muted uiv4:text-v4-ink-muted';
const ACCENT = 'text-primary dark:text-blue-300 uiv2:text-v2-accent uiv3:text-v3-ember uiv4:text-v4-ink';

const shortDate = (value: string | null | undefined) =>
  formatServerDate(value, { day: 'numeric', month: 'short' }) ?? '';

interface FinishedLineProps {
  title: string;
  /** The outcome on one line; model output, shown as plain text. */
  result?: string | null;
  date?: string | null;
  /** 0 when fresh, 1 when it is about to leave the chat. */
  fade?: number;
  isOpen?: boolean;
  /** What pressing it does, for assistive technology: "Open thread", "Show messages". */
  action: string;
  onPress: () => void;
}

/** Finished work on one line: its name, what came of it and when. It dims as it fades from memory. */
export const FinishedLine: React.FC<FinishedLineProps> = ({ title, result, date, fade = 0, isOpen = false, action, onPress }) => (
  <button
    type="button"
    data-testid="finished-line"
    aria-expanded={action === 'Show messages' ? isOpen : undefined}
    aria-label={`${action}: ${title}`}
    onClick={onPress}
    // Never below what stays readable; full strength while it is used.
    style={{ opacity: isOpen ? 1 : 1 - 0.5 * Math.min(1, Math.max(0, fade)) }}
    className="flex min-h-8 w-full items-baseline gap-2.5 rounded-md px-2 py-1 text-left text-[13px] transition-opacity hover:!opacity-100 focus-visible:!opacity-100 hover:bg-gray-500/10"
  >
    <Check size={13} aria-hidden="true" className={`shrink-0 translate-y-0.5 ${ACCENT}`} />
    <span className="min-w-0 flex-1 truncate">
      <span className="font-medium">{title}</span>
      {result && <span className={MUTED}> · {result}</span>}
    </span>
    {date && <span className={`shrink-0 text-xs ${MUTED}`}>{shortDate(date)}</span>}
  </button>
);

/** A finished subject of the main chat; pressing it shows the messages it stands for. */
const SectionLine: React.FC<{ episode: Episode }> = ({ episode }) => {
  const [isOpen, setIsOpen] = useState(false);
  const queryClient = useQueryClient();
  const original = useMutation({
    mutationFn: async () => toChatMessages((await episodeApi.open(episode.id)).data.messages),
    // Opened again: it stays for another while.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: episodesQueryKey }),
  });
  const toggle = () => {
    if (!isOpen && !original.data && !original.isPending) original.mutate();
    setIsOpen(!isOpen);
  };
  return (
    <>
      <FinishedLine
        title={episode.title}
        result={episode.result}
        date={episode.happened_at}
        fade={episode.fade}
        isOpen={isOpen}
        action="Show messages"
        onPress={toggle}
      />
      {isOpen && (
        <div role="group" aria-label={`Messages of ${episode.title}`} className="my-1 ml-3 space-y-3 border-l-2 border-gray-500/30 py-2 pl-3">
          {original.isPending && <p className={`text-xs ${MUTED}`}>Loading…</p>}
          {original.isError && <p role="alert" className="text-xs text-red-600 dark:text-red-400">The messages could not be loaded.</p>}
          {original.data?.map((message, index) => <ChatMessageRow key={message.id ?? index} message={message} isActive={false} />)}
        </div>
      )}
    </>
  );
};

/** A done thread the user has seen, where it stood in the chat: one line that opens it. */
export const ThreadLine: React.FC<{ thread: ConversationSummary; episode?: Episode; onOpen: () => void }> = ({ thread, episode, onOpen }) => (
  <FinishedLine
    title={episode?.title ?? conversationTitle(thread)}
    result={episode?.result ?? thread.preview}
    date={episode?.happened_at ?? thread.done_at}
    // Without a line it has left the memory; scrolled up to, it is still there.
    fade={episode?.fade ?? 1}
    action="Open thread"
    onPress={onOpen}
  />
);

interface FinishedWorkProps {
  /** The lines whose original is not on the screen below, oldest first. */
  episodes: Episode[];
  /** Open threads that wait for an answer further up. */
  questions: ConversationSummary[];
  threads: ConversationSummary[];
  onOpenThread: (thread: ConversationSummary) => void;
}

/**
 * What stands above the messages of the main chat instead of everything that was: finished work as
 * one line each, and the questions still open from further up, which never fade.
 */
export const FinishedWork: React.FC<FinishedWorkProps> = ({ episodes, questions, threads, onOpenThread }) => {
  const [showsAll, setShowsAll] = useState(false);
  if (episodes.length === 0 && questions.length === 0) return null;
  const shown = showsAll ? episodes : episodes.slice(-SHOWN_ABOVE);
  const earlier = episodes.length - shown.length;
  return (
    <section aria-label="Finished and still open" className="border-b border-gray-500/20 pb-2">
      {earlier > 0 && (
        <button type="button" onClick={() => setShowsAll(true)} className={`min-h-8 w-full px-2 text-left text-xs hover:underline ${MUTED}`}>
          {earlier} more finished {earlier === 1 ? 'thing' : 'things'}
        </button>
      )}
      {shown.map((episode) => {
        const thread = threads.find((item) => item.id === episode.thread_id);
        return thread ? (
          <ThreadLine key={episode.id} thread={thread} episode={episode} onOpen={() => onOpenThread(thread)} />
        ) : (
          episode.kind === 'section' && <SectionLine key={episode.id} episode={episode} />
        );
      })}
      {questions.map((thread) => (
        <button
          key={thread.id}
          type="button"
          data-testid="open-question-line"
          onClick={() => onOpenThread(thread)}
          className="flex min-h-8 w-full items-baseline gap-2.5 rounded-md px-2 py-1 text-left text-[13px] text-amber-700 hover:bg-amber-500/10 dark:text-amber-300"
        >
          <CircleHelp size={13} aria-hidden="true" className="shrink-0 translate-y-0.5" />
          <span className="min-w-0 flex-1 truncate">
            Still open{shortDate(thread.report?.created_at) && ` from ${shortDate(thread.report?.created_at)}`}: {conversationTitle(thread)}
          </span>
          <span className="shrink-0 text-xs underline underline-offset-4">Show</span>
        </button>
      ))}
    </section>
  );
};

/** Where the part begins that came in since the user last looked. */
export const NewDivider: React.FC<{ count: number; since: string }> = ({ count, since }) => (
  <div
    role="separator"
    data-new-divider
    aria-label={`${count} new ${since}`}
    className={`flex items-center gap-3 py-1 text-xs font-semibold ${ACCENT}`}
  >
    <span className="h-px flex-1 bg-current opacity-40" />
    {count} new {since}
    <span className="h-px flex-1 bg-current opacity-40" />
  </div>
);
