import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';
import { fn } from 'storybook/test';

import { email, sentMail } from './dayFixtures';
import { DayWaitingCard } from './DayWaitingCard';

const meta = {
  title: 'Features/Day/DayWaitingCard',
  component: DayWaitingCard,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
  args: {
    waiting: {
      for_me: [email(1, 'Dr. White <practice@example.org>', 'Your appointment on Monday')],
      for_them: [sentMail(7, 'Quote for the roof', { recipients: 'roofer@example.org', snippet: 'Could you send the quote this week?' })],
    },
    onSkip: fn(),
    onStopWaiting: fn(),
    now: new Date('2026-12-31T09:00:00Z'),
  },
} satisfies Meta<typeof DayWaitingCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const BothDirections: Story = {};
export const OnlyAnswersOwed: Story = { args: { waiting: { for_me: meta.args.waiting.for_me, for_them: [] } } };
export const OnlyWaitingForOthers: Story = { args: { waiting: { for_me: [], for_them: meta.args.waiting.for_them } } };
export const Busy: Story = { args: { disabled: true } };
