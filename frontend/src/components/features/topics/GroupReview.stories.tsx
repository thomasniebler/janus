import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { GroupReview } from './GroupReview';
import { groupedOverview, suggestedOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/GroupReview',
  component: GroupReview,
  decorators: [
    (Story) => (
      <QueryClientProvider client={new QueryClient()}>
        <Story />
      </QueryClientProvider>
    ),
  ],
  args: { overview: suggestedOverview, onLeave: fn() },
} satisfies Meta<typeof GroupReview>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Suggested: Story = {};

/** One of the names is a group already. */
export const JoinsAGroup: Story = { args: { overview: { ...suggestedOverview, groups: groupedOverview.groups.slice(0, 1) } } };

export const AllAnswered: Story = { args: { overview: groupedOverview } };
