import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { delegatedTasksApi } from '../../lib/delegatedTasks';
import { chatThread, mainChat, withStillChat } from '../../test/chatFixtures';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { ChatPanel } from './ChatPanel';

const thread = chatThread();
const interrupted = chatThread({ id: 3, title: 'Gift for Ada', state: 'interrupted', preview: null });

const meta: Meta<typeof ChatPanel> = {
  title: 'Features/ChatPanel',
  component: ChatPanel,
  args: { className: 'h-[32rem] max-w-2xl', characterName: 'Janus', conversations: [mainChat, thread, interrupted] },
};

export default meta;
type Story = StoryObj<typeof ChatPanel>;

const shared = [withQueryData(), withApiOverride(delegatedTasksApi, 'list', () => neverResolving()), (Story: () => ReactNode) => <MemoryRouter>{Story()}</MemoryRouter>];
const messages = [
  { id: 1, role: 'user' as const, content: 'Which train is fastest?', createdAt: '2026-12-26T09:00:00Z' },
  { id: 2, role: 'assistant' as const, content: 'The 9:06, 2:15 h.', createdAt: '2026-12-26T09:00:04Z' },
];

export const MainChat: Story = { decorators: [withStillChat({ messages }), ...shared] };

export const Thread: Story = { decorators: [withStillChat({ messages, activeConversationId: thread.id }), ...shared] };

export const ThreadBesideTheMainChat: Story = {
  args: { onClosePane: fn() },
  decorators: [withStillChat({ messages, activeConversationId: thread.id }), ...shared],
};

/** Nothing works on the last message any more, for example after a restart. */
export const InterruptedThread: Story = {
  decorators: [withStillChat({ messages: messages.slice(0, 1), activeConversationId: interrupted.id }), ...shared],
};

export const Disconnected: Story = {
  decorators: [withStillChat({ messages, connectionError: 'Chat disconnected. Reconnect to continue.' }), ...shared],
};
