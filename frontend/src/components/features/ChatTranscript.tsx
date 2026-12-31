import React, { useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { History, Sparkles } from 'lucide-react';

import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import { chatVisit, type ChatVisit } from '../../lib/chatVisit';
import type { Episode } from '../../lib/episodeApi';
import type { ConversationSummary } from '../../types';
import { Button } from '../ui/Button';
import { ChatMessageRow } from './ChatMessageRow';
import { ParkedApprovals } from './waiting/ParkedApprovals';
import { FinishedWork, NewDivider, ThreadLine } from './FinishedWork';
import { JanusPost } from './JanusPost';
import { JanusStartedNote } from './JanusConversationMarkers';
import { MessageHandovers } from './MessageHandovers';
import { ThreadCard } from './ThreadCard';
import { ThreadCloseQuestion } from './ThreadCloseQuestion';
import { isThread, placeThreads, type PlacedThread, type ThreadStart } from './chatThreads';
import { EARLIER_STEP, linesAbove, questionsAbove, sinceLabel, transcriptWindow, useEpisodes } from './chatWindow';
import { conversationTitle } from './conversationTitle';
import { placeHandovers, useHandovers } from './handovers';

interface ChatTranscriptProps {
  /** Its name for assistive technology. */
  label: string;
  conversation?: ConversationSummary;
  /** All of the user's conversations; the main chat shows its threads. */
  conversations: ConversationSummary[];
  onContinueInThread: (start: ThreadStart) => void;
}

/** How close to the end (in pixels) still counts as reading the newest message. */
const END_TOLERANCE = 24;

/** Messages a page from the server holds at most. */
const MAX_PAGE = 200;

/** How far (in pixels) a finger pulls down at the top to bring earlier messages. */
const PULL_DISTANCE = 48;

/**
 * Keeps the newest message in view, or, when older ones were put in front, what the user was
 * looking at. Cards that change and a panel that gets narrower move nothing the user scrolled up to.
 * A chat with more new messages than fit opens where the new part begins (`newPartKey` names the look). Pulling further up at the
 * top calls `onReachTop`.
 */
const useTranscriptScroll = (messages: ChatMessage[], cards: unknown, newPartKey: string | null, onReachTop: () => void) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const beforeRef = useRef<{ first?: ChatMessage; last?: ChatMessage; height: number }>({ height: 0 });
  const atEndRef = useRef(true);

  useLayoutEffect(() => {
    const box = scrollRef.current;
    if (!box) return;
    const before = beforeRef.current;
    const [first, last] = [messages[0], messages[messages.length - 1]];
    if (before.last && before.last === last && before.first !== first) {
      box.scrollTop += box.scrollHeight - before.height;
    } else {
      // At once: a smooth scroll would run through the whole chat on every visit.
      box.scrollTop = box.scrollHeight;
      atEndRef.current = true;
    }
    beforeRef.current = { first, last, height: box.scrollHeight };
  }, [messages]);

  useLayoutEffect(() => {
    const box = scrollRef.current;
    if (box && atEndRef.current) box.scrollTop = box.scrollHeight;
  }, [cards]);

  // When more is new than fits, reading starts at the line, not at the end: from when the line
  // shows until the user scrolls or writes, whatever loads meanwhile.
  const anchorRef = useRef<{ key: string | null; isReleased: boolean }>({ key: null, isReleased: false });
  useLayoutEffect(() => {
    const box = scrollRef.current;
    const divider = box?.querySelector('[data-new-divider]');
    if (!box || !divider || newPartKey == null) return;
    if (anchorRef.current.key !== newPartKey) anchorRef.current = { key: newPartKey, isReleased: false };
    const last = messages[messages.length - 1];
    if (last && last.id == null) anchorRef.current.isReleased = true; // a message of this look
    if (anchorRef.current.isReleased) return;
    box.scrollTop = box.scrollHeight;
    const above = divider.getBoundingClientRect().top - box.getBoundingClientRect().top;
    if (above < 0) box.scrollTop += above - 12;
    atEndRef.current = above >= 0;
  }, [cards, messages, newPartKey]);

  useEffect(() => {
    const box = scrollRef.current;
    if (!box || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      if (atEndRef.current) box.scrollTop = box.scrollHeight;
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, []);

  /** Only the user's own scrolling leaves the end; growing content does not. */
  const onUserScroll = () => {
    const box = scrollRef.current;
    if (box) atEndRef.current = box.scrollHeight - box.scrollTop - box.clientHeight <= END_TOLERANCE;
  };
  /** A scroll of the user's own hand also ends the hold on the new part's line. */
  const onHandScroll = () => {
    anchorRef.current.isReleased = true;
    onUserScroll();
  };
  // Earlier messages come when the user pulls further up at the top, not on arriving there:
  // what stands at the top (the finished work) can be read first.
  const onWheel = (event: React.WheelEvent) => {
    onHandScroll();
    if (event.deltaY < 0 && scrollRef.current?.scrollTop === 0) onReachTop();
  };
  const touchRef = useRef<number | null>(null);
  const onTouchStart = (event: React.TouchEvent) => {
    touchRef.current = scrollRef.current?.scrollTop === 0 ? event.touches[0].clientY : null;
  };
  const onTouchMove = (event: React.TouchEvent) => {
    onHandScroll();
    if (touchRef.current == null || event.touches[0].clientY - touchRef.current < PULL_DISTANCE) return;
    touchRef.current = null; // once per pull
    if (scrollRef.current?.scrollTop === 0) onReachTop();
  };
  return { ref: scrollRef, onWheel, onTouchStart, onTouchMove, onKeyUp: onHandScroll, onScrollEnd: onUserScroll };
};

/** This look at the main chat (`lib/chatVisit.ts`); null in any other chat, and before it began. */
const useChatVisit = (main: ConversationSummary | undefined): ChatVisit | null => {
  const [mainId, seenAt] = [main?.id, main?.seen_at];
  const seenAtRef = useRef(seenAt);
  useEffect(() => {
    seenAtRef.current = seenAt;
  });
  useEffect(() => {
    if (mainId == null) return;
    chatVisit.begin(mainId, seenAtRef.current);
    return () => chatVisit.end(mainId);
  }, [mainId]);
  const visit = useSyncExternalStore(chatVisit.subscribe, chatVisit.get);
  return visit?.chatId === mainId ? visit : null;
};

const EmptyChat: React.FC<{ isThread: boolean }> = ({ isThread: thread }) => (
  <div className="h-full flex flex-col items-center justify-center text-center space-y-4 opacity-50">
    <Sparkles size={48} className="text-gray-300" />
    <p className="text-sm max-w-xs font-medium">
      {thread
        ? 'A thread for one subject. Write what it is about; the main chat keeps an eye on it.'
        : 'Everything between you and Janus happens here. Ask anything, or give it something to do; bigger things get a thread of their own.'}
    </p>
  </div>
);

/**
 * What the chat shows of its loaded messages (`chatWindow.ts`), and the way further up: first the
 * loaded messages a step at a time, then the next page from the server.
 */
const useShortOpening = (
  conversation: ConversationSummary | undefined,
  threads: Map<number, PlacedThread[]>,
  visit: ChatVisit | null
) => {
  const { messages, hasEarlier, loadEarlier } = useChatSession();
  const [isLoadingEarlier, setIsLoadingEarlier] = useState(false);
  // Messages shown beyond the short opening, for the chat they were asked for in.
  const [earlier, setEarlier] = useState({ chatId: conversation?.id, extra: 0 });
  const extra = earlier.chatId === conversation?.id ? earlier.extra : 0;
  const isMain = conversation?.is_main === true;
  const shown = useMemo(() => transcriptWindow(messages, threads, visit, { isMain, extra }), [extra, isMain, messages, threads, visit]);
  const shownMessages = useMemo(() => messages.slice(shown.hidden), [messages, shown.hidden]);
  const canShowEarlier = shown.hidden > 0 || hasEarlier;

  const showEarlier = async () => {
    if (isLoadingEarlier || !canShowEarlier) return;
    // Past what is loaded, the next page comes from the server and is shown whole.
    const isPastLoaded = shown.hidden <= EARLIER_STEP && hasEarlier;
    setEarlier({ chatId: conversation?.id, extra: extra + (isPastLoaded ? shown.hidden + MAX_PAGE : EARLIER_STEP) });
    if (!isPastLoaded) return;
    setIsLoadingEarlier(true);
    await loadEarlier();
    setIsLoadingEarlier(false);
  };
  return { shown, shownMessages, canShowEarlier, isLoadingEarlier, showEarlier };
};

interface ThreadRowProps {
  kind: 'card' | 'report' | 'line';
  thread: ConversationSummary;
  /** Its line of finished work, while that has not faded. */
  episode?: Episode;
  isOpen: boolean;
  onOpen: () => void;
}

/** A thread in the main chat: its card, what it reported, or the one line that is left of a done one. */
const ThreadRow: React.FC<ThreadRowProps> = ({ kind, thread, episode, isOpen, onOpen }) => {
  const title = conversationTitle(thread);
  if (kind === 'line') return <ThreadLine thread={thread} episode={episode} onOpen={onOpen} />;
  return kind === 'report' && thread.report ? (
    <JanusPost thread={thread} report={thread.report} title={title} isOpen={isOpen} onOpen={onOpen} />
  ) : (
    <div className="ml-[2.625rem] max-w-xl">
      <ThreadCard thread={thread} title={title} isOpen={isOpen} onOpen={onOpen} />
      <ThreadCloseQuestion thread={thread} showTask className="mt-2" />
    </div>
  );
};

/**
 * The scrolling part of a chat: its messages, and in the main chat its threads and what they report.
 * The main chat opens short (`chatWindow.ts`): finished work as lines above, a few messages, and a
 * line where the new part begins. Earlier messages come back on scrolling up.
 */
export const ChatTranscript: React.FC<ChatTranscriptProps> = ({
  label,
  conversation,
  conversations,
  onContinueInThread,
}) => {
  const { messages, isChatting, isRestoring, hasEarlier } = useChatSession();
  const { openConversation, paneThreadId } = useChatNavigation();
  const isMain = conversation?.is_main === true;
  const visit = useChatVisit(isMain ? conversation : undefined);
  const episodes = useEpisodes(isMain);
  const threads = useMemo(
    () => (isMain ? placeThreads(messages, conversations.filter(isThread), hasEarlier) : new Map<number, PlacedThread[]>()),
    [conversations, hasEarlier, isMain, messages]
  );
  const known = useHandovers(isMain);
  const handovers = useMemo(() => placeHandovers(messages, known), [known, messages]);
  const { shown, shownMessages, canShowEarlier, isLoadingEarlier, showEarlier } = useShortOpening(conversation, threads, visit);
  const cards = useMemo(() => [threads, handovers, episodes], [episodes, handovers, threads]);
  const scroll = useTranscriptScroll(shownMessages, cards, visit ? String(visit.until) : null, () => void showEarlier());
  const lines = isMain ? linesAbove(episodes, shown, hasEarlier) : [];
  const questions = isMain ? questionsAbove(conversations.filter(isThread), shown) : [];
  const isEmpty = messages.length === 0 && !isRestoring && threads.size === 0 && lines.length === 0;

  return (
    <div
      {...scroll}
      role="region"
      aria-label={label}
      tabIndex={0}
      className="min-h-0 flex-grow space-y-3 overflow-y-auto p-4"
    >
      <JanusStartedNote conversation={conversation} />
      {canShowEarlier && (
        <div className="flex justify-center">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            isLoading={isLoadingEarlier}
            onClick={() => void showEarlier()}
            icon={<History size={14} />}
          >
            Show earlier messages
          </Button>
        </div>
      )}
      <FinishedWork episodes={lines} questions={questions} threads={conversations} onOpenThread={openConversation} />
      {isEmpty && <EmptyChat isThread={conversation != null && isThread(conversation)} />}
      {shown.rows.map((row) => {
        if (row.kind === 'divider') return <NewDivider key="new" count={row.count} since={sinceLabel(row.since, visit?.until ?? row.since)} />;
        if (row.kind === 'message') {
          const { index, message } = row;
          return (
            <ChatMessageRow
              key={`message-${index}`}
              message={message}
              isActive={message.role === 'assistant' && isChatting && index === messages.length - 1}
              onContinueInThread={isMain ? onContinueInThread : undefined}
              handovers={handovers.has(index) && <MessageHandovers handovers={handovers.get(index) ?? []} conversations={conversations} />}
            />
          );
        }
        return (
          <ThreadRow
            key={`${row.kind}-${row.thread.id}`}
            kind={row.kind}
            thread={row.thread}
            episode={episodes.find((item) => item.thread_id === row.thread.id)}
            isOpen={row.thread.id === paneThreadId}
            onOpen={() => openConversation(row.thread)}
          />
        );
      })}
      <ParkedApprovals />
    </div>
  );
};
