import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { ProviderCalendars } from './ProviderCalendars';

const calendars = [
  { id: 'primary', summary: 'Personal', primary: true, access_role: 'owner', selected: true },
  { id: 'team', summary: 'Team holidays', primary: false, access_role: 'reader', selected: false },
];

const meta = {
  title: 'Features/Planner/ProviderCalendars',
  component: ProviderCalendars,
  decorators: [
    withQueryData((client) => {
      client.setQueryData(['google-calendars'], calendars);
      client.setQueryData(['outlook-calendars'], calendars);
      client.setQueryData(['planner-accounts'], []);
    }),
  ],
} satisfies Meta<typeof ProviderCalendars>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Google: Story = { args: { provider: 'google' } };
export const Outlook: Story = { args: { provider: 'microsoft' } };
