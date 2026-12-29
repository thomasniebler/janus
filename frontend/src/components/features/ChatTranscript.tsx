import React, { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { History, Sparkles } from 'lucide-react';

import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import type { ConversationSummary } from '../../types';
import { Button } from '../ui/Button';
import { ChatMessageRow } from './ChatMessageRow';
import { JanusPost } from './JanusPost';
import { JanusStartedNote } from './JanusConversationMarkers';
import { MessageHandovers } from './MessageHandovers';
import { ThreadCard } from './ThreadCard';
import { ThreadCloseQuestion } from './ThreadCloseQuestion';
import { isThread, placeThreads, type PlacedThread } from './chatThreads';
import { conversationTitle } from './conversationTitle';
import { placeHandovers, useHandovers } from './handovers';

interface ChatTranscriptProps {
  /** Its name for assistive technology. */
  label: string;
  conversation?: ConversationSummary;
  /** All of the user's conversations; the main chat shows its threads. */
  conversations: ConversationSummary[];
  onContinueInThread: (text: string) => void;
}

/** How close to the end (in pixels) still counts as reading the newest message. */
const END_TOLERANCE = 24;

/**
 * Keeps the newest message in view, or, when older ones were put in front, what the user was
 * looking at. Cards that change and a panel that gets narrower move nothing the user scrolled up to.
 */
const useTranscriptScroll = (messages: ChatMessage[], cards: unknown) => {
  const scrollRef = useRef<HTMLDivElement>(null);
  const beforeRef = useRef<{ first?: ChatMessage; last?: ChatMessage; height: number }>({ height: 0 });
  const atEndRef = useRef(true);

  useLayoutEffect(() => {
    const box = scrollRef.current;
    if (!box) return;
    const before = beforeRef.current;
    const [first, last] = [messages[0], messages[messages.length - 1]];
    if (before.last && before.last === last && before.first !== first) {
      box.style.scrollBehavior = 'auto';
      box.scrollTop += box.scrollHeight - before.height;
      box.style.scrollBehavior = '';
    } else {
      box.scrollTop = box.scrollHeight;
      atEndRef.current = true;
    }
    beforeRef.current = { first, last, height: box.scrollHeight };
  }, [messages]);

  useLayoutEffect(() => {
    const box = scrollRef.current;
    if (box && atEndRef.current) box.scrollTop = box.scrollHeight;
  }, [cards]);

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
  return { ref: scrollRef, onWheel: onUserScroll, onTouchMove: onUserScroll, onKeyUp: onUserScroll, onScrollEnd: onUserScroll };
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

/** The scrolling part of a chat: its messages, and in the main chat its threads and what they report. */
export const ChatTranscript: React.FC<ChatTranscriptProps> = ({
  label,
  conversation,
  conversations,
  onContinueInThread,
}) => {
  const { messages, isChatting, isRestoring, hasEarlier, loadEarlier } = useChatSession();
  const { openConversation, paneThreadId } = useChatNavigation();
  const [isLoadingEarlier, setIsLoadingEarlier] = useState(false);
  const isMain = conversation?.is_main === true;
  const threads = useMemo(
    () => (isMain ? placeThreads(messages, conversations.filter(isThread), hasEarlier) : new Map<number, PlacedThread[]>()),
    [conversations, hasEarlier, isMain, messages]
  );
  const known = useHandovers(isMain);
  const handovers = useMemo(() => placeHandovers(messages, known), [known, messages]);
  const cards = useMemo(() => [threads, handovers], [handovers, threads]);
  const scroll = useTranscriptScroll(messages, cards);

  const threadsAt = (index: number) =>
    threads.get(index)?.map(({ kind, thread }) => {
      const title = conversationTitle(thread);
      const onOpen = () => openConversation(thread);
      return kind === 'report' && thread.report ? (
        <JanusPost
          key={`report-${thread.id}`}
          thread={thread}
          report={thread.report}
          title={title}
          isOpen={thread.id === paneThreadId}
          onOpen={onOpen}
        />
      ) : (
        <div key={`card-${thread.id}`} className="ml-[2.625rem] max-w-xl">
          <ThreadCard thread={thread} title={title} isOpen={thread.id === paneThreadId} onOpen={onOpen} />
          <ThreadCloseQuestion thread={thread} showTask className="mt-2" />
        </div>
      );
    });
  const showEarlier = async () => {
    setIsLoadingEarlier(true);
    await loadEarlier();
    setIsLoadingEarlier(false);
  };

  return (
    <div
      {...scroll}
      role="region"
      aria-label={label}
      tabIndex={0}
      className="min-h-0 flex-grow space-y-3 overflow-y-auto p-4 scroll-smooth"
    >
      <JanusStartedNote conversation={conversation} />
      {hasEarlier && (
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
      {messages.length === 0 && !isRestoring && threads.size === 0 && (
        <EmptyChat isThread={conversation != null && isThread(conversation)} />
      )}
      {threadsAt(-1)}
      {messages.map((message, index) => (
        <Fragment key={index}>
          <ChatMessageRow
            message={message}
            isActive={message.role === 'assistant' && isChatting && index === messages.length - 1}
            onContinueInThread={isMain ? onContinueInThread : undefined}
            handovers={handovers.has(index) && <MessageHandovers handovers={handovers.get(index) ?? []} conversations={conversations} />}
          />
          {threadsAt(index)}
        </Fragment>
      ))}
    </div>
  );
};
