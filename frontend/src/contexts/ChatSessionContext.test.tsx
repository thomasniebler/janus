import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { conversationApi } from '../api';
import { questionApi } from '../lib/questionApi';
import { FakeWebSocket } from '../test/storybookQueryClient';
import { ChatSessionProvider } from './ChatSessionContext';
import { useChatSession } from './chatSession';

vi.mock('../api', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

type Stored = { id: number; role: 'user' | 'assistant'; content: string };

/** What the server has stored, by conversation; a test changes it as the server works on. */
let stored: Record<number, Stored[]>;

const wrapperFor =
  (pinnedConversationId?: number) =>
  ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ChatSessionProvider userId={1} pinnedConversationId={pinnedConversationId}>
        {children}
      </ChatSessionProvider>
    </QueryClientProvider>
  );
const wrapper = wrapperFor();

const socket = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
const emit = (...frames: string[]) => act(async () => frames.forEach((frame) => socket().emit(frame)));
const frames = (of: FakeWebSocket) => of.sent.map((frame) => JSON.parse(frame));

const resume = (state: Record<string, unknown> = {}) =>
  `__RESUME__:${JSON.stringify({ running: false, user_message_id: null, last_message_id: null, queued: [], error: null, ...state })}`;

const start = async () => {
  const { result } = renderHook(() => useChatSession(), { wrapper });
  await waitFor(() => expect(FakeWebSocket.instances).toHaveLength(1));
  return result;
};
type Session = Awaited<ReturnType<typeof start>>;

/** Opens a stored conversation and waits for the socket that shows it. */
const open = async (session: Session, id: number, state?: Record<string, unknown>) => {
  await act(() => session.current.selectConversation(id));
  await waitFor(() => expect(socket().url).toContain(`conversation_id=${id}`));
  await emit(`__CONVERSATION_ID__:${id}`, resume({ last_message_id: stored[id].at(-1)?.id ?? null, ...state }));
};

const lines = (session: Session) => session.current.messages.map((message) => `${message.role}: ${message.content}`);

beforeEach(() => {
  window.sessionStorage.clear();
  FakeWebSocket.instances = [];
  stored = { 1: [], 2: [] };
  vi.stubGlobal('WebSocket', FakeWebSocket as unknown as typeof WebSocket);
  vi.mocked(conversationApi.list).mockResolvedValue({ data: [] } as never);
  vi.mocked(conversationApi.get).mockImplementation(
    async (id: number) => ({ data: { id, title: 'Chat', messages: [...stored[id]] } }) as never
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe('independent chats', () => {
  it('sends in a second chat at once while the first still works', async () => {
    const session = await start();
    await open(session, 1);
    act(() => void session.current.sendText('Long task'));
    await emit('__START__', 'Working');
    expect(session.current.isBusy).toBe(true);

    await open(session, 2);
    expect(session.current.isBusy).toBe(false);
    act(() => void session.current.sendText('Quick question'));

    expect(frames(socket())).toMatchObject([{ type: 'message', text: 'Quick question' }]);
    expect(session.current.queuedMessages).toEqual([]);
    expect(lines(session)).toEqual(['user: Quick question']);
  });

  it('shows a running reply and its waiting approval again on return', async () => {
    const session = await start();
    stored[1] = [
      { id: 10, role: 'user', content: 'Hi' },
      { id: 11, role: 'assistant', content: 'Hello' },
      { id: 12, role: 'user', content: 'Mail my boss' },
      // Stored mid-reply; its frame is replayed, so it must not show twice.
      { id: 13, role: 'user', content: 'politely' },
    ];
    await open(session, 1, { running: true, user_message_id: 12 });
    expect(session.current.isBusy).toBe(true);
    const call = { call_id: 'c1', tool_id: 'mail.send', tool_name: 'send_email', args: {}, args_truncated: false };
    await emit(
      '__START__',
      'On it.',
      `__STEERED__:${JSON.stringify({ id: 'gone', mode: 'inline', text: 'politely' })}`,
      `__TOOL_EVENT__:${JSON.stringify({ ...call, phase: 'start' })}`,
      `__TOOL_APPROVAL__:${JSON.stringify({ ...call, display_name: 'Send mail', risk_level: 'high', reason: '', timeout_seconds: 300 })}`
    );

    expect(lines(session)).toEqual([
      'user: Hi',
      'assistant: Hello',
      'user: Mail my boss',
      'user: politely',
      'assistant: On it.',
    ]);
    expect(session.current.messages.at(-1)?.toolCalls?.[0].approvalRequest).toBeTruthy();
    act(() => void session.current.answerToolApproval('c1', 'approve'));
    expect(frames(socket())).toEqual([{ type: 'tool_approval', call_id: 'c1', decision: 'approve' }]);
    expect(conversationApi.get).toHaveBeenCalledTimes(1);
  });

  it('loads what was stored between opening the chat and its socket, once', async () => {
    const session = await start();
    stored[1] = [{ id: 10, role: 'user', content: 'Hi' }];
    await act(() => session.current.selectConversation(1));
    await waitFor(() => expect(socket().url).toContain('conversation_id=1'));
    stored[1] = [...stored[1], { id: 11, role: 'assistant', content: 'Hello' }, { id: 12, role: 'user', content: 'Next' }];
    await emit(
      resume({ last_message_id: 11 }),
      `__USER_MESSAGE__:${JSON.stringify({ id: null, text: 'Next' })}`,
      '__START__',
      'Yes'
    );
    await waitFor(() => expect(lines(session)).toEqual(['user: Hi', 'assistant: Hello', 'user: Next', 'assistant: Yes']));
    expect(session.current.isBusy).toBe(true);
  });

  it('leaves waiting messages with the chat they were typed in', async () => {
    const session = await start();
    await open(session, 1);
    const first = socket();
    act(() => void session.current.sendText('Long task'));
    await emit('__START__');
    act(() => void session.current.sendText('And then this'));
    const [queued] = session.current.queuedMessages;

    await open(session, 2);
    expect(session.current.queuedMessages).toEqual([]);
    expect(frames(first)[1]).toMatchObject({ type: 'message', id: queued.id, text: 'And then this' });
    expect(first.readyState).toBe(FakeWebSocket.CLOSED);

    stored[1] = [{ id: 20, role: 'user', content: 'Long task' }];
    await open(session, 1, { running: true, user_message_id: 20, queued: [{ id: queued.id, text: queued.text }] });
    expect(session.current.queuedMessages).toMatchObject([{ id: queued.id, status: 'sent' }]);
    await emit('__START__', 'Done.', '__END__');
    // The server runs it; the tab must not send it a second time.
    expect(frames(socket())).toEqual([]);
    await emit(`__USER_MESSAGE__:${JSON.stringify({ id: queued.id, text: queued.text })}`);
    expect(session.current.queuedMessages).toEqual([]);
    expect(lines(session)).toEqual(['user: Long task', 'assistant: Done.', 'user: And then this']);
  });

  it('keeps a message typed before the chat was connected for that chat', async () => {
    const session = await start();
    await act(() => session.current.selectConversation(1));
    await waitFor(() => expect(socket().url).toContain('conversation_id=1'));
    act(() => void session.current.sendText('Too early'));
    await open(session, 2);
    expect(session.current.queuedMessages).toEqual([]);
    expect(frames(socket())).toEqual([]);

    await open(session, 1);
    expect(frames(socket())).toMatchObject([{ text: 'Too early' }]);
  });

  it('tells why a reply nobody watched failed', async () => {
    const session = await start();
    await open(session, 1, { error: 'The model is not reachable.' });
    expect(session.current.connectionError).toBe('The model is not reachable.');
  });

  it('connects again when the user returns to a tab whose socket was dropped', async () => {
    const session = await start();
    await open(session, 1);
    const dropped = socket();
    act(() => dropped.close());
    expect(session.current.connectionError).toContain('Chat disconnected');
    act(() => void document.dispatchEvent(new Event('visibilitychange')));
    await waitFor(() => expect(socket()).not.toBe(dropped));
    expect(socket().url).toContain('conversation_id=1');
    expect(session.current.connectionError).toBeNull();
  });
});

describe('the main chat', () => {
  const stay = [{ id: 10, role: 'user' as const, content: 'Hi' }];
  beforeEach(() => {
    stored[7] = stay;
    vi.mocked(conversationApi.main).mockResolvedValue({ data: { id: 7 } } as never);
  });
  // Later tests start without a main chat, as the shared mock did before.
  afterEach(() => vi.mocked(conversationApi.main).mockReset());

  it('opens when the tab has no chat of its own', async () => {
    const session = await start();
    expect(socket().url).toContain('conversation_id=7');
    expect(lines(session)).toEqual(['user: Hi']);
  });

  it('takes the place of a deleted chat', async () => {
    vi.mocked(conversationApi.delete).mockResolvedValue({} as never);
    const session = await start();
    await open(session, 1);
    act(() => session.current.deleteConversation(1));
    await waitFor(() => expect(session.current.activeConversationId).toBe(7));
    expect(conversationApi.delete).toHaveBeenCalledWith(1);
  });
});

describe('a thread beside the main chat', () => {
  it('keeps its conversation and its draft to itself', async () => {
    stored[2] = [{ id: 20, role: 'user', content: 'Trains' }];
    window.sessionStorage.setItem('janus.chat.activeConversation.1', '1');
    const { result } = renderHook(() => useChatSession(), { wrapper: wrapperFor(2) });
    await waitFor(() => expect(lines(result)).toEqual(['user: Trains']));
    act(() => result.current.setDraft('only here'));
    const drafts = Object.entries({ ...window.sessionStorage }).filter(([, value]) => String(value).includes('only here'));
    expect(drafts).toHaveLength(1);
    expect(drafts[0][0]).toContain('1.thread.2');
    expect(window.sessionStorage.getItem('janus.chat.activeConversation.1')).toBe('1');
  });
});

describe('earlier messages', () => {
  const page = (from: number, count: number) =>
    Array.from({ length: count }, (_, index) => ({ id: from + index, role: 'user' as const, content: `m${from + index}` }));

  it('come in front, a page at a time, until the first one', async () => {
    stored[1] = page(31, 50);
    vi.mocked(conversationApi.earlier).mockResolvedValueOnce({ data: { messages: page(1, 30), has_earlier: false } } as never);
    const session = await start();
    await open(session, 1);
    expect(session.current.hasEarlier).toBe(true);
    await act(() => session.current.loadEarlier());
    expect(conversationApi.earlier).toHaveBeenCalledWith(1, 31);
    expect(session.current.messages).toHaveLength(80);
    expect(session.current.messages[0].content).toBe('m1');
    expect(session.current.hasEarlier).toBe(false);

    // The transcript stays bounded: what a new message pushes out can be loaded again.
    act(() => void session.current.sendText('new'));
    expect(session.current.messages).toHaveLength(80);
    expect(session.current.hasEarlier).toBe(true);
  });

  it('can be loaded after so many live messages that no shown one has an id', async () => {
    const session = await start();
    await open(session, 1);
    for (let turn = 0; turn < 30; turn += 1) {
      act(() => void session.current.sendText(`q${turn}`));
      await emit('__START__', `a${turn}`, '__END__');
    }
    expect(session.current.messages).toHaveLength(50);
    expect(session.current.messages[0].id).toBeUndefined();
    expect(session.current.hasEarlier).toBe(true);

    const all = Array.from({ length: 30 }, (_, turn) => [
      { id: 2 * turn + 1, role: 'user' as const, content: `q${turn}` },
      { id: 2 * turn + 2, role: 'assistant' as const, content: `a${turn}` },
    ]).flat();
    stored[1] = all.slice(-50);
    vi.mocked(conversationApi.earlier).mockResolvedValueOnce({
      data: { messages: all.slice(0, 10), has_earlier: false },
    } as never);
    const last = session.current.messages.at(-1);
    await act(() => session.current.loadEarlier());
    expect(conversationApi.earlier).toHaveBeenLastCalledWith(1, 11);
    expect(session.current.messages.map((message) => message.content)).toEqual(all.map((message) => message.content));
    expect(session.current.messages.at(-1)).toBe(last);
    expect(session.current.hasEarlier).toBe(false);
  });

  it('say so when they cannot be loaded, and stay away from a short chat', async () => {
    stored[1] = page(31, 50);
    vi.mocked(conversationApi.earlier).mockRejectedValueOnce(new Error('offline'));
    const session = await start();
    await open(session, 1);
    await act(() => session.current.loadEarlier());
    expect(session.current.connectionError).toBe('Failed to load earlier messages.');
    stored[2] = page(1, 3);
    await open(session, 2);
    expect(session.current.hasEarlier).toBe(false);
  });
});

describe('a question answered while the chat is still lining up', () => {
  const question = { id: 'blk_bill', version: 1, type: 'replies', title: 'Is the bill paid?', options: ['Paid', 'Later'] } as const;

  it('stays answered when the transcript the server described arrives afterwards', async () => {
    vi.spyOn(questionApi, 'answer').mockResolvedValue({ data: undefined } as never);
    stored[1] = [{ id: 10, role: 'assistant', content: 'Due Friday.', ui_blocks: [{ block_id: question.id, payload: question }] }];
    const session = await start();
    await act(() => session.current.selectConversation(1));
    await waitFor(() => expect(socket().url).toContain('conversation_id=1'));

    // The press comes before the socket said where the conversation stands.
    await act(async () => expect(await session.current.answerQuestion({ ...question, options: [...question.options] }, 0)).toBe(true));
    expect(session.current.messages[0].questionAnswers).toEqual({ blk_bill: 'Paid' });
    await emit('__CONVERSATION_ID__:1', resume({ last_message_id: 10 }));

    expect(session.current.messages.find((message) => message.id === 10)?.questionAnswers).toEqual({ blk_bill: 'Paid' });
  });
});
