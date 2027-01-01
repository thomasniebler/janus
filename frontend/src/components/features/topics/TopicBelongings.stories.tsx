import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { withQueryData } from '../../../test/storybookQueryClient';
import { EntryTopics, TopicBelongings } from './TopicBelongings';
import { homeOverview, kitchenContents, overviewEntry } from './topicFixtures';
import { topicContentsQueryKey } from './topicLinks';

const meta = {
  title: 'Features/Topics/TopicBelongings',
  component: TopicBelongings,
  args: { overview: homeOverview, topicId: 1, onOpenTopic: fn(), onOpenEntry: fn() },
  decorators: [withQueryData((client) => client.setQueryData(topicContentsQueryKey(1), kitchenContents))],
} satisfies Meta<typeof TopicBelongings>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Linked knowledge, and what the topic's mail mentions often. */
export const OfATopic: Story = {};

/** The topics a knowledge entry came up in, a finished one too. */
export const OfAnEntry: Story = {
  render: (args) => <EntryTopics overview={args.overview} onOpenTopic={args.onOpenTopic} entry={{ ...overviewEntry({ id: 93, title: 'Travel insurance', topic_ids: [1, 7] }), id: 93 }} />,
};
