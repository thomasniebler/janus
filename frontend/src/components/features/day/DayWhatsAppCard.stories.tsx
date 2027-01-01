import type { Meta, StoryObj } from '@storybook/react';

import { whatsappMessage } from './dayFixtures';
import { DayWhatsAppCard } from './DayWhatsAppCard';

const meta = {
  title: 'Features/Day/DayWhatsAppCard',
  component: DayWhatsAppCard,
} satisfies Meta<typeof DayWhatsAppCard>;

export default meta;

type Story = StoryObj<typeof meta>;

export const Messages: Story = {
  args: {
    messages: [
      whatsappMessage(1, 'Standup moved to 10:15', { sender_display_name: 'Grace Hopper', priority: 'important' }),
      whatsappMessage(2, 'Yes, 3pm works.', { direction: 'outgoing' }),
      whatsappMessage(3, 'A long message that goes on about the weekend plans and who brings what to the barbecue on Saturday.'),
    ],
  },
};

/** Without messages the card is not drawn at all. */
export const NoMessages: Story = { args: { messages: [] } };
