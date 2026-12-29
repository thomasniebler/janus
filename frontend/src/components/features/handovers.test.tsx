import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ChatNavigationContext } from '../../contexts/chatNavigation';
import { ChatSessionContext, type ChatMessage, type ChatSessionValue } from '../../contexts/chatSession';
import { threadApi } from '../../lib/threadApi';
import { chatSession, chatThread, mainChat, passedOn } from '../../test/chatFixtures';
import type { ConversationSummary } from '../../types';
import { MessageHandovers } from './MessageHandovers';
import { ThreadCloseQuestion } from './ThreadCloseQuestion';
import { placeHandovers } from './handovers';

// The test files share their modules (`isolate: false`): the first to load the API must load the shared mock.
vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const hotel = { id: 11, thread_id: 2, text: 'Take the hotel with breakfast.' };
const receipt = { id: 12, thread_id: 3, text: 'The receipt is in my mail.' };
const user = (content: string): ChatMessage => ({ role: 'user', content });
const janus = (...handoverIds: number[]): ChatMessage => ({ role: 'assistant', content: 'Passed on.', toolCalls: handoverIds.map(passedOn) });

describe('placeHandovers', () => {
  it('puts each part under the message it came from', () => {
    const messages = [user('Hi'), { ...janus(), toolCalls: undefined }, user('Two things'), janus(11, 12)];
    expect([...placeHandovers(messages, [receipt, hotel])]).toEqual([[2, [hotel, receipt]]]);
  });

  it('shows nothing for what was taken back, refused, or said before the loaded messages', () => {
    const refused = { ...passedOn(11), phase: 'error' as const };
    expect(placeHandovers([user('Hi'), janus(12)], [hotel]).size).toBe(0);
    expect(placeHandovers([user('Hi'), { ...janus(), toolCalls: [refused] }], [hotel]).size).toBe(0);
    expect(placeHandovers([user('Hi'), { ...janus(), toolCalls: [{ ...passedOn(11), result_preview: '{"handover' }] }], [hotel]).size).toBe(0);
    expect(placeHandovers([janus(11)], [hotel]).size).toBe(0);
  });
});

const show = (children: React.ReactNode, session: Partial<ChatSessionValue> = {}) => {
  const openConversation = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ChatNavigationContext.Provider value={{ openConversation, paneThreadId: null }}>
        <ChatSessionContext.Provider value={chatSession(session)}>{children}</ChatSessionContext.Provider>
      </ChatNavigationContext.Provider>
    </QueryClientProvider>
  );
  return { openConversation, user: userEvent.setup() };
};

describe('MessageHandovers', () => {
  const conversations: ConversationSummary[] = [
    mainChat,
    chatThread({ id: 2, title: 'Weekend in Vienna' }),
    chatThread({ id: 3, title: 'Tax papers' }),
    chatThread({ id: 4, title: 'Old gift', state: 'done', done_at: '2026-12-26T10:00:00Z' }),
  ];
  const line = <MessageHandovers handovers={[hotel]} conversations={conversations} />;

  beforeEach(() => {
    vi.spyOn(threadApi, 'move').mockResolvedValue({ data: undefined } as never);
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('opens the thread, and moves the words to another open one', async () => {
    const { openConversation, user } = show(line);
    await user.click(screen.getByRole('button', { name: 'Open thread Weekend in Vienna' }));
    expect(openConversation).toHaveBeenCalledWith(conversations[1]);
    await user.click(screen.getByRole('button', { name: 'Move from Weekend in Vienna' }));
    const choices = screen.getByRole('list', { name: 'Move to' }).textContent;
    expect(choices).toBe('Tax papersNew threadKeep in the main chat');
    await user.click(screen.getByRole('button', { name: 'Tax papers' }));
    expect(threadApi.move).toHaveBeenCalledWith(11, { threadId: 3 });
    expect(screen.queryByRole('list', { name: 'Move to' })).not.toBeInTheDocument();
  });

  it('asks in the main chat what was taken back from a thread', async () => {
    const sendText = vi.fn(() => true);
    const { user } = show(line, { sendText });
    await user.click(screen.getByRole('button', { name: 'Move from Weekend in Vienna' }));
    await user.click(screen.getByRole('button', { name: 'Keep in the main chat' }));
    await waitFor(() => expect(sendText).toHaveBeenCalledWith(hotel.text));
    expect(threadApi.move).toHaveBeenCalledWith(11, 'mainChat');
  });

  it('keeps words in the message field that could not be sent', async () => {
    const setDraft = vi.fn();
    const { user } = show(line, { sendText: () => false, setDraft });
    await user.click(screen.getByRole('button', { name: 'Move from Weekend in Vienna' }));
    await user.click(screen.getByRole('button', { name: 'Keep in the main chat' }));
    await waitFor(() => expect(setDraft).toHaveBeenCalledWith(hotel.text));
  });

  it('says when moving failed, and sends nothing then', async () => {
    vi.mocked(threadApi.move).mockRejectedValue(new Error('409'));
    const sendText = vi.fn(() => true);
    const { user } = show(line, { sendText });
    await user.click(screen.getByRole('button', { name: 'Move from Weekend in Vienna' }));
    await user.click(screen.getByRole('button', { name: 'Keep in the main chat' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be moved');
    expect(sendText).not.toHaveBeenCalled();
  });
});

describe('ThreadCloseQuestion', () => {
  const asked = chatThread({ state: 'approval', close_asked: true, todo: { id: 1, title: 'Book Vienna', done: true } });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each([
    ['Close both', true],
    ['Keep running', false],
  ])('%s', async (label, close) => {
    const answer = vi.spyOn(threadApi, 'answerClose').mockResolvedValue({ data: undefined } as never);
    const { user } = show(<ThreadCloseQuestion thread={asked} showTask />);
    expect(screen.getByText('“Book Vienna” is ticked off. The thread still waits for your approval.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: label }));
    expect(answer).toHaveBeenCalledWith(2, close);
  });

  it('stays, with a word, when the answer did not get through', async () => {
    vi.spyOn(threadApi, 'answerClose').mockRejectedValue(new Error('offline'));
    const { user } = show(<ThreadCloseQuestion thread={asked} />);
    await user.click(screen.getByRole('button', { name: 'Close both' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });

  it('asks nothing about other threads', () => {
    show(<ThreadCloseQuestion thread={{ ...asked, close_asked: false }} />);
    expect(screen.queryByRole('group')).not.toBeInTheDocument();
  });
});
