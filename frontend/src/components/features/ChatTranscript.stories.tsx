import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, within } from 'storybook/test';

import type { ChatMessage } from '../../contexts/chatSession';
import { chatThread, mainChat, passedOn, questionRow, threadReport, withStillChat } from '../../test/chatFixtures';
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
    label: 'Conversation history',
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
