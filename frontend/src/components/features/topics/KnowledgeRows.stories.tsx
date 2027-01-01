import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { KnowledgeRows } from './KnowledgeRows';
import { homeOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/KnowledgeRows',
  component: KnowledgeRows,
  args: { label: 'Knowledge', entries: homeOverview.knowledge, open: { kind: 'entry', id: 90 }, onOpen: fn() },
} satisfies Meta<typeof KnowledgeRows>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Short: Story = {};
