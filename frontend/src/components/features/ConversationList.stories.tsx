import type { Meta, StoryObj } from '@storybook/react';

import type { ConversationSummary } from '../../types';
import { ConversationList } from './ConversationList';

const conversation = (id: number, title: string, origin: 'user' | 'janus' = 'user', unread = false): ConversationSummary => ({
  id,
  title,
  created_at: '2026-11-30T09:00:00Z',
  updated_at: '2026-11-30T09:00:00Z',
  origin,
  unread,
});

const meta = {
  title: 'Features/ConversationList',
  component: ConversationList,
  args: {
    variant: 'fullPage',
    conversations: [
      conversation(3, 'Weekly review', 'janus', true),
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

export const FullPage: Story = {};

export const CompactSidebar: Story = { args: { variant: 'compactSidebar' } };

export const Empty: Story = { args: { conversations: [], activeConversationId: null } };

export const Deleting: Story = { args: { deletingConversationId: 2 } };
