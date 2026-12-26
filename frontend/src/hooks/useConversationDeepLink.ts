import { useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';

import { useConversations } from '../components/features/janusConversations';
import type { ChatNavigation } from '../contexts/chatNavigation';
import { useChatSession } from '../contexts/chatSession';

/** Query parameter other pages link with to open one conversation (e.g. the Agent Tasks page, JAN-204). */
export const CONVERSATION_PARAM = 'conversation';

/**
 * Opens `?conversation=<id>` once the session has finished restoring the tab's
 * last conversation (so the restore cannot override it) and the list says whether it
 * is a thread, then drops the parameter.
 */
export const useConversationDeepLink = (openConversation: ChatNavigation['openConversation']) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const { isRestoring } = useChatSession();
  const { data: conversations, isPending } = useConversations();
  const requested = Number(searchParams.get(CONVERSATION_PARAM));
  useEffect(() => {
    if (!searchParams.has(CONVERSATION_PARAM) || isRestoring || isPending) return;
    if (Number.isInteger(requested) && requested > 0) {
      openConversation(conversations?.find((item) => item.id === requested) ?? { id: requested });
    }
    const next = new URLSearchParams(searchParams);
    next.delete(CONVERSATION_PARAM);
    setSearchParams(next, { replace: true });
  }, [conversations, isPending, isRestoring, openConversation, requested, searchParams, setSearchParams]);
};
