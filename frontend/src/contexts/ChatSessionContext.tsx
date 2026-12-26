import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';

import { conversationApi } from '../api';
import { buildWebSocketUrl } from '../lib/network';
import {
  activeConversationStorageKey,
  ChatSessionContext,
  chatDraftStorageKey,
  type ChatMessage,
  type ChatSessionValue,
  type ToolSelectionEvent,
} from './chatSession';
import { readStoredDraft, writeStoredConversationId, writeStoredDraft } from './chatStorage';
import type { ResumeState } from './chatResume';
import { useOutbox } from './useOutbox';
import { useReconnectOnReturn } from './useReconnectOnReturn';
import { useRestoredConversation } from './useRestoredConversation';
import { useResume } from './useResume';
import { useToolApprovalAnswer } from './useToolApprovalAnswer';
import { useTurnState } from './useTurnState';
import { currentPageContext, usePageContextStore } from './pageContext';
import { useChatSideFrames } from '../hooks/useUIActions';
import {
  applyAssistantFrame,
  closeInterruptedTurn,
  MAX_RETAINED_MESSAGES,
  parseToolSelectionEvent,
  toChatMessages,
  updateLastAssistant,
} from './chatFrames';

const normalizeChatEventData = (data: MessageEvent['data']): string | null =>
  typeof data === 'string' ? data : null;

/** Loads a conversation the user opens; opening it marks it read, so the list and badge refresh (JAN-319). */
const openConversation = async (queryClient: QueryClient, conversationId: number) => {
  const detail = (await conversationApi.get(conversationId)).data;
  queryClient.invalidateQueries({ queryKey: ['conversations'] });
  return detail;
};

interface ChatSessionProviderProps {
  children: React.ReactNode;
  /** Scopes the persisted active conversation to the signed-in user. */
  userId: number;
}

/**
 * Owns the tab's single `/ws/chat` socket and all chat session state (JAN-248).
 * Mounted once around the authenticated app shell; chat views are presentational
 * consumers of `useChatSession()`.
 *
 * The session is keyed by `userId`: if the signed-in account changes without the
 * app shell unmounting (e.g. another tab logged in as someone else), the previous
 * account's socket is closed and its transcript, draft and conversation are
 * dropped instead of leaking into the new account's session.
 */
export const ChatSessionProvider: React.FC<ChatSessionProviderProps> = ({ children, userId }) => (
  <UserChatSessionProvider key={userId} userId={userId}>
    {children}
  </UserChatSessionProvider>
);

const UserChatSessionProvider: React.FC<ChatSessionProviderProps> = ({ children, userId }) => {
  const storageKey = activeConversationStorageKey(userId);
  const draftKey = chatDraftStorageKey(userId);
  const pageContextStore = usePageContextStore();
  const consumeSideFrame = useChatSideFrames();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState(() => readStoredDraft(draftKey));
  const [socketOpenCount, setSocketOpenCount] = useState(0);
  const [toolSelection, setToolSelection] = useState<ToolSelectionEvent | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);

  const chatSocketRef = useRef<WebSocket | null>(null);
  // The current socket closed on its own (network, sleeping phone): opened again when the tab is visible.
  const wasDroppedRef = useRef(false);
  const intentionalClosesRef = useRef(new WeakSet<WebSocket>());
  const socketMetadataRef = useRef(new WeakMap<WebSocket, { conversationId: number | null }>());
  // Bumped by every conversation switch so a slower, older load never overwrites a newer one.
  const loadSequenceRef = useRef(0);
  const queryClient = useQueryClient();

  const appendMessages = useCallback((updater: (previous: ChatMessage[]) => ChatMessage[]) => {
    setMessages((previous) => updater(previous).slice(-MAX_RETAINED_MESSAGES));
  }, []);
  const refreshConversations = useCallback(() => queryClient.invalidateQueries({ queryKey: ['conversations'] }), [queryClient]);
  const turn = useTurnState(appendMessages, setMessages, refreshConversations);
  const { isChatting, isBusy, isStopping, activeToolCalls, applyTurnFrame, resetTurn, markStopping } = turn;

  const pageContext = useCallback(() => currentPageContext(pageContextStore), [pageContextStore]);
  const { markAwaitingReply } = turn;
  // Declared before the outbox it feeds, so the callback reaches it through a ref.
  const applyResumeRef = useRef<(state: ResumeState, transcript: ChatMessage[]) => void>(() => {});
  const resume = useResume({
    socketRef: chatSocketRef,
    onResume: useCallback(
      (state: ResumeState, transcript: ChatMessage[]) => {
        setMessages(transcript);
        resetTurn();
        if (state.running) markAwaitingReply();
        if (state.error) setConnectionError(state.error);
        applyResumeRef.current(state, transcript);
        setSocketOpenCount((count) => count + 1);
      },
      [markAwaitingReply, resetTurn]
    ),
    onLoadError: useCallback(() => setConnectionError('Failed to load conversation.'), []),
  });
  const { rememberLoaded, markReady, usableSocket, consumeResume } = resume;
  const outbox = useOutbox({
    usableSocket,
    isBusy,
    socketOpenCount,
    pageContext,
    appendMessages,
    setDraft,
    markAwaitingReply,
    markStopping,
  });
  const { applySteered, applyUserMessage, applyResume, leaveChat, enterChat, clearQueue } = outbox;
  const { sendText } = outbox.api;

  useEffect(() => {
    applyResumeRef.current = applyResume;
  }, [applyResume]);

  const resetTurnState = useCallback(() => {
    resetTurn();
    setToolSelection(null);
    // Without a socket nothing here can be answered or finish. The turn itself goes on
    // in the backend; a reconnect shows it again, with the approvals still waiting.
    setMessages(closeInterruptedTurn);
  }, [resetTurn]);

  const socketMatchesDesiredState = useCallback((socket: WebSocket | null, conversationId: number | null) => {
    if (!socket) return false;
    const metadata = socketMetadataRef.current.get(socket);
    if (!metadata) return false;
    return metadata.conversationId === conversationId;
  }, []);

  const closeSocket = useCallback((socket: WebSocket | null) => {
    if (!socket) return;
    intentionalClosesRef.current.add(socket);
    socket.close();
  }, []);

  const connectSocket = useCallback(
    (conversationId?: number) => {
      closeSocket(chatSocketRef.current);
      wasDroppedRef.current = false;

      // After an error views offer a manual "Reconnect"; a dropped connection is also
      // opened again when the tab becomes visible. The backend authorizes a fresh toolset per message (JAN-163).
      // `tool_events=1` opts into the structured `__TOOL_EVENT__` frames (JAN-249),
      // the `__PLAN_EVENT__` step timeline (JAN-316), and the `__TOOL_APPROVAL__`
      // requests this provider answers (JAN-254); `resume=1` into `__RESUME__` and `__USER_MESSAGE__`.
      const params = new URLSearchParams({ tool_events: '1', resume: '1' });
      if (conversationId != null) params.set('conversation_id', String(conversationId));
      const wsUrl = `${buildWebSocketUrl('/ws/chat')}?${params.toString()}`;
      const socket = new WebSocket(wsUrl);
      chatSocketRef.current = socket;
      socketMetadataRef.current.set(socket, { conversationId: conversationId ?? null });
      // A stored conversation takes messages once `__RESUME__` was handled.
      if (conversationId == null) markReady(socket);
      setConnectionError(null);

      socket.onopen = () => {
        if (chatSocketRef.current !== socket) return;
        setConnectionError(null);
        setSocketOpenCount((count) => count + 1);
      };

      const handleFrame = (message: string) => {
        if (message.startsWith('__CONVERSATION_ID__:')) {
          const newId = parseInt(message.split(':')[1], 10);
          if (!isNaN(newId)) {
            socketMetadataRef.current.set(socket, { conversationId: newId });
            setActiveConversationId((current) => (current === newId ? current : newId));
            queryClient.invalidateQueries({ queryKey: ['conversations'] });
          }
        } else if (message.startsWith('__TOOL_SELECTION__:')) {
          // Per-message plan/tool-lifecycle state from the runtime adapter; display-only.
          const selection = parseToolSelectionEvent(message.slice('__TOOL_SELECTION__:'.length));
          if (selection) {
            setToolSelection(selection);
          }
        } else if (applyTurnFrame(message)) {
          // __START__ / __END__, __STOPPED__, and tool-call events of the turn.
        } else if (applySteered(message) || applyUserMessage(message)) {
          // __STEERED__: a queued message the user sent into this reply (read by it, or the next turn).
          // __USER_MESSAGE__: one this socket did not send (left waiting on the server, or another tab's).
        } else if (applyAssistantFrame(message, appendMessages)) {
          // A confirmation-required call paused for Approve / Deny (JAN-254), shown as an inline
          // card on its call until its next tool event, a UI block of the reply (JAN-252), or a
          // step of the turn's timeline (JAN-316).
        } else if (consumeSideFrame(message, socket)) {
          // Page actions (JAN-251), run and answered by the UIActionProvider, and the
          // deprecated one-word tool markers superseded by __TOOL_EVENT__: never chat text.
        } else if (message.startsWith('__ERROR__:')) {
          // Backend signalled an error; show message and close connection cleanly.
          const errorMsg = message.slice('__ERROR__:'.length);
          setConnectionError(errorMsg || 'Chat encountered an error.');
          resetTurnState();
          closeSocket(socket);
        } else {
          appendMessages((prev) => updateLastAssistant(prev, (last) => ({ ...last, content: last.content + message })));
        }
      };

      socket.onmessage = (event) => {
        if (chatSocketRef.current !== socket) return;
        const message = normalizeChatEventData(event.data);
        if (message == null || consumeResume(message, socket, conversationId ?? null, handleFrame)) return;
        handleFrame(message);
      };

      socket.onerror = () => {
        if (chatSocketRef.current !== socket || intentionalClosesRef.current.has(socket)) return;
        setConnectionError('Chat connection failed. Reconnect to keep chatting.');
        resetTurnState();
      };

      socket.onclose = () => {
        const wasIntentional = intentionalClosesRef.current.has(socket);
        if (wasIntentional) {
          intentionalClosesRef.current.delete(socket);
        }
        const wasCurrentSocket = chatSocketRef.current === socket;
        if (wasCurrentSocket) {
          chatSocketRef.current = null;
        }
        socketMetadataRef.current.delete(socket);

        if (!wasCurrentSocket) return;

        resetTurnState();
        if (!wasIntentional) {
          wasDroppedRef.current = true;
          setConnectionError((current) => current ?? 'Chat disconnected. Reconnect to continue.');
        }
      };
    },
    [
      appendMessages,
      applySteered,
      applyTurnFrame,
      applyUserMessage,
      closeSocket,
      consumeResume,
      consumeSideFrame,
      markReady,
      queryClient,
      resetTurnState,
    ]
  );

  const showConversation = useCallback(
    (conversationId: number, loaded: ChatMessage[]) => {
      rememberLoaded(loaded);
      setMessages(loaded);
      setActiveConversationId(conversationId);
    },
    [rememberLoaded]
  );
  const isRestoring = useRestoredConversation(storageKey, loadSequenceRef, showConversation);

  useEffect(() => {
    if (isRestoring) return;
    writeStoredConversationId(storageKey, activeConversationId);
  }, [activeConversationId, isRestoring, storageKey]);

  // Connect (or reconnect) whenever the conversation changes.
  useEffect(() => {
    if (isRestoring) return;

    // Reuse the active socket when only the server-assigned conversation ID catches up with local state.
    const currentSocket = chatSocketRef.current;
    if (
      currentSocket &&
      (currentSocket.readyState === WebSocket.CONNECTING || currentSocket.readyState === WebSocket.OPEN) &&
      socketMatchesDesiredState(currentSocket, activeConversationId)
    ) {
      return;
    }

    // Deferred so React StrictMode's mount/unmount/mount cycle opens one socket, not two.
    const timer = window.setTimeout(() => {
      connectSocket(activeConversationId ?? undefined);
    }, 0);

    return () => {
      window.clearTimeout(timer);
    };
  }, [activeConversationId, connectSocket, isRestoring, socketMatchesDesiredState]);

  useEffect(
    () => () => {
      closeSocket(chatSocketRef.current);
    },
    [closeSocket]
  );

  useEffect(() => writeStoredDraft(draftKey, draft), [draft, draftKey]);

  const sendMessage = useCallback(() => {
    if (!sendText(draft)) return false;
    setDraft('');
    return true;
  }, [draft, sendText]);

  /**
   * Shows another conversation. The one before keeps working on the server (its reply, its
   * approvals, its waiting messages); this one starts with a free composer.
   */
  const switchTo = useCallback(
    (conversationId: number, loaded: ChatMessage[]) => {
      leaveChat(activeConversationId);
      closeSocket(chatSocketRef.current);
      chatSocketRef.current = null;
      resetTurn();
      setToolSelection(null);
      setConnectionError(null);
      enterChat(conversationId);
      showConversation(conversationId, loaded);
    },
    [activeConversationId, closeSocket, enterChat, leaveChat, resetTurn, showConversation]
  );

  const newConversation = useCallback(async () => {
    const sequence = ++loadSequenceRef.current;
    try {
      const conversation = (await conversationApi.create()).data;
      if (loadSequenceRef.current !== sequence) return;
      switchTo(conversation.id, []);
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
    } catch (error) {
      console.error('Failed to create conversation:', error);
      setConnectionError('Failed to create new conversation. Please try again.');
    }
  }, [queryClient, switchTo]);

  const selectConversation = useCallback(async (conversationId: number) => {
    const sequence = ++loadSequenceRef.current;
    // Already open and connected: reloading it would only cut into a running reply.
    if (conversationId === activeConversationId && chatSocketRef.current) return;
    try {
      const detail = await openConversation(queryClient, conversationId);
      if (loadSequenceRef.current !== sequence) return;
      switchTo(conversationId, toChatMessages(detail.messages));
      if (conversationId === activeConversationId) connectSocket(conversationId);
    } catch {
      if (loadSequenceRef.current !== sequence) return;
      setConnectionError('Failed to load conversation.');
    }
  }, [activeConversationId, connectSocket, queryClient, switchTo]);

  const deleteMutation = useMutation({
    mutationFn: (conversationId: number) => conversationApi.delete(conversationId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
    onError: () => {
      setConnectionError('Failed to delete chat. Please try again.');
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
    },
  });
  const { mutate: mutateDelete } = deleteMutation;

  const deleteConversation = useCallback(
    (conversationId: number) => {
      if (activeConversationId === conversationId) {
        loadSequenceRef.current += 1;
        closeSocket(chatSocketRef.current);
        chatSocketRef.current = null;
        setActiveConversationId(null);
        rememberLoaded([]);
        setMessages([]);
        clearQueue();
        resetTurn();
        setToolSelection(null);
        setConnectionError(null);
      }
      mutateDelete(conversationId);
    },
    [activeConversationId, clearQueue, closeSocket, mutateDelete, rememberLoaded, resetTurn]
  );

  const reconnect = useCallback(() => {
    connectSocket(activeConversationId ?? undefined);
  }, [activeConversationId, connectSocket]);

  useReconnectOnReturn(wasDroppedRef, reconnect);

  const answerToolApproval = useToolApprovalAnswer(usableSocket, setMessages);

  const deletingConversationId = deleteMutation.isPending ? (deleteMutation.variables ?? null) : null;

  const value = useMemo<ChatSessionValue>(
    () => ({
      messages,
      draft,
      setDraft,
      isChatting,
      isBusy,
      isStopping,
      activeToolCalls,
      toolSelection,
      connectionError,
      activeConversationId,
      isRestoring,
      deletingConversationId,
      sendMessage,
      ...outbox.api,
      newConversation,
      selectConversation,
      deleteConversation,
      reconnect,
      answerToolApproval,
    }),
    [
      messages,
      draft,
      isChatting,
      isBusy,
      isStopping,
      activeToolCalls,
      toolSelection,
      connectionError,
      activeConversationId,
      isRestoring,
      deletingConversationId,
      sendMessage,
      outbox.api,
      newConversation,
      selectConversation,
      deleteConversation,
      reconnect,
      answerToolApproval,
    ]
  );

  return <ChatSessionContext.Provider value={value}>{children}</ChatSessionContext.Provider>;
};
