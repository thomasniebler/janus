import { useQuery } from '@tanstack/react-query';
import { conversationApi } from '../../api';
import type { ConversationSummary } from '../../types';

/**
 * The signed-in user's conversation list, shared by the chat history and the
 * navigation's Chat badge (JAN-319). `/ws/changes` refreshes it the moment a
 * trigger run starts a conversation (the `conversations` domain).
 */
export const conversationsQueryKey = ['conversations'] as const;

export const useConversations = () =>
  useQuery<ConversationSummary[]>({
    queryKey: conversationsQueryKey,
    queryFn: async () => (await conversationApi.list()).data,
  });

/** A thread Janus opened by itself: a run's question, the day's notes, a remote agent's late answer. */
export const isJanusStarted = (conversation: ConversationSummary): boolean => conversation.origin === 'janus';

/** Threads with something new from Janus: one it opened by itself, or a reply nobody has seen. */
export const countNewJanusConversations = (conversations: readonly ConversationSummary[]): number =>
  conversations.filter((conversation) => (isJanusStarted(conversation) || conversation.parent_id != null) && conversation.unread).length;

/** How many threads have something new from Janus; 0 while loading or on error. */
export const useNewJanusConversationCount = (): number => countNewJanusConversations(useConversations().data ?? []);

/** Spoken label for the Chat navigation badge. */
export const newConversationsBadgeLabel = (count: number): string =>
  `${count} new message${count === 1 ? '' : 's'} from Janus`;
