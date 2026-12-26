import { useCallback, useEffect, useMemo, useState } from 'react';

import { useConversations } from '../components/features/janusConversations';
import type { ChatNavigation } from '../contexts/chatNavigation';
import { threadPaneStorageKey, useChatSession } from '../contexts/chatSession';
import { readStoredConversationId, writeStoredConversationId } from '../contexts/chatStorage';

/**
 * Where the Chat page opens a conversation. With `hasRoom`, a thread opens beside the main chat;
 * without, and for every other chat, it takes the tab's chat view. The open thread survives a
 * reload, moves into the tab's view when the window gets narrow, and closes when it is deleted.
 */
export const useThreadPane = (hasRoom: boolean) => {
  const { userId, activeConversationId, isRestoring, selectConversation } = useChatSession();
  const { data: conversations } = useConversations();
  const storageKey = threadPaneStorageKey(userId);
  const [threadId, setThreadId] = useState(() => readStoredConversationId(storageKey));
  const mainId = conversations?.find((conversation) => conversation.is_main)?.id ?? null;

  const close = useCallback(() => setThreadId(null), []);

  const openConversation = useCallback<ChatNavigation['openConversation']>(
    ({ id, parent_id: parentId }) => {
      if (!hasRoom || parentId == null) {
        // The main chat keeps the thread beside it; any other chat takes the page.
        if (id !== parentId && id !== mainId) setThreadId(null);
        void selectConversation(id);
        return;
      }
      setThreadId(id);
      if (activeConversationId !== parentId) void selectConversation(parentId);
    },
    [activeConversationId, hasRoom, mainId, selectConversation]
  );

  const isGone = threadId != null && conversations != null && !conversations.some((item) => item.id === threadId);
  useEffect(() => writeStoredConversationId(storageKey, isGone ? null : threadId), [isGone, storageKey, threadId]);
  const paneThreadId = hasRoom && !isGone && activeConversationId === mainId ? threadId : null;

  useEffect(() => {
    if (threadId == null || isRestoring || isGone || hasRoom) return;
    void selectConversation(threadId).then(() => setThreadId(null));
  }, [hasRoom, isGone, isRestoring, selectConversation, threadId]);

  const navigation = useMemo<ChatNavigation>(() => ({ openConversation, paneThreadId }), [openConversation, paneThreadId]);
  return { navigation, close };
};
