import { useCallback, useRef, type RefObject } from 'react';

import { conversationApi } from '../api';
import { toChatMessages } from './chatFrames';
import { cutAtResume, isUpToDate, parseResume, RESUME_PREFIX, type ResumeState } from './chatResume';
import type { ChatMessage } from './chatSession';

interface ResumeOptions {
  socketRef: RefObject<WebSocket | null>;
  /** Shows the transcript and turn state the server described; the frames after it follow at once. */
  onResume: (state: ResumeState, messages: ChatMessage[]) => void;
  onLoadError: () => void;
}

/**
 * Lines the tab up with a chat that went on without it.
 *
 * A socket on a stored conversation takes no message until its `__RESUME__` frame was
 * handled. When the loaded transcript is behind, it is loaded again first, and the frames
 * that arrive meanwhile wait, so nothing is shown twice or lost.
 */
export const useResume = ({ socketRef, onResume, onLoadError }: ResumeOptions) => {
  const loadedRef = useRef<ChatMessage[]>([]);
  const readyRef = useRef(new WeakSet<WebSocket>());
  const heldRef = useRef(new WeakMap<WebSocket, string[]>());

  /** Remembers the transcript as last loaded from the server. */
  const rememberLoaded = useCallback((messages: ChatMessage[]) => {
    loadedRef.current = messages;
  }, []);

  const markReady = useCallback((socket: WebSocket) => {
    readyRef.current.add(socket);
  }, []);

  /** The current socket, once it is open and its conversation is lined up. */
  const usableSocket = useCallback(() => {
    const socket = socketRef.current;
    return socket && socket.readyState === WebSocket.OPEN && readyRef.current.has(socket) ? socket : null;
  }, [socketRef]);

  /** Consumes `__RESUME__` and holds the frames behind it; `replay` gets them afterwards. */
  const consumeResume = useCallback(
    (message: string, socket: WebSocket, conversationId: number | null, replay: (message: string) => void): boolean => {
      const held = heldRef.current.get(socket);
      if (held) {
        held.push(message);
        return true;
      }
      if (!message.startsWith(RESUME_PREFIX)) return false;
      const state = parseResume(message);
      const finish = (messages: ChatMessage[]) => {
        readyRef.current.add(socket);
        onResume(state, cutAtResume(messages, state));
        const waiting = heldRef.current.get(socket) ?? [];
        heldRef.current.delete(socket);
        waiting.forEach(replay);
      };
      if (conversationId == null || isUpToDate(loadedRef.current, state)) {
        finish(loadedRef.current);
        return true;
      }
      heldRef.current.set(socket, []);
      conversationApi
        .get(conversationId)
        .then((response) => {
          if (socketRef.current !== socket) return;
          loadedRef.current = toChatMessages(response.data.messages);
          finish(loadedRef.current);
        })
        .catch(() => {
          if (socketRef.current !== socket) return;
          finish(loadedRef.current);
          onLoadError();
        });
      return true;
    },
    [onLoadError, onResume, socketRef]
  );

  return { rememberLoaded, markReady, usableSocket, consumeResume };
};
