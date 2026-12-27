import type { Meta, StoryObj } from '@storybook/react';

import { SuggestionRow } from './SuggestionRow';
import { suggestion } from './dayFixtures';

const meta = {
  title: 'Features/Day/SuggestionRow',
  component: SuggestionRow,
  args: {
    suggestion: suggestion(1, 'Pay the electricity bill', { due_at: '2026-12-31T16:00:00', source_email_sender: 'City Power', reason: 'Due on Friday' }),
    onAnswer: () => undefined,
  },
} satisfies Meta<typeof SuggestionRow>;

export default meta;
type Story = StoryObj<typeof meta>;

export const NewTask: Story = {};

export const ChangeUnderItsEvent: Story = {
  args: {
    suggestion: suggestion(2, 'Dentist', { suggestion_type: 'event_update', start_time: '2026-12-28T10:30:00', reason: 'The practice offers 11:30' }),
    eventTitle: 'Dentist',
  },
};

export const Answering: Story = { args: { disabled: true } };
