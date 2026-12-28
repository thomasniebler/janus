import { act, renderHook } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { questionApi } from '../lib/questionApi';
import type { MailUIBlock, RepliesUIBlock } from '../lib/uiBlocks';
import type { ChatMessage } from './chatSession';
import { useBlockAnswers } from './useBlockAnswers';

const block: RepliesUIBlock = { id: 'blk_1', version: 1, type: 'replies', title: 'Bill', options: ['Paid', 'Later'] };

const start = (sendText: (text: string) => boolean, conversationId: number | null = 4) =>
  renderHook(() => {
    const [messages, setMessages] = useState<ChatMessage[]>([
      { role: 'assistant', content: 'Other' },
      { role: 'assistant', content: 'Due Friday.', uiBlocks: [block] },
    ]);
    return { messages, ...useBlockAnswers(conversationId, sendText, setMessages) };
  }).result;

describe('useBlockAnswers', () => {
  beforeEach(() => {
    // A spy, not a module mock: the module registry is shared between test files (`isolate: false`).
    vi.spyOn(questionApi, 'answer').mockReset().mockResolvedValue({ data: undefined } as never);
  });

  it('sends an answer as a chat message that names the question', async () => {
    const sendText = vi.fn(() => true);
    const session = start(sendText);
    await act(async () => expect(await session.current.answerQuestion(block, 0)).toBe(true));
    expect(sendText).toHaveBeenCalledWith('Bill: Paid', { isAnswer: true });
    await act(async () => void (await session.current.answerQuestion({ ...block, title: 'Is it paid?' }, 0)));
    expect(sendText).toHaveBeenLastCalledWith('Is it paid? Paid', { isAnswer: true });
    expect(questionApi.answer).toHaveBeenCalledWith(4, 'blk_1', 0);
    expect(session.current.messages.map((message) => message.questionAnswers)).toEqual([undefined, { blk_1: 'Paid' }]);
  });

  it('skips without sending anything', async () => {
    const sendText = vi.fn(() => true);
    const session = start(sendText);
    await act(async () => expect(await session.current.answerQuestion(block, null)).toBe(true));
    expect(sendText).not.toHaveBeenCalled();
    expect(session.current.messages[1].questionAnswers).toEqual({ blk_1: null });
  });

  it('leaves the question open when it did not work', async () => {
    vi.mocked(questionApi.answer).mockRejectedValue(new Error('offline'));
    const session = start(() => false);
    await act(async () => {
      expect(await session.current.answerQuestion(block, null)).toBe(false);
      expect(await session.current.answerQuestion(block, 1)).toBe(false);
    });
    expect(session.current.messages[1].questionAnswers).toBeUndefined();
    expect(await start(() => true, null).current.answerQuestion(block, 1)).toBe(false);
  });

  it('shows a mail as answered with what was sent, or says why it was not', async () => {
    const card = { ...block, type: 'mail' } as unknown as MailUIBlock;
    const mail = vi.spyOn(questionApi, 'mail').mockResolvedValue({ data: { answer: 'Fine.' } } as never);
    const sendText = vi.fn(() => true);
    const session = start(sendText);
    await act(async () => expect(await session.current.answerMail(card, 'Fine.')).toBeNull());
    expect(mail).toHaveBeenCalledWith(4, 'blk_1', 'Fine.');
    expect(sendText).not.toHaveBeenCalled();
    expect(session.current.messages[1].questionAnswers).toEqual({ blk_1: 'Fine.' });

    mail.mockRejectedValue(new Error('offline'));
    const other = start(sendText);
    await act(async () => expect(await other.current.answerMail(card, null)).toBeTruthy());
    expect(other.current.messages[1].questionAnswers).toBeUndefined();
    expect(await start(sendText, null).current.answerMail(card, null)).toMatch(/not saved yet/);
    mail.mockRestore();
  });
});
