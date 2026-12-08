import { useCallback, useState } from 'react';

import { parseToolEvent, TOOL_EVENT_PREFIX, upsertToolCall } from '../lib/toolCallEvents';
import { closeInterruptedTurn, STOPPED_FRAME, updateLastAssistant } from './chatFrames';
import type { ChatMessage } from './chatSession';

type MessagesUpdate = (updater: (previous: ChatMessage[]) => ChatMessage[]) => void;

/**
 * The state of the turn Janus is working on: whether a message waits for its reply,
 * whether the reply streams, whether Stop was pressed, and which tools run right now.
 */
export const useTurnState = (appendMessages: MessagesUpdate, setMessages: MessagesUpdate, onEnd: () => void) => {
  const [isChatting, setIsChatting] = useState(false);
  // From sending a message until its reply's __END__: new messages queue meanwhile.
  const [isAwaitingReply, setIsAwaitingReply] = useState(false);
  const [isStopping, setIsStopping] = useState(false);
  const [activeToolCalls, setActiveToolCalls] = useState<string[]>([]);

  const markAwaitingReply = useCallback(() => setIsAwaitingReply(true), []);
  const markStopping = useCallback(() => setIsStopping(true), []);
  const clearToolCalls = useCallback(() => setActiveToolCalls([]), []);

  const resetTurn = useCallback(() => {
    setIsChatting(false);
    setIsAwaitingReply(false);
    setIsStopping(false);
    setActiveToolCalls([]);
  }, []);

  /** Applies a turn lifecycle frame; returns whether `message` was one. */
  const applyTurnFrame = useCallback(
    (message: string): boolean => {
      if (message === '__START__') {
        // toolSelection is not cleared: its __TOOL_SELECTION__ event for this turn arrives
        // right before __START__ and stays visible for (and after) the turn.
        setIsChatting(true);
        setIsAwaitingReply(true);
        setActiveToolCalls([]);
        appendMessages((prev) => [...prev, { role: 'assistant', content: '' }]);
      } else if (message === '__END__') {
        resetTurn();
        onEnd();
      } else if (message === STOPPED_FRAME) {
        // Stopped early: its open steps and unanswered approvals are closed.
        setMessages(closeInterruptedTurn);
      } else if (message.startsWith(TOOL_EVENT_PREFIX)) {
        // Structured tool-call lifecycle (JAN-249): kept on the streaming assistant
        // message for its tool chips, never appended as text. Tool mutations refresh
        // other views through `/ws/changes` once committed (JAN-104).
        const toolEvent = parseToolEvent(message.slice(TOOL_EVENT_PREFIX.length));
        if (!toolEvent) return true;
        const toolName = toolEvent.tool_name;
        setActiveToolCalls((previous) => {
          if (toolEvent.phase !== 'start') return previous.filter((name) => name !== toolName);
          return previous.includes(toolName) ? previous : [...previous, toolName];
        });
        appendMessages((prev) =>
          updateLastAssistant(prev, (last) => ({ ...last, toolCalls: upsertToolCall(last.toolCalls, toolEvent) }))
        );
      } else {
        return false;
      }
      return true;
    },
    [appendMessages, onEnd, resetTurn, setMessages]
  );

  return {
    isChatting,
    isAwaitingReply,
    isStopping,
    isBusy: isAwaitingReply || isChatting,
    activeToolCalls,
    applyTurnFrame,
    resetTurn,
    markAwaitingReply,
    markStopping,
    clearToolCalls,
  };
};
