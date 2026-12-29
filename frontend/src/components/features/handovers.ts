import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import type { ChatMessage } from '../../contexts/chatSession';
import { handoverApi, type Handover, type MoveTarget } from '../../lib/handoverApi';
import type { ToolCallRecord } from '../../types';
import { PLAN_QUERY_KEYS } from './day/dayQueries';
import { conversationsQueryKey } from './janusConversations';

/** Below the conversation list's key, so whatever refreshes the list refreshes these too. */
export const handoversQueryKey = [...conversationsQueryKey, 'handovers'] as const;

const SEND_TO_THREAD_TOOL = 'send_to_thread';
const NONE: Handover[] = [];

/** The handover a tool call made; null for any other call, and for one that was refused. */
export const handoverIdOf = (call: ToolCallRecord): number | null => {
  if (call.tool_name !== SEND_TO_THREAD_TOOL || call.phase !== 'end' || !call.result_preview) return null;
  try {
    const id = (JSON.parse(call.result_preview) as { handover_id?: unknown }).handover_id;
    return typeof id === 'number' ? id : null;
  } catch {
    return null;
  }
};

/** What Janus passed on to threads, by the index of the user's message it was part of. */
export const placeHandovers = (messages: ChatMessage[], handovers: Handover[]): Map<number, Handover[]> => {
  const places = new Map<number, Handover[]>();
  const byId = new Map(handovers.map((handover) => [handover.id, handover]));
  let asked = -1;
  messages.forEach((message, index) => {
    if (message.role === 'user') asked = index;
    const passedOn = (message.toolCalls ?? []).flatMap((call) => byId.get(handoverIdOf(call) ?? 0) ?? []);
    if (asked >= 0 && passedOn.length > 0) places.set(asked, [...(places.get(asked) ?? []), ...passedOn]);
  });
  return places;
};

/** The user's handovers; asked for only where they are shown. */
export const useHandovers = (isWanted: boolean): Handover[] =>
  useQuery({
    queryKey: handoversQueryKey,
    queryFn: async () => (await handoverApi.list()).data,
    enabled: isWanted,
  }).data ?? NONE;

/** Moves words elsewhere; `onTakenBack` gets those that belong in the main chat after all. */
export const useMoveHandover = (onTakenBack: (text: string) => void) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ handover, target }: { handover: Handover; target: MoveTarget }) => handoverApi.move(handover.id, target),
    onSuccess: (_, { handover, target }) => {
      if (target === 'mainChat') onTakenBack(handover.text);
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: conversationsQueryKey }),
  });
};

/** Answers "the task is ticked off, stop its thread?". */
export const useAnswerClose = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ threadId, close }: { threadId: number; close: boolean }) => handoverApi.answerClose(threadId, close),
    onSettled: () =>
      Promise.all([conversationsQueryKey, ...PLAN_QUERY_KEYS].map((queryKey) => queryClient.invalidateQueries({ queryKey }))),
  });
};
