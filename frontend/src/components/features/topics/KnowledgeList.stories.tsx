import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { KnowledgeList } from './KnowledgeList';
import { groupedOverview, homeOverview, suggestedOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/KnowledgeList',
  component: KnowledgeList,
  args: { overview: homeOverview, open: { kind: 'entry', id: 90 }, onOpen: fn(), onReview: fn() },
} satisfies Meta<typeof KnowledgeList>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Ungrouped: Story = {};

/** Janus offers to sort the list. */
export const WithSuggestions: Story = { args: { overview: suggestedOverview } };

export const Grouped: Story = { args: { overview: groupedOverview } };

export const Empty: Story = { args: { overview: { ...homeOverview, knowledge: [] }, open: null } };
