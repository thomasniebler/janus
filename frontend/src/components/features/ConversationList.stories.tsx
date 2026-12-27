import type { Meta, StoryObj } from '@storybook/react';

import { expect, userEvent, within } from 'storybook/test';

import type { ConversationSummary } from '../../types';
import { chatThread, mainChat } from '../../test/chatFixtures';
import { ConversationList } from './ConversationList';

const conversation = (id: number, title: string): ConversationSummary => ({
  id,
  title,
  created_at: '2026-11-30T09:00:00Z',
  updated_at: '2026-11-30T09:00:00Z',
  origin: 'user',
  unread: false,
  activity: null,
});

const meta = {
  title: 'Features/ConversationList',
  component: ConversationList,
  args: {
    conversations: [
      mainChat,
      chatThread({ id: 3, title: 'Weekly review', origin: 'janus', unread: true }),
      conversation(2, 'Tax documents'),
      conversation(1, 'Trip to Hamburg'),
    ],
    activeConversationId: 2,
    deletingConversationId: null,
    displayTitle: (conv: ConversationSummary) => conv.title ?? 'Untitled',
    onSelect: () => {},
    onDelete: () => {},
  },
  decorators: [
    (Story) => (
      <div className="w-[220px]">
        <Story />
      </div>
    ),
  ],
} satisfies Meta<typeof ConversationList>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A thread Janus opened by itself is listed like any other; chats from before the main chat are folded. */
export const FullPage: Story = {};

/** The row opened. */
export const EarlierChatsOpen: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    if (!canvas.queryByText('Trip to Hamburg')) await userEvent.click(canvas.getByRole('button', { name: /Earlier chats/ }));
    await expect(canvas.getByText('Trip to Hamburg')).toBeInTheDocument();
  },
};

export const Empty: Story = { args: { conversations: [], activeConversationId: null } };

/** Chats run independently: one works, one waits for the user, one has a reply nobody has seen. */
export const Busy: Story = {
  args: {
    conversations: [
      mainChat,
      chatThread({ id: 4, title: 'Plan the offsite', state: 'running', activity: 'running' }),
      chatThread({ id: 3, title: 'Answer the landlord', state: 'approval', activity: 'approval' }),
      chatThread({ id: 2, title: 'Tax documents', unread: true }),
      chatThread({ id: 5, title: 'Trip to Hamburg' }),
    ],
    activeConversationId: 5,
  },
};

export const Deleting: Story = { args: { activeConversationId: 3, deletingConversationId: 3 } };

/** The main chat on top, its threads below it, and what is done or from before folded away. */
export const MainChatWithThreads: Story = {
  args: {
    activeConversationId: 1,
    conversations: [
      mainChat,
      chatThread({ state: 'running', activity: 'running' }),
      chatThread({ id: 3, title: 'Gift for Ada', state: 'approval', activity: 'approval' }),
      chatThread({ id: 4, title: 'Electricity tariff', unread: true }),
      chatThread({ id: 5, title: 'Dentist', state: 'done', done_at: '2026-12-25T10:00:00Z' }),
      conversation(6, 'Tax documents'),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole('group', { name: 'Threads' })).toHaveTextContent('Gift for Ada');
    await expect(canvas.getByRole('button', { name: /^Done/ })).toBeInTheDocument();
  },
};
