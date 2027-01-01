import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { homeOverview, overviewEntry } from './topicFixtures';
import { TopicsPanel } from './TopicsPanel';

const meta = {
  title: 'Features/Topics/TopicsPanel',
  component: TopicsPanel,
  args: {
    overview: homeOverview,
    open: { kind: 'topic', id: 1 },
    onOpen: fn(),
    view: 'topics',
    onView: fn(),
    query: '',
    onQuery: fn(),
    unfolded: 'active',
    onUnfold: fn(),
    onConfirm: fn(),
  },
  decorators: [withQueryData((client) => client.setQueryData(['wiki-pages', 'insurance'], []))],
} satisfies Meta<typeof TopicsPanel>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Topics: Story = {};

/** Watched topics wait for a confirmation. */
export const Watching: Story = { args: { unfolded: 'candidate' } };

export const Knowledge: Story = { args: { view: 'knowledge', open: null } };

/** A long list shows its first rows and grows in steps. */
export const LongKnowledge: Story = {
  args: {
    view: 'knowledge',
    open: null,
    overview: { ...homeOverview, topics: [], knowledge: Array.from({ length: 60 }, (_, index) => overviewEntry({ id: index + 1, title: `Concept ${index + 1}` })) },
  },
};

/** One search covers both lists. */
export const Searching: Story = { args: { query: 'insurance' } };

export const Empty: Story = { args: { overview: { topics: [], knowledge: [], groups: [], group_suggestions: [] }, open: null } };
