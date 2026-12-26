import { createContext, useContext } from 'react';

import type { ConversationSummary } from '../types';
import { useChatSession } from './chatSession';

export interface ChatNavigation {
  /** Opens a chat where it belongs: a thread beside the main chat on a wide page, anything else in the tab's view. */
  openConversation: (conversation: Pick<ConversationSummary, 'id' | 'parent_id'>) => void;
  /** The thread shown beside the main chat, if any. */
  paneThreadId: number | null;
}

/** Provided by the Chat page; without it every chat opens in the nearest session. */
export const ChatNavigationContext = createContext<ChatNavigation | null>(null);

export const useChatNavigation = (): ChatNavigation => {
  const { selectConversation } = useChatSession();
  const provided = useContext(ChatNavigationContext);
  return provided ?? { openConversation: ({ id }) => void selectConversation(id), paneThreadId: null };
};
