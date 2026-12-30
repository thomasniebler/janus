import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { chatThread, workSteps } from '../../test/chatFixtures';
import { ThreadCard } from './ThreadCard';

const meta: Meta<typeof ThreadCard> = {
  title: 'Features/ThreadCard',
  component: ThreadCard,
  args: { thread: chatThread(), title: 'Train to Hamburg', onOpen: fn() },
  decorators: [
    (Story) => (
      <div className="max-w-md">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof ThreadCard>;

export const Answered: Story = {
  play: async ({ args, canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Open thread Train to Hamburg, Answered' }));
    await expect(args.onOpen).toHaveBeenCalled();
  },
};

export const NewReply: Story = { args: { thread: chatThread({ unread: true }) } };

export const Working: Story = { args: { thread: chatThread({ state: 'running', preview: null }) } };

/** The approach and the steps show while there is work left; the current one turns. */
export const WorkingThroughSteps: Story = {
  args: { thread: chatThread({ state: 'running', preview: null, work_steps: workSteps }) },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText('Compare prices')).toBeVisible();
  },
};

/** Four threads work already; this one starts when one of them ends. */
export const WaitingToStart: Story = { args: { thread: chatThread({ state: 'waiting', preview: null }) } };

/** The card only leads there: the approval itself is given in the thread. */
export const NeedsApproval: Story = { args: { thread: chatThread({ state: 'approval' }) } };

export const Interrupted: Story = { args: { thread: chatThread({ state: 'interrupted' }) } };

export const Done: Story = { args: { thread: chatThread({ state: 'done', done_at: '2026-12-26T10:00:00Z' }) } };

/** Shown beside the main chat right now. */
export const OpenBeside: Story = { args: { isOpen: true } };
