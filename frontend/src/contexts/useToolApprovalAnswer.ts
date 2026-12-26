import { useCallback } from 'react';

import type { ChatMessage, ToolApprovalAnswer } from './chatSession';

const withAnswer = (message: ChatMessage, callId: string, decision: ToolApprovalAnswer): ChatMessage => {
  if (!message.toolCalls?.some((call) => call.call_id === callId && call.approvalRequest)) return message;
  const toolCalls = message.toolCalls.map((call) =>
    call.call_id === callId ? { ...call, approvalAnswer: decision } : call
  );
  return { ...message, toolCalls };
};

/** Answers one paused tool call (JAN-254) and shows the answer on its card; false without a usable socket. */
export const useToolApprovalAnswer = (
  usableSocket: () => WebSocket | null,
  setMessages: (updater: (previous: ChatMessage[]) => ChatMessage[]) => void
) =>
  useCallback(
    (callId: string, decision: ToolApprovalAnswer) => {
      const socket = usableSocket();
      if (!socket) return false;
      socket.send(JSON.stringify({ type: 'tool_approval', call_id: callId, decision }));
      setMessages((previous) => previous.map((message) => withAnswer(message, callId, decision)));
      return true;
    },
    [setMessages, usableSocket]
  );
