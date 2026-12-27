import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { email } from '../now/nowFixtures';
import { DayMailCard } from './DayMailCard';

const meta = {
  title: 'Features/Day/DayMailCard',
  component: DayMailCard,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
  args: {
    emails: [email(1, 'Dr. White <practice@example.org>', 'Your appointment on Monday'), email(2, 'City Power <bills@example.org>', 'Your December bill')],
    isError: false,
  },
} satisfies Meta<typeof DayMailCard>;

export default meta;
type Story = StoryObj<typeof meta>;

export const TwoMails: Story = {};
export const NoMail: Story = { args: { emails: [] } };
export const Failed: Story = { args: { emails: undefined, isError: true } };
