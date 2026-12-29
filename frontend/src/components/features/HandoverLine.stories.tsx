import type { Meta, StoryObj } from '@storybook/react';
import { expect, fn, userEvent, within } from 'storybook/test';

import { chatThread } from '../../test/chatFixtures';
import { HandoverLine } from './HandoverLine';

const meta: Meta<typeof HandoverLine> = {
  title: 'Features/HandoverLine',
  component: HandoverLine,
  args: {
    thread: chatThread({ title: 'Weekend in Vienna' }),
    others: [chatThread({ id: 3, title: 'Tax papers' })],
    part: 'Take the hotel with breakfast.',
    onOpen: fn(),
    onMove: fn(),
  },
  decorators: [
    (Story) => (
      <div className="flex h-64 max-w-md flex-col items-end">
        <Story />
      </div>
    ),
  ],
};

export default meta;
type Story = StoryObj<typeof HandoverLine>;

export const PassedOn: Story = {};

export const Moving: Story = {
  play: async ({ args, canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole('button', { name: 'Move from Weekend in Vienna' }));
    await expect(canvas.getByRole('button', { name: 'New thread' })).toBeVisible();
    await userEvent.click(canvas.getByRole('button', { name: 'Tax papers' }));
    await expect(args.onMove).toHaveBeenCalledWith({ threadId: 3 });
  },
};

export const MenuOpen: Story = {
  play: async ({ canvasElement }) => {
    await userEvent.click(within(canvasElement).getByRole('button', { name: 'Move from Weekend in Vienna' }));
  },
};

export const LongTitle: Story = {
  args: { thread: chatThread({ title: 'A weekend in Vienna with the whole family, the train and a hotel near the centre' }) },
};

export const NotMoved: Story = { args: { hasFailed: true } };
