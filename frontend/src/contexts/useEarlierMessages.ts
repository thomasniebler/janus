import { useCallback, useMemo, useState, type RefObject } from 'react';

import { conversationApi } from '../api';
import { MAX_RETAINED_MESSAGES, toChatMessages } from './chatFrames';
import type { ChatMessage } from './chatSession';

interface EarlierOptions {
  conversationId: number | null;
  messages: ChatMessage[];
  /** How many messages the live transcript keeps; loading older ones raises it. */
  retainedRef: RefObject<number>;
  setMessages: (update: (previous: ChatMessage[]) => ChatMessage[]) => void;
  onError: (message: string) => void;
}

/**
 * `shown` as the server has it, so its messages have ids. The last one stays the same object, or is
 * added when it is a reply still being written: the transcript keeps its place by it.
 */
const withIds = (shown: ChatMessage[], stored: ChatMessage[]): ChatMessage[] => {
  const live = shown[shown.length - 1];
  const last = stored[stored.length - 1];
  if (!live || !last) return stored;
  if (live.role === last.role) return [...stored.slice(0, -1), live];
  return live.role === 'assistant' ? [...stored, live] : stored;
};

/** Loads the messages before the ones shown, a page at a time. */
export const useEarlierMessages = ({ conversationId, messages, retainedRef, setMessages, onError }: EarlierOptions) => {
  // The id of a conversation's very first message, once it was reached.
  const [oldestId, setOldestId] = useState<number | null>(null);
  const first = messages[0];
  const isFirstLoaded = first?.id != null && first.id === oldestId;
  const hasEarlier = conversationId != null && !isFirstLoaded && messages.length >= MAX_RETAINED_MESSAGES;

  const loadEarlier = useCallback(async () => {
    if (conversationId == null || !first) return;
    try {
      // In a long live chat the messages shown arrived without ids; page from their stored copies.
      const stored = first.id == null ? toChatMessages((await conversationApi.get(conversationId)).data.messages) : null;
      const firstId = first.id ?? stored?.[0]?.id;
      if (firstId == null) return;
      const page = (await conversationApi.earlier(conversationId, firstId)).data;
      const earlier = toChatMessages(page.messages);
      if (!page.has_earlier) setOldestId(earlier[0]?.id ?? firstId);
      setMessages((previous) => {
        if (previous[0] !== first) return previous; // another conversation, or it moved on meanwhile
        const next = [...earlier, ...(stored ? withIds(previous, stored) : previous)];
        retainedRef.current = next.length;
        return next;
      });
    } catch {
      onError('Failed to load earlier messages.');
    }
  }, [conversationId, first, onError, retainedRef, setMessages]);

  return useMemo(() => ({ hasEarlier, loadEarlier }), [hasEarlier, loadEarlier]);
};
