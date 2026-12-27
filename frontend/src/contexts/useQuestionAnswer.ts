import { useCallback } from 'react';

import { questionApi } from '../lib/questionApi';
import { replyMessage, type RepliesUIBlock } from '../lib/uiBlocks';
import type { ChatMessage } from './chatSession';

const hasBlock = (message: ChatMessage, blockId: string) =>
  message.uiBlocks?.some((block) => (block as { id?: unknown } | null)?.id === blockId) ?? false;

/** Answers or skips a question of the shown conversation and shows it as settled. */
export const useQuestionAnswer = (
  conversationId: number | null,
  sendText: (text: string) => boolean,
  setMessages: (updater: (previous: ChatMessage[]) => ChatMessage[]) => void
) =>
  useCallback(
    async (block: RepliesUIBlock, option: number | null) => {
      if (conversationId == null) return false;
      const keep = () => questionApi.answer(conversationId, block.id, option);
      if (option === null) {
        try {
          await keep();
        } catch {
          return false;
        }
      } else {
        if (!sendText(replyMessage(block, option))) return false;
        // The message is the answer; that the button keeps it as well is a courtesy to the next reload.
        keep().catch(() => undefined);
      }
      const answer = option === null ? null : block.options[option];
      setMessages((previous) =>
        previous.map((message) =>
          hasBlock(message, block.id)
            ? { ...message, questionAnswers: { ...message.questionAnswers, [block.id]: answer } }
            : message
        )
      );
      return true;
    },
    [conversationId, sendText, setMessages]
  );
