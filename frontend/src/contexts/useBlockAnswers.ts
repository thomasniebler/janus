import { useCallback, useMemo } from 'react';

import { errorDetail } from '../lib/errorDetail';
import { questionApi } from '../lib/questionApi';
import { replyMessage, type MailUIBlock, type RepliesUIBlock } from '../lib/uiBlocks';
import type { ChatMessage, SendOptions } from './chatSession';

const hasBlock = (message: ChatMessage, blockId: string) =>
  message.uiBlocks?.some((block) => (block as { id?: unknown } | null)?.id === blockId) ?? false;

type SetMessages = (updater: (previous: ChatMessage[]) => ChatMessage[]) => void;

/** Shows a block of the transcript as settled. */
const withAnswer = (blockId: string, answer: string | null) => (previous: ChatMessage[]) =>
  previous.map((message) =>
    hasBlock(message, blockId) ? { ...message, questionAnswers: { ...message.questionAnswers, [blockId]: answer } } : message
  );

/** The answers given in this tab, by block: a transcript loaded while one is on its way must not reopen it. */
export type SettledAnswers = Map<string, string | null>;

/** `messages` with every answer given in this tab shown as settled. */
export const withSettled = (settled: SettledAnswers, messages: ChatMessage[]): ChatMessage[] =>
  [...settled].reduce((shown, [blockId, answer]) => withAnswer(blockId, answer)(shown), messages);

/** Answers or skips a question of the shown conversation and shows it as settled. */
const useQuestionAnswer = (
  conversationId: number | null,
  sendText: (text: string, options?: SendOptions) => boolean,
  setMessages: SetMessages,
  onSettled?: (blockId: string, answer: string | null) => void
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
        if (!sendText(replyMessage(block, option), { isAnswer: true })) return false;
        // The message is the answer; that the button keeps it as well is a courtesy to the next reload.
        keep().catch(() => undefined);
      }
      const answer = option === null ? null : block.options[option];
      onSettled?.(block.id, answer);
      setMessages(withAnswer(block.id, answer));
      return true;
    },
    [conversationId, sendText, setMessages, onSettled]
  );

/** Sends or skips the reply on a mail card of the shown conversation; resolves to what went wrong, or null. */
const useMailAnswer = (conversationId: number | null, setMessages: SetMessages) =>
  useCallback(
    async (block: MailUIBlock, reply: string | null): Promise<string | null> => {
      if (conversationId == null) return 'This chat is not saved yet. Please try again.';
      try {
        const { data } = await questionApi.mail(conversationId, block.id, reply);
        setMessages(withAnswer(block.id, data.answer ?? null));
        return null;
      } catch (error) {
        return errorDetail(error, 'That did not work. Please try again.');
      }
    },
    [conversationId, setMessages]
  );

/** What the buttons of questions and mail cards in the shown conversation do. */
export const useBlockAnswers = (
  conversationId: number | null,
  sendText: (text: string, options?: SendOptions) => boolean,
  setMessages: SetMessages,
  onSettled?: (blockId: string, answer: string | null) => void
) => {
  const answerQuestion = useQuestionAnswer(conversationId, sendText, setMessages, onSettled);
  const answerMail = useMailAnswer(conversationId, setMessages);
  return useMemo(() => ({ answerQuestion, answerMail }), [answerQuestion, answerMail]);
};
