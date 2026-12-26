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

/** Loads the messages before the ones shown, a page at a time. */
export const useEarlierMessages = ({ conversationId, messages, retainedRef, setMessages, onError }: EarlierOptions) => {
  // The id of a conversation's very first message, once it was reached.
  const [oldestId, setOldestId] = useState<number | null>(null);
  // A message shown live has no id yet; without one there is nothing to page from.
  const firstId = messages[0]?.id ?? null;
  const hasEarlier =
    conversationId != null && firstId != null && firstId !== oldestId && messages.length >= MAX_RETAINED_MESSAGES;

  const loadEarlier = useCallback(async () => {
    if (conversationId == null || firstId == null) return;
    try {
      const page = (await conversationApi.earlier(conversationId, firstId)).data;
      const earlier = toChatMessages(page.messages);
      if (!page.has_earlier) setOldestId(earlier[0]?.id ?? firstId);
      setMessages((previous) => {
        if (previous[0]?.id !== firstId) return previous; // another conversation, or loaded already
        retainedRef.current = previous.length + earlier.length;
        return [...earlier, ...previous];
      });
    } catch {
      onError('Failed to load earlier messages.');
    }
  }, [conversationId, firstId, onError, retainedRef, setMessages]);

  return useMemo(() => ({ hasEarlier, loadEarlier }), [hasEarlier, loadEarlier]);
};
