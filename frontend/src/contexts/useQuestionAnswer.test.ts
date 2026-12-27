import { act, renderHook } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { questionApi } from '../lib/questionApi';
import type { RepliesUIBlock } from '../lib/uiBlocks';
import type { ChatMessage } from './chatSession';
import { useQuestionAnswer } from './useQuestionAnswer';

vi.mock('../lib/questionApi', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

const block: RepliesUIBlock = { id: 'blk_1', version: 1, type: 'replies', title: 'Bill', options: ['Paid', 'Later'] };

const start = (sendText: (text: string) => boolean, conversationId: number | null = 4) =>
  renderHook(() => {
    const [messages, setMessages] = useState<ChatMessage[]>([
      { role: 'assistant', content: 'Other' },
      { role: 'assistant', content: 'Due Friday.', uiBlocks: [block] },
    ]);
    return { messages, answer: useQuestionAnswer(conversationId, sendText, setMessages) };
  }).result;

describe('useQuestionAnswer', () => {
  beforeEach(() => {
    vi.mocked(questionApi.answer).mockReset().mockResolvedValue({ data: undefined } as never);
  });

  it('sends an answer as a chat message that names the question', async () => {
    const sendText = vi.fn(() => true);
    const session = start(sendText);
    await act(async () => expect(await session.current.answer(block, 0)).toBe(true));
    expect(sendText).toHaveBeenCalledWith('Bill: Paid');
    await act(async () => void (await session.current.answer({ ...block, title: 'Is it paid?' }, 0)));
    expect(sendText).toHaveBeenLastCalledWith('Is it paid? Paid');
    expect(questionApi.answer).toHaveBeenCalledWith(4, 'blk_1', 0);
    expect(session.current.messages.map((message) => message.questionAnswers)).toEqual([undefined, { blk_1: 'Paid' }]);
  });

  it('skips without sending anything', async () => {
    const sendText = vi.fn(() => true);
    const session = start(sendText);
    await act(async () => expect(await session.current.answer(block, null)).toBe(true));
    expect(sendText).not.toHaveBeenCalled();
    expect(session.current.messages[1].questionAnswers).toEqual({ blk_1: null });
  });

  it('leaves the question open when it did not work', async () => {
    vi.mocked(questionApi.answer).mockRejectedValue(new Error('offline'));
    const session = start(() => false);
    await act(async () => {
      expect(await session.current.answer(block, null)).toBe(false);
      expect(await session.current.answer(block, 1)).toBe(false);
    });
    expect(session.current.messages[1].questionAnswers).toBeUndefined();
    expect(await start(() => true, null).current.answer(block, 1)).toBe(false);
  });
});
