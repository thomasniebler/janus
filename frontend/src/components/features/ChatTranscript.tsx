import React, { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { History, Sparkles } from 'lucide-react';

import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import type { ConversationSummary } from '../../types';
import { Button } from '../ui/Button';
import { ChatMessageRow } from './ChatMessageRow';
import { JanusStartedNote } from './JanusConversationMarkers';
import { ThreadCard } from './ThreadCard';
import { isThread, placeThreadCards } from './chatThreads';
import { conversationTitle } from './conversationTitle';

interface ChatTranscriptProps {
  /** Its name for assistive technology. */
  label: string;
  conversation?: ConversationSummary;
  /** All of the user's conversations; the main chat shows its threads as cards. */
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
        : 'Ask Janus anything about your schedule, tasks, or for advice on how to start your day.'}
    </p>
  </div>
);

/** The scrolling part of a chat: its messages, and in the main chat the cards of its threads. */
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
  const cards = useMemo(
    () => (isMain ? placeThreadCards(messages, conversations.filter(isThread)) : new Map<number, ConversationSummary[]>()),
    [conversations, isMain, messages]
  );
  const scroll = useTranscriptScroll(messages, cards);

  const cardsAt = (index: number) => {
    const threads = cards.get(index);
    return threads ? (
      <div className="ml-10 max-w-xl space-y-2">
        {threads.map((thread) => (
          <ThreadCard
            key={thread.id}
            thread={thread}
            title={conversationTitle(thread)}
            isOpen={thread.id === paneThreadId}
            onOpen={() => openConversation(thread)}
          />
        ))}
      </div>
    ) : null;
  };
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
      {messages.length === 0 && !isRestoring && cards.size === 0 && (
        <EmptyChat isThread={conversation != null && isThread(conversation)} />
      )}
      {cardsAt(-1)}
      {messages.map((message, index) => (
        <Fragment key={index}>
          <ChatMessageRow
            message={message}
            isActive={message.role === 'assistant' && isChatting && index === messages.length - 1}
            onContinueInThread={isMain ? onContinueInThread : undefined}
          />
          {cardsAt(index)}
        </Fragment>
      ))}
    </div>
  );
};
