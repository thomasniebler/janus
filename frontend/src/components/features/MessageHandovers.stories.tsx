import type { Meta, StoryObj } from '@storybook/react';

import { chatThread, withStillChat } from '../../test/chatFixtures';
import { withQueryData } from '../../test/storybookQueryClient';
import { MessageHandovers } from './MessageHandovers';

const conversations = [chatThread({ title: 'Weekend in Vienna' }), chatThread({ id: 3, title: 'Tax papers' })];
const hotel = { id: 11, thread_id: 2, text: 'Take the hotel with breakfast.' };

const meta: Meta<typeof MessageHandovers> = {
  title: 'Features/MessageHandovers',
  component: MessageHandovers,
  args: { conversations, handovers: [hotel] },
  decorators: [withStillChat(), withQueryData()],
};

export default meta;
type Story = StoryObj<typeof MessageHandovers>;

export const OneThread: Story = {};

/** A message about two things went into two threads. */
export const TwoThreads: Story = {
  args: { handovers: [hotel, { id: 12, thread_id: 3, text: 'The receipt is in my mail.' }] },
};
