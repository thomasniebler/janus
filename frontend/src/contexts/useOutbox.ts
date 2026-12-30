import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import type { ChatAttachment } from '../lib/chatAttachments';
import { insertBeforeStreamingReply, parseSteeredFrame, STEERED_PREFIX, userMessage } from './chatFrames';
import { MAX_QUEUED_MESSAGES, type ChatMessage, type QueuedMessage, type SendOptions } from './chatSession';
import { useQueueHandover } from './useQueueHandover';

let sequence = 0;
const newId = () => `q-${Date.now().toString(36)}-${(sequence += 1)}`;

interface OutboxOptions {
  /** The socket messages can go out on right now, if any. */
  usableSocket: () => WebSocket | null;
  /** A reply is running (or a sent message waits for one). */
  isBusy: boolean;
  /** Bumped when a socket becomes usable, so messages queued while connecting are sent. */
  socketOpenCount: number;
  /** The current page's snapshot, sent with every message (JAN-250). */
  pageContext: () => unknown;
  appendMessages: (updater: (previous: ChatMessage[]) => ChatMessage[]) => void;
  setDraft: (update: (current: string) => string) => void;
  /** Puts the files of a queued message back into the composer. */
  restoreFiles: (files: ChatAttachment[]) => void;
  /** A message was sent, or runs as the next turn: the session is busy until its reply ends. */
  markAwaitingReply: () => void;
  markStopping: () => void;
}

/**
 * Everything the user sends over the chat socket: messages, Stop, and the queue.
 *
 * A message typed while Janus works on a reply (or while the socket still opens) waits
 * in the queue and is sent in order once the reply ended, so typing never has to wait.
 * Until then the user can edit or remove it, or send it into the running reply
 * (`steer`), where the agent reads it at its next step. Leaving the chat hands what
 * still waits to the server, which runs it there.
 */
export const useOutbox = ({
  usableSocket,
  isBusy,
  socketOpenCount,
  pageContext,
  appendMessages,
  setDraft,
  restoreFiles,
  markAwaitingReply,
  markStopping,
}: OutboxOptions) => {
  const [queuedMessages, setQueuedMessages] = useState<QueuedMessage[]>([]);
  // The source of truth, updated synchronously, so two sends in one tick keep their order.
  const queueRef = useRef<QueuedMessage[]>([]);
  const update = useCallback((change: (queue: QueuedMessage[]) => QueuedMessage[]) => {
    const next = change(queueRef.current);
    if (next === queueRef.current) return;
    queueRef.current = next;
    setQueuedMessages(next);
  }, []);

  const post = useCallback(
    (socket: WebSocket, text: string, options?: SendOptions & { id?: string }) => {
      const inputMode = options?.inputMode === 'voice' ? { input_mode: 'voice' } : {};
      const id = options?.id ? { id: options.id } : {};
      const attachments = options?.attachments?.length ? { attachments: options.attachments.map((file) => file.id) } : {};
      socket.send(JSON.stringify({ type: 'message', ...id, text, page_context: pageContext(), ...inputMode, ...attachments }));
    },
    [pageContext]
  );

  /** Sends one message now; false without a usable socket. */
  const transmit = useCallback(
    (text: string, options?: SendOptions) => {
      const socket = usableSocket();
      if (!socket) return false;
      appendMessages((prev) => [...prev, userMessage(text, options?.attachments)]);
      markAwaitingReply();
      post(socket, text, options);
      return true;
    },
    [appendMessages, markAwaitingReply, post, usableSocket]
  );

  const sendText = useCallback(
    (raw: string, options?: SendOptions) => {
      const text = raw.trim();
      if (!text && !options?.attachments?.length) return false;
      if (!isBusy && queueRef.current.length === 0 && transmit(text, options)) return true;
      if (queueRef.current.length >= MAX_QUEUED_MESSAGES) return false;
      update((queue) => [...queue, { ...options, id: newId(), text, status: 'queued' }]);
      return true;
    },
    [isBusy, transmit, update]
  );

  const stopReply = useCallback(() => {
    const socket = usableSocket();
    if (!isBusy || !socket) return false;
    socket.send(JSON.stringify({ type: 'stop' }));
    markStopping();
    return true;
  }, [isBusy, markStopping, usableSocket]);

  const isWaitingOnServer = queuedMessages.some((item) => item.status !== 'queued');
  // Send the next queued message once the reply before it ended and nothing the server
  // already has is still on its way to becoming the next turn.
  useEffect(() => {
    if (isBusy || isWaitingOnServer) return;
    const next = queuedMessages[0];
    if (!next || next.status !== 'queued') return;
    if (transmit(next.text, { inputMode: next.inputMode, attachments: next.attachments })) update((queue) => queue.filter((item) => item.id !== next.id));
  }, [isWaitingOnServer, isBusy, queuedMessages, socketOpenCount, transmit, update]);

  const removeQueuedMessage = useCallback(
    (id: string) => update((queue) => queue.filter((item) => item.id !== id || item.status !== 'queued')),
    [update]
  );

  const editQueuedMessage = useCallback(
    (id: string) => {
      const item = queueRef.current.find((queued) => queued.id === id && queued.status === 'queued');
      if (!item) return;
      update((queue) => queue.filter((queued) => queued.id !== id));
      setDraft((current) => (current.trim() ? `${item.text}\n${current}` : item.text));
      if (item.attachments) restoreFiles(item.attachments);
    },
    [restoreFiles, setDraft, update]
  );

  const sendQueuedNow = useCallback(
    (id: string) => {
      const item = queueRef.current.find((queued) => queued.id === id && queued.status === 'queued');
      const socket = usableSocket();
      if (!item || !socket) return false;
      if (!isBusy) {
        // Nothing running to add it to: it simply goes first.
        if (!transmit(item.text, { inputMode: item.inputMode, attachments: item.attachments })) return false;
        update((queue) => queue.filter((queued) => queued.id !== id));
        return true;
      }
      if (item.attachments) return false; // a running reply takes text only
      socket.send(JSON.stringify({ type: 'steer', id: item.id, text: item.text }));
      update((queue) => queue.map((queued) => (queued.id === id ? { ...queued, status: 'steering' } : queued)));
      return true;
    },
    [isBusy, transmit, update, usableSocket]
  );

  /** Applies a `__STEERED__` frame (the message leaves the queue for the transcript); returns whether it was one. */
  const applySteered = useCallback(
    (frame: string): boolean => {
      if (!frame.startsWith(STEERED_PREFIX)) return false;
      const steered = parseSteeredFrame(frame);
      if (!steered) return true;
      const item = queueRef.current.find((queued) => queued.id === steered.id);
      update((queue) => queue.filter((queued) => queued.id !== steered.id));
      // Without an item another tab sent it, or this one did before it left the chat.
      const text = item?.text ?? steered.text;
      if (!text) return true;
      const bubble = userMessage(text);
      if (steered.mode === 'inline') {
        // Where the backend stores it: before the reply that read it.
        appendMessages((previous) => insertBeforeStreamingReply(previous, bubble));
      } else {
        markAwaitingReply();
        appendMessages((previous) => [...previous, bubble]);
      }
      return true;
    },
    [appendMessages, markAwaitingReply, update]
  );

  const handover = useQueueHandover({ queueRef, update, usableSocket, post, appendMessages, markAwaitingReply });
  const clearQueue = useCallback(() => update(() => []), [update]);

  /** The part of the session value the outbox provides to chat views. */
  const api = useMemo(
    () => ({ queuedMessages, sendText, stopReply, removeQueuedMessage, editQueuedMessage, sendQueuedNow }),
    [editQueuedMessage, queuedMessages, removeQueuedMessage, sendQueuedNow, sendText, stopReply]
  );

  return { api, applySteered, clearQueue, ...handover };
};
