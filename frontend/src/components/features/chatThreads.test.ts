import { describe, expect, it } from 'vitest';

import type { ChatMessage } from '../../contexts/chatSession';
import { chatThread } from '../../test/chatFixtures';
import { placeThreadCards, threadStateLabel } from './chatThreads';
import { conversationTitle } from './conversationTitle';

const message = (minute: number, overrides: Partial<ChatMessage> = {}): ChatMessage => ({
  role: 'user',
  content: 'Hi',
  createdAt: `2026-12-26T09:0${minute}:00Z`,
  ...overrides,
});
const starting = (minute: number, ...results: string[]) =>
  message(minute, {
    role: 'assistant',
    toolCalls: results.map((result_preview, index) => ({
      call_id: `run-${index}`,
      tool_id: 'threads',
      tool_name: 'start_thread',
      phase: 'end',
      args: {},
      args_truncated: false,
      result_preview,
      result_truncated: false,
      duration_ms: 1,
    })) as ChatMessage['toolCalls'],
  });
const placed = (messages: ChatMessage[], ...threads: Parameters<typeof chatThread>[0][]) =>
  [...placeThreadCards(messages, threads.map(chatThread))].map(([index, list]) => [index, list.map((thread) => thread.id)]);

describe('placeThreadCards', () => {
  it('puts what Janus started under the reply that did, whatever the times say', () => {
    const messages = [message(1), starting(2, '{"thread_id": 5}', '{"thread_id": 6}'), message(3)];
    const late = { brief: 'Do it', created_at: '2026-12-26T09:08:00Z' };
    expect(placed(messages, { id: 6, ...late }, { id: 5, ...late })).toEqual([[1, [5, 6]]]);
  });

  it('puts what the user started after what was said by then', () => {
    const messages = [message(1), message(3), message(5)];
    expect(placed(messages, { id: 5, created_at: '2026-12-26T09:04:00Z' })).toEqual([[1, [5]]]);
    expect(placed(messages, { id: 5, created_at: '2026-12-26T09:09:00Z' })).toEqual([[2, [5]]]);
  });

  it('shows no card for a thread older than the loaded messages, and all of them in an empty chat', () => {
    expect(placed([message(3)], { id: 5, created_at: '2026-12-26T09:01:00Z' })).toEqual([]);
    expect(placed([message(3)], { id: 5, brief: 'Do it' })).toEqual([]);
    expect(placed([], { id: 5 }, { id: 6 })).toEqual([[-1, [5, 6]]]);
  });

  it('ignores a refused or unreadable start', () => {
    expect(placed([starting(2, 'Too many threads.', '{"error": "no"}')], { id: 5, brief: 'Do it' })).toEqual([]);
  });
});

describe('what a thread is called', () => {
  it('names each state', () => {
    const labels = (['running', 'waiting', 'approval', 'interrupted', 'done', 'empty', 'open'] as const).map((state) =>
      threadStateLabel(chatThread({ state }))
    );
    expect(labels).toEqual([
      'Working…',
      'Waiting to start',
      'Needs your approval',
      'Interrupted',
      'Done',
      'No messages yet',
      'Answered',
    ]);
    expect(threadStateLabel(chatThread({ unread: true }))).toBe('New reply');
  });

  it('falls back to "New thread" or its date', () => {
    expect(conversationTitle(chatThread({ title: null, state: 'empty' }))).toBe('New thread');
    expect(conversationTitle(chatThread({ title: ' ', state: 'open' }))).toMatch(/2026/);
  });
});
