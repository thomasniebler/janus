import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { homeOverview } from './topicFixtures';
import { TopicList } from './TopicList';

const meta = {
  title: 'Features/Topics/TopicList',
  component: TopicList,
  args: { overview: homeOverview, open: null, onOpen: fn(), onConfirm: fn(), unfolded: 'active', onUnfold: fn() },
} satisfies Meta<typeof TopicList>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Running: Story = {};

/** The open topic shows what belongs to it. */
export const OneOpen: Story = { args: { open: { kind: 'topic', id: 1 } } };

export const EverythingUnfolded: Story = { args: { unfolded: 'all' } };

export const Empty: Story = { args: { overview: { topics: [], knowledge: [], groups: [], group_suggestions: [] } } };
