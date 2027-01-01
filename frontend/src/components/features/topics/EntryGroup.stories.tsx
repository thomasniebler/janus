import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';

import { EntryGroup } from './EntryGroup';
import { groupedOverview, overviewEntry } from './topicFixtures';

const meta = {
  title: 'Features/Topics/EntryGroup',
  component: EntryGroup,
  decorators: [
    (Story) => (
      <QueryClientProvider client={new QueryClient()}>
        <Story />
      </QueryClientProvider>
    ),
  ],
  args: { groups: groupedOverview.groups, entry: { ...overviewEntry({ id: 92, title: 'Clara Peters' }), id: 92 } },
} satisfies Meta<typeof EntryGroup>;

export default meta;
type Story = StoryObj<typeof meta>;

export const WithoutGroup: Story = {};

export const InAGroup: Story = { args: { entry: { ...overviewEntry({ id: 90, title: 'Heat pump X2', group_id: 1 }), id: 90 } } };

export const PutAway: Story = { args: { entry: { ...overviewEntry({ id: 94, title: 'Newsletter team', put_away: true }), id: 94 } } };
