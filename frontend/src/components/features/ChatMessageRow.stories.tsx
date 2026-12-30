import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { withStillChat } from '../../test/chatFixtures';
import { ChatMessageRow } from './ChatMessageRow';

const meta: Meta<typeof ChatMessageRow> = {
  title: 'Features/ChatMessageRow',
  component: ChatMessageRow,
  args: { isActive: false },
  decorators: [withStillChat()],
};

export default meta;
type Story = StoryObj<typeof ChatMessageRow>;

export const FromTheUser: Story = { args: { message: { role: 'user', content: 'Which train is fastest?' } } };

/** A file alone is a message too. */
export const WithADocument: Story = {
  args: {
    message: {
      role: 'user',
      content: '',
      attachments: [{ id: 'a', kind: 'document', name: 'tickets.pdf', mime_type: 'application/pdf', size_bytes: 1200 }],
    },
  },
};

/** In the main chat a message of the user can become a thread. */
export const CanBecomeAThread: Story = {
  args: { message: { role: 'user', content: 'Which train is fastest?' }, onContinueInThread: fn() },
  play: async ({ args, canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Continue in a thread' }));
    await expect(args.onContinueInThread).toHaveBeenCalledWith({ text: 'Which train is fastest?', attachments: undefined });
  },
};

export const FromJanus: Story = {
  args: { message: { role: 'assistant', content: 'The **9:06** is direct and takes 2:15 h.' } },
};

export const BeforeTheFirstWord: Story = { args: { message: { role: 'assistant', content: '' }, isActive: true } };

export const RunningATool: Story = {
  args: { message: { role: 'assistant', content: 'I am looking it up.' }, isActive: true },
  decorators: [withStillChat({ isChatting: true, activeToolCalls: ['web_search'] })],
};
