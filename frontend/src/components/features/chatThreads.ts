import { useMutation, useQueryClient } from '@tanstack/react-query';

import { conversationApi } from '../../api';
import { useChatNavigation } from '../../contexts/chatNavigation';
import type { ChatMessage } from '../../contexts/chatSession';
import { parseServerDate } from '../../lib/serverTime';
import type { ConversationSummary } from '../../types';
import { conversationsQueryKey } from './janusConversations';

export const isThread = (conversation: ConversationSummary): boolean => conversation.parent_id != null;

export const isDone = (conversation: ConversationSummary): boolean => conversation.done_at != null;

/** What a thread's card, header and list entry say about it. */
export const threadStateLabel = (thread: ConversationSummary): string => {
  switch (thread.state) {
    case 'running':
      return 'Working…';
    case 'waiting':
      return 'Waiting to start';
    case 'approval':
      return 'Needs your approval';
    case 'interrupted':
      return 'Interrupted';
    case 'done':
      return 'Done';
    case 'empty':
      return 'No messages yet';
    default:
      return thread.unread ? 'New reply' : 'Answered';
  }
};

const START_THREAD_TOOL = 'start_thread';

/** The ids of the threads an assistant message started, from its tool calls' results. */
const startedThreadIds = (message: ChatMessage): number[] =>
  (message.toolCalls ?? []).flatMap((call) => {
    if (call.tool_name !== START_THREAD_TOOL || call.phase !== 'end' || !call.result_preview) return [];
    try {
      const id = (JSON.parse(call.result_preview) as { thread_id?: unknown }).thread_id;
      return typeof id === 'number' ? [id] : [];
    } catch {
      return [];
    }
  });

const time = (value: string | undefined) => parseServerDate(value)?.getTime() ?? null;

/** The last message shown when `thread` was started; -1 when that was before all of them. */
const indexAt = (messages: ChatMessage[], thread: ConversationSummary): number => {
  const started = time(thread.created_at) ?? 0;
  const next = messages.findIndex((message) => (time(message.createdAt) ?? Infinity) > started);
  return (next === -1 ? messages.length : next) - 1;
};

/**
 * Where the main chat shows its threads' cards, by message index: under the reply that started a
 * thread, or, for one the user started, after what was said by then. Index -1 stands for a chat
 * without messages; a thread older than every loaded message has no card (the list has it).
 */
export const placeThreadCards = (
  messages: ChatMessage[],
  threads: ConversationSummary[]
): Map<number, ConversationSummary[]> => {
  const cards = new Map<number, ConversationSummary[]>();
  const add = (index: number, thread: ConversationSummary) => cards.set(index, [...(cards.get(index) ?? []), thread]);
  const byId = new Map(threads.map((thread) => [thread.id, thread]));
  messages.forEach((message, index) => {
    for (const id of startedThreadIds(message)) {
      const thread = byId.get(id);
      if (thread?.brief) add(index, thread);
    }
  });
  for (const thread of [...threads].sort((a, b) => a.id - b.id)) {
    if (thread.brief) continue; // Janus started it: placed above, or with an older message
    const index = indexAt(messages, thread);
    if (index >= 0 || messages.length === 0) add(index, thread);
  }
  return cards;
};

/** Starts a thread, empty or with the user's `text` for Janus to answer, and opens it. */
export const useStartThread = () => {
  const queryClient = useQueryClient();
  const { openConversation } = useChatNavigation();
  return useMutation({
    mutationFn: async (text?: string) => (await conversationApi.startThread(text)).data,
    onSuccess: (thread) => {
      queryClient.setQueryData<ConversationSummary[]>(conversationsQueryKey, (list) =>
        list ? [thread, ...list.filter((item) => item.id !== thread.id)] : list
      );
      void queryClient.invalidateQueries({ queryKey: conversationsQueryKey });
      openConversation(thread);
    },
  });
};

export const useSetThreadDone = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, done }: { id: number; done: boolean }) => conversationApi.setDone(id, done),
    onSettled: () => queryClient.invalidateQueries({ queryKey: conversationsQueryKey }),
  });
};

export const useContinueConversation = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => conversationApi.continue(id),
    onSettled: () => queryClient.invalidateQueries({ queryKey: conversationsQueryKey }),
  });
};
