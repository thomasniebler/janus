import { useEffect, useState, type RefObject } from 'react';

import { conversationApi } from '../api';
import { toChatMessages } from './chatFrames';
import type { ChatMessage } from './chatSession';
import { readStoredConversationId, writeStoredConversationId } from './chatStorage';

interface RestoreOptions {
  storageKey: string;
  /** The one conversation a session beside the tab's shows, instead of the stored one. */
  pinnedId: number | null;
  loadSequenceRef: RefObject<number>;
  show: (conversationId: number, messages: ChatMessage[]) => void;
}

const loadMainChat = async () => {
  const main = (await conversationApi.main()).data;
  return (await conversationApi.get(main.id)).data;
};

/**
 * Opens the tab's stored conversation, or else the main chat, before the first socket opens, so
 * the socket binds to it instead of starting a fresh chat. Returns whether that is still going on.
 */
export const useRestoredConversation = ({ storageKey, pinnedId, loadSequenceRef, show }: RestoreOptions): boolean => {
  const [storedId] = useState(() => pinnedId ?? readStoredConversationId(storageKey));
  const [isRestoring, setIsRestoring] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const sequence = ++loadSequenceRef.current;
    // The user opened another conversation meanwhile: that one is shown instead.
    const isStale = () => cancelled || loadSequenceRef.current !== sequence;

    const restore = async () => {
      if (storedId != null) {
        try {
          return (await conversationApi.get(storedId)).data;
        } catch {
          // Deleted, another user's, or unreachable: open the main chat instead.
          if (pinnedId != null) return null;
          if (!isStale()) writeStoredConversationId(storageKey, null);
        }
      }
      return isStale() ? null : loadMainChat();
    };
    restore()
      .then((detail) => {
        if (detail && !isStale()) show(detail.id, toChatMessages(detail.messages));
      })
      .catch(() => {
        // The backend is unreachable; the socket reports it.
      })
      .finally(() => {
        if (!cancelled) setIsRestoring(false);
      });

    return () => {
      cancelled = true;
    };
  }, [loadSequenceRef, pinnedId, show, storageKey, storedId]);

  return isRestoring;
};
