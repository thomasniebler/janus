import { useCallback } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';

import { conversationApi } from '../../api';
import { useChatNavigation } from '../../contexts/chatNavigation';
import type { ChatMessage } from '../../contexts/chatSession';
import type { ChatAttachment } from '../../lib/chatAttachments';
import { errorDetail } from '../../lib/errorDetail';
import { questionApi } from '../../lib/questionApi';
import { parseServerDate } from '../../lib/serverTime';
import { threadApi } from '../../lib/threadApi';
import type { MailUIBlock, RepliesUIBlock, UIBlockRow } from '../../lib/uiBlocks';
import type { ConversationSummary, ToolCallRecord } from '../../types';
import { conversationsQueryKey, isJanusStarted } from './janusConversations';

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

/** The thread a tool call started; null for any other call, and for one that was refused. */
export const startedThreadId = (call: ToolCallRecord): number | null => {
  if (call.tool_name !== START_THREAD_TOOL || call.phase !== 'end' || !call.result_preview) return null;
  try {
    const id = (JSON.parse(call.result_preview) as { thread_id?: unknown }).thread_id;
    return typeof id === 'number' ? id : null;
  } catch {
    return null;
  }
};

const time = (value: string | undefined) => parseServerDate(value)?.getTime() ?? null;

/** The last message shown at `moment`; -1 when that was before all of them. */
const indexAt = (messages: ChatMessage[], moment: number): number => {
  const next = messages.findIndex((message) => (time(message.createdAt) ?? Infinity) > moment);
  return (next === -1 ? messages.length : next) - 1;
};

/** A thread in the main chat: its card where it started, or what it reported as a message. */
export interface PlacedThread {
  kind: 'card' | 'report';
  thread: ConversationSummary;
}

/**
 * Where the main chat shows its threads, by message index. A card stands under the reply that
 * started the thread, or, for one the user started, after what was said by then. What a thread
 * reported stands where it was said, like any other message; a thread Janus opened by itself has
 * only that. Index -1 is before the first message; while earlier messages are on the server
 * (`hasEarlier`), what belongs before the loaded ones is left out (the list has it).
 */
export const placeThreads = (
  messages: ChatMessage[],
  threads: ConversationSummary[],
  hasEarlier = false
): Map<number, PlacedThread[]> => {
  const places = new Map<number, PlacedThread[]>();
  const add = (index: number, item: PlacedThread) => places.set(index, [...(places.get(index) ?? []), item]);
  const byId = new Map(threads.map((thread) => [thread.id, thread]));
  messages.forEach((message, index) => {
    for (const call of message.toolCalls ?? []) {
      const thread = byId.get(startedThreadId(call) ?? 0);
      if (thread?.brief) add(index, { kind: 'card', thread });
    }
  });
  const timed = threads.flatMap((thread) => {
    const items: Array<PlacedThread & { moment: number }> = [];
    // One with a brief is placed above, or with an older message.
    if (!thread.brief && !isJanusStarted(thread)) items.push({ kind: 'card', thread, moment: time(thread.created_at) ?? 0 });
    if (thread.report) items.push({ kind: 'report', thread, moment: time(thread.report.created_at) ?? 0 });
    return items;
  });
  for (const { moment, ...item } of timed.sort((a, b) => a.moment - b.moment || a.thread.id - b.thread.id)) {
    const index = indexAt(messages, moment);
    if (index >= 0 || !hasEarlier) add(index, item);
  }
  return places;
};

/** What the user moves into a thread of its own. */
export interface ThreadStart {
  text: string;
  attachments?: ChatAttachment[];
}

/** Starts a thread, empty or with a message of the user for Janus to answer, and opens it. */
export const useStartThread = () => {
  const queryClient = useQueryClient();
  const { openConversation } = useChatNavigation();
  return useMutation({
    mutationFn: async (start?: ThreadStart) =>
      (await conversationApi.startThread(start?.text, start?.attachments?.map((file) => file.id))).data,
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
    mutationFn: ({ id, done }: { id: number; done: boolean }) => threadApi.setDone(id, done),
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

/** Shows a settled block of a thread's report, wherever the report is. */
const useSettledReport = (threadId: number) => {
  const queryClient = useQueryClient();
  return useCallback(
    (settled: UIBlockRow) =>
      queryClient.setQueryData<ConversationSummary[]>(conversationsQueryKey, (list) =>
        list?.map((thread) =>
          thread.id === threadId && thread.report
            ? {
                ...thread,
                report: {
                  ...thread.report,
                  ui_blocks: thread.report.ui_blocks.map((row) => (row.block_id === settled.block_id ? settled : row)),
                },
              }
            : thread
        )
      ),
    [queryClient, threadId]
  );
};

/** Answers or skips a thread's question from the main chat; Janus goes on in the thread at once. */
export const useAnswerReport = (threadId: number) => {
  const queryClient = useQueryClient();
  const showSettled = useSettledReport(threadId);
  return useCallback(
    async (block: RepliesUIBlock, option: number | null): Promise<boolean> => {
      try {
        showSettled((await questionApi.answer(threadId, block.id, option, { send: true })).data);
        return true;
      } catch {
        return false;
      } finally {
        void queryClient.invalidateQueries({ queryKey: conversationsQueryKey });
      }
    },
    [queryClient, showSettled, threadId]
  );
};

/** Sends or skips the reply on a mail card of a thread's report; resolves to what went wrong, or null. */
export const useAnswerReportMail = (threadId: number) => {
  const showSettled = useSettledReport(threadId);
  return useCallback(
    async (block: MailUIBlock, reply: string | null): Promise<string | null> => {
      try {
        showSettled((await questionApi.mail(threadId, block.id, reply)).data);
        return null;
      } catch (error) {
        return errorDetail(error, 'That did not work. Please try again.');
      }
    },
    [showSettled, threadId]
  );
};

/** Clears a thread's *new* marker: its report was seen in the main chat. */
export const useMarkThreadRead = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => questionApi.read(id),
    onSuccess: (_, id) =>
      queryClient.setQueryData<ConversationSummary[]>(conversationsQueryKey, (list) =>
        list?.map((thread) => (thread.id === id ? { ...thread, unread: false } : thread))
      ),
  });
};
