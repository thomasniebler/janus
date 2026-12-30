import { useCallback, useRef, type RefObject } from 'react';

import { userMessage } from './chatFrames';
import { parseUserMessage, USER_MESSAGE_PREFIX, type ResumeState } from './chatResume';
import type { ChatMessage, QueuedMessage, SendOptions } from './chatSession';

interface HandoverOptions {
  queueRef: RefObject<QueuedMessage[]>;
  update: (change: (queue: QueuedMessage[]) => QueuedMessage[]) => void;
  usableSocket: () => WebSocket | null;
  post: (socket: WebSocket, text: string, options?: SendOptions & { id?: string }) => void;
  appendMessages: (updater: (previous: ChatMessage[]) => ChatMessage[]) => void;
  markAwaitingReply: () => void;
}

/**
 * Hands the queue of a chat over when the user leaves it, and takes it back when they return:
 * chats are independent, so a message typed in one never waits for, or runs in, another.
 */
export const useQueueHandover = ({
  queueRef,
  update,
  usableSocket,
  post,
  appendMessages,
  markAwaitingReply,
}: HandoverOptions) => {
  // Messages of a chat that was left before its socket could take them, by conversation.
  const parkedRef = useRef(new Map<number, QueuedMessage[]>());

  /** Applies a `__USER_MESSAGE__` frame: a message this socket did not send is answered next; returns whether it was one. */
  const applyUserMessage = useCallback(
    (frame: string): boolean => {
      if (!frame.startsWith(USER_MESSAGE_PREFIX)) return false;
      const message = parseUserMessage(frame);
      if (!message) return true;
      update((queue) => queue.filter((item) => item.id !== message.id));
      markAwaitingReply();
      appendMessages((previous) => [...previous, userMessage(message.text, message.attachments)]);
      return true;
    },
    [appendMessages, markAwaitingReply, update]
  );

  /**
   * Takes over what the server holds after a socket (re)opened. A message sent into a reply
   * on the lost socket is the server's when a reply still runs or it is in the transcript
   * already; otherwise it never arrived and waits again.
   */
  const applyResume = useCallback(
    (state: ResumeState, transcript: ChatMessage[]) =>
      update((queue) => {
        const said = new Set(transcript.filter((message) => message.role === 'user').map((message) => message.content));
        const onServer = new Set(state.queued.map((item) => item.id));
        const kept = queue
          .filter((item) => !onServer.has(item.id))
          .filter((item) => item.status === 'queued' || !(state.running || said.has(item.text)))
          .map((item): QueuedMessage => ({ ...item, status: 'queued' }));
        return [...state.queued.map(({ id, text, attachments }): QueuedMessage => ({ id, text, status: 'sent', fileCount: attachments })), ...kept];
      }),
    [update]
  );

  /** The user leaves the chat: what still waits runs there without them. */
  const leaveChat = useCallback(
    (conversationId: number | null) => {
      const waiting = queueRef.current.filter((item) => item.status === 'queued');
      const socket = usableSocket();
      if (socket) waiting.forEach((item) => post(socket, item.text, { inputMode: item.inputMode, attachments: item.attachments, id: item.id }));
      else if (conversationId != null && waiting.length > 0) parkedRef.current.set(conversationId, waiting);
      update(() => []);
    },
    [post, queueRef, update, usableSocket]
  );

  /** The user opens a chat: messages parked for it wait for its socket again. */
  const enterChat = useCallback(
    (conversationId: number) => {
      const parked = parkedRef.current.get(conversationId) ?? [];
      parkedRef.current.delete(conversationId);
      update(() => parked);
    },
    [update]
  );

  return { applyUserMessage, applyResume, leaveChat, enterChat };
};
