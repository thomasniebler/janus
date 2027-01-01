import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { GroupedKnowledge } from './GroupedKnowledge';
import { groupedOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/GroupedKnowledge',
  component: GroupedKnowledge,
  decorators: [
    (Story) => (
      <QueryClientProvider client={new QueryClient()}>
        <Story />
      </QueryClientProvider>
    ),
  ],
  args: { groups: groupedOverview.groups, entries: groupedOverview.knowledge.filter((entry) => !entry.put_away), open: null, onOpen: fn() },
} satisfies Meta<typeof GroupedKnowledge>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Folded: Story = {};

/** The group of what is open is unfolded. */
export const WithAnOpenEntry: Story = { args: { open: { kind: 'entry', id: 93 } } };
