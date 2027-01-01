import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { KnowledgeList } from './KnowledgeList';
import { homeOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/KnowledgeList',
  component: KnowledgeList,
  args: { entries: homeOverview.knowledge, open: { kind: 'entry', id: 90 }, onOpen: fn() },
} satisfies Meta<typeof KnowledgeList>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Mixed: Story = {};

export const Empty: Story = { args: { entries: [], open: null } };
