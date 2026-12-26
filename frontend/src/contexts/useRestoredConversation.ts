import { useEffect, useState, type RefObject } from 'react';

import { conversationApi } from '../api';
import { toChatMessages } from './chatFrames';
import type { ChatMessage } from './chatSession';
import { readStoredConversationId, writeStoredConversationId } from './chatStorage';

/**
 * Restores the tab's active conversation before the first socket opens, so the socket binds
 * to it instead of starting a fresh chat. Returns whether that is still going on.
 */
export const useRestoredConversation = (
  storageKey: string,
  loadSequenceRef: RefObject<number>,
  show: (conversationId: number, messages: ChatMessage[]) => void
): boolean => {
  const [conversationId] = useState(() => readStoredConversationId(storageKey));
  const [isRestoring, setIsRestoring] = useState(conversationId != null);

  useEffect(() => {
    if (conversationId == null) return;
    let cancelled = false;
    const sequence = ++loadSequenceRef.current;
    // The user opened another conversation meanwhile: that one is shown instead.
    const isStale = () => cancelled || loadSequenceRef.current !== sequence;

    conversationApi
      .get(conversationId)
      .then((response) => {
        if (!isStale()) show(conversationId, toChatMessages(response.data.messages));
      })
      .catch(() => {
        // Deleted, another user's, or unreachable: start a fresh chat instead.
        if (!isStale()) writeStoredConversationId(storageKey, null);
      })
      .finally(() => {
        if (!cancelled) setIsRestoring(false);
      });

    return () => {
      cancelled = true;
    };
  }, [conversationId, loadSequenceRef, show, storageKey]);

  return isRestoring;
};
