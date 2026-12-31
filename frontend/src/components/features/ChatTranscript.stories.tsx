import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, within } from 'storybook/test';

import type { ChatMessage } from '../../contexts/chatSession';
import { chatThread, mainChat, passedOn, questionRow, threadReport, withStillChat } from '../../test/chatFixtures';
import { chatVisit } from '../../lib/chatVisit';
import { withQueryData } from '../../test/storybookQueryClient';
import { ChatTranscript } from './ChatTranscript';

const started = (threadId: number) => ({
  call_id: `run-${threadId}`,
  tool_id: 'threads',
  tool_name: 'start_thread',
  phase: 'end' as const,
  args: { title: 'Train to Hamburg' },
  args_truncated: false,
  result_preview: JSON.stringify({ thread_id: threadId }),
  result_truncated: false,
  duration_ms: 12,
});

const messages: ChatMessage[] = [
  { id: 1, role: 'user', content: 'Plan my trip to Hamburg, please.', createdAt: '2026-12-26T09:00:00Z' },
  {
    id: 2,
    role: 'assistant',
    content: 'I started a thread for the train.',
    createdAt: '2026-12-26T09:00:10Z',
    toolCalls: [started(2)],
  },
  { id: 3, role: 'user', content: 'And what is on today?', createdAt: '2026-12-26T09:05:00Z' },
  { id: 4, role: 'assistant', content: 'Nothing before two.', createdAt: '2026-12-26T09:05:05Z' },
];
const thread = chatThread({ brief: 'Find trains to Hamburg.', state: 'running', preview: null });

const meta: Meta<typeof ChatTranscript> = {
  title: 'Features/ChatTranscript',
  component: ChatTranscript,
  args: {
    label: 'Chat history',
    conversation: mainChat,
    conversations: [mainChat, thread],
    onContinueInThread: fn(),
  },
  decorators: [
    (Story) => (
      <div className="flex h-[28rem] max-w-xl flex-col">
        <Story />
      </div>
    ),
    withQueryData((queryClient) => queryClient.setQueryData(['waiting'], { items: [], tidying: [] })),
  ],
};

export default meta;
type Story = StoryObj<typeof ChatTranscript>;

/** A thread's card stands under the reply that started it. */
export const MainChatWithThread: Story = {
  decorators: [withStillChat({ messages })],
  play: async ({ canvasElement }) => {
    const card = within(canvasElement).getByTestId('thread-card');
    const next = within(canvasElement).getByText('And what is on today?');
    await expect(card.compareDocumentPosition(next) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  },
};

/** What Janus asks by itself stands in the main chat like any other message, with its buttons. */
export const JanusAsksByItself: Story = {
  args: {
    conversations: [
      mainChat,
      chatThread({
        id: 3,
        title: 'Electricity bill',
        origin: 'janus',
        unread: true,
        report: threadReport({ created_at: '2026-12-26T09:09:00Z', ui_blocks: [questionRow()] }),
      }),
    ],
  },
  decorators: [withStillChat({ messages })],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole('button', { name: 'Yes, paid' })).toBeEnabled();
  },
};

/** A message about two subjects: each part went into its thread. */
export const PassedOnToThreads: Story = {
  args: { conversations: [mainChat, thread, chatThread({ id: 3, title: 'Tax papers' })] },
  decorators: [
    withStillChat({
      messages: [
        { id: 1, role: 'user', content: 'Take the 9:06. And the receipt is in my mail.' },
        { id: 2, role: 'assistant', content: 'Both are passed on.', toolCalls: [passedOn(11), passedOn(12)] },
      ],
    }),
    withQueryData((queryClient) =>
      queryClient.setQueryData(['conversations', 'handovers'], [
        { id: 11, thread_id: 2, text: 'Take the 9:06.' },
        { id: 12, thread_id: 3, text: 'And the receipt is in my mail.' },
      ])
    ),
  ],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByTestId('handover')).toHaveLength(2);
  },
};

export const MainChatEmpty: Story = { args: { conversations: [mainChat] }, decorators: [withStillChat()] };

export const ThreadEmpty: Story = {
  args: { conversation: chatThread({ title: null, state: 'empty', preview: null }) },
  decorators: [withStillChat({ activeConversationId: 2 })],
};

export const OlderMessagesOnTheServer: Story = { decorators: [withStillChat({ messages, hasEarlier: true })] };

const longChat: ChatMessage[] = Array.from({ length: 16 }, (_, index) => ({
  id: index + 1,
  role: index % 2 ? 'assistant' : 'user',
  content: index % 2 ? `Answer ${(index + 1) / 2}` : `Question ${index / 2 + 1}`,
  createdAt: new Date(Date.UTC(2026, 11, 26, 9, index)).toISOString(),
}));

/**
 * The main chat opens short: finished work as lines, a few messages, and a line where the part
 * begins that came in since the last look. A done thread the user has seen is one line in its place.
 */
export const OpensAtWhatIsNew: Story = {
  args: {
    conversation: { ...mainChat, seen_at: '2026-12-26T09:11:30Z' },
    conversations: [
      mainChat,
      chatThread({ id: 4, title: 'Compare winter tyres', state: 'done', done_at: '2026-12-26T09:09:40Z', created_at: '2026-12-26T09:09:30Z', preview: 'Contact 7, 412 € with fitting' }),
      chatThread({ id: 5, title: 'Sort the receipts', state: 'done', done_at: '2026-12-20T09:00:00Z', created_at: '2026-12-20T08:00:00Z' }),
    ],
  },
  decorators: [
    withStillChat({ messages: longChat }),
    withQueryData((queryClient) =>
      queryClient.setQueryData(['conversations', 'episodes'], [
        { id: 1, kind: 'section', title: 'Renew the passport', result: 'new one valid until 2036', happened_at: '2026-12-04T10:00:00Z', thread_id: null, first_message_id: 1, last_message_id: 2, fade: 0.8, fades_at: '2027-01-03T10:00:00Z' },
        { id: 2, kind: 'thread', title: 'Sort the receipts', result: '38 sorted, two without a date', happened_at: '2026-12-20T09:00:00Z', thread_id: 5, first_message_id: null, last_message_id: null, fade: 0.2, fades_at: '2027-01-19T09:00:00Z' },
      ])
    ),
  ],
  beforeEach: () => {
    chatVisit.reset();
    return () => chatVisit.reset();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await canvas.findByRole('separator', { name: /^2 new since/ })).toBeVisible();
    await expect(canvas.queryByText('Question 4')).toBeNull(); // further up than the few that are kept
    await expect(canvas.getByText('Question 5')).toBeVisible();
    await expect(canvas.getAllByTestId('finished-line')).toHaveLength(3);
    await expect(canvas.getByRole('button', { name: 'Show earlier messages' })).toBeVisible();
  },
};
