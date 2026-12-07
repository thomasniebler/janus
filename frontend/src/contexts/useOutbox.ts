import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react';

import { insertBeforeStreamingReply, parseSteeredFrame, STEERED_PREFIX } from './chatFrames';
import { MAX_QUEUED_MESSAGES, type ChatMessage, type QueuedMessage, type SendOptions } from './chatSession';

let sequence = 0;
const newId = () => `q-${Date.now().toString(36)}-${(sequence += 1)}`;

interface OutboxOptions {
  socketRef: RefObject<WebSocket | null>;
  /** A reply is running (or a sent message waits for one). */
  isBusy: boolean;
  /** Bumped when a socket opens, so messages queued while connecting are sent. */
  socketOpenCount: number;
  /** The current page's snapshot, sent with every message (JAN-250). */
  pageContext: () => unknown;
  appendMessages: (updater: (previous: ChatMessage[]) => ChatMessage[]) => void;
  setDraft: (update: (current: string) => string) => void;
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
 * (`steer`), where the agent reads it at its next step.
 */
export const useOutbox = ({
  socketRef,
  isBusy,
  socketOpenCount,
  pageContext,
  appendMessages,
  setDraft,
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

  /** Sends one message now; false without an open socket. */
  const transmit = useCallback(
    (text: string, options?: SendOptions) => {
      const socket = socketRef.current;
      if (!socket || socket.readyState !== WebSocket.OPEN) return false;
      appendMessages((prev) => [...prev, { role: 'user', content: text }]);
      markAwaitingReply();
      const inputMode = options?.inputMode === 'voice' ? { input_mode: 'voice' } : {};
      socket.send(JSON.stringify({ type: 'message', text, page_context: pageContext(), ...inputMode }));
      return true;
    },
    [appendMessages, markAwaitingReply, pageContext, socketRef]
  );

  const sendText = useCallback(
    (raw: string, options?: SendOptions) => {
      const text = raw.trim();
      if (!text) return false;
      if (!isBusy && queueRef.current.length === 0 && transmit(text, options)) return true;
      if (queueRef.current.length >= MAX_QUEUED_MESSAGES) return false;
      update((queue) => [...queue, { id: newId(), text, status: 'queued', inputMode: options?.inputMode }]);
      return true;
    },
    [isBusy, transmit, update]
  );

  const stopReply = useCallback(() => {
    const socket = socketRef.current;
    if (!isBusy || !socket || socket.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify({ type: 'stop' }));
    markStopping();
    return true;
  }, [isBusy, markStopping, socketRef]);

  const hasSteering = queuedMessages.some((item) => item.status === 'steering');
  // Send the next queued message once the reply before it ended and nothing sent into
  // that reply is still on its way to becoming the next turn.
  useEffect(() => {
    if (isBusy || hasSteering) return;
    const next = queuedMessages[0];
    if (!next || next.status !== 'queued') return;
    if (transmit(next.text, { inputMode: next.inputMode })) update((queue) => queue.filter((item) => item.id !== next.id));
  }, [hasSteering, isBusy, queuedMessages, socketOpenCount, transmit, update]);

  const removeQueuedMessage = useCallback(
    (id: string) => update((queue) => queue.filter((item) => item.id !== id || item.status === 'steering')),
    [update]
  );

  const editQueuedMessage = useCallback(
    (id: string) => {
      const item = queueRef.current.find((queued) => queued.id === id && queued.status === 'queued');
      if (!item) return;
      update((queue) => queue.filter((queued) => queued.id !== id));
      setDraft((current) => (current.trim() ? `${item.text}\n${current}` : item.text));
    },
    [setDraft, update]
  );

  const sendQueuedNow = useCallback(
    (id: string) => {
      const item = queueRef.current.find((queued) => queued.id === id && queued.status === 'queued');
      const socket = socketRef.current;
      if (!item || !socket || socket.readyState !== WebSocket.OPEN) return false;
      if (!isBusy) {
        // Nothing running to add it to: it simply goes first.
        if (!transmit(item.text, { inputMode: item.inputMode })) return false;
        update((queue) => queue.filter((queued) => queued.id !== id));
        return true;
      }
      socket.send(JSON.stringify({ type: 'steer', id: item.id, text: item.text }));
      update((queue) => queue.map((queued) => (queued.id === id ? { ...queued, status: 'steering' } : queued)));
      return true;
    },
    [isBusy, socketRef, transmit, update]
  );

  /** Applies a `__STEERED__` frame (the message leaves the queue for the transcript); returns whether it was one. */
  const applySteered = useCallback(
    (frame: string): boolean => {
      if (!frame.startsWith(STEERED_PREFIX)) return false;
      const steered = parseSteeredFrame(frame);
      if (!steered) return true;
      const item = queueRef.current.find((queued) => queued.id === steered.id);
      update((queue) => queue.filter((queued) => queued.id !== steered.id));
      if (!item) return true;
      const bubble: ChatMessage = { role: 'user', content: item.text };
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

  /** The socket is gone: a message sent into the reply may be lost with it, so it waits again. */
  const requeueSteering = useCallback(
    () =>
      update((queue) =>
        queue.some((item) => item.status === 'steering')
          ? queue.map((item) => (item.status === 'steering' ? { ...item, status: 'queued' } : item))
          : queue
      ),
    [update]
  );

  const clearQueue = useCallback(() => update(() => []), [update]);

  /** The part of the session value the outbox provides to chat views. */
  const api = useMemo(
    () => ({ queuedMessages, sendText, stopReply, removeQueuedMessage, editQueuedMessage, sendQueuedNow }),
    [editQueuedMessage, queuedMessages, removeQueuedMessage, sendQueuedNow, sendText, stopReply]
  );

  return { api, applySteered, requeueSteering, clearQueue };
};
