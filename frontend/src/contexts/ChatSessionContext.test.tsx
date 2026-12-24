import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { conversationApi } from '../api';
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

const wrapper = ({ children }: { children: ReactNode }) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <ChatSessionProvider userId={1}>{children}</ChatSessionProvider>
  </QueryClientProvider>
);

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
