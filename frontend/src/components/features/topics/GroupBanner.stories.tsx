import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';

import { GroupBanner } from './GroupBanner';
import { suggestedOverview } from './topicFixtures';

const meta = {
  title: 'Features/Topics/GroupBanner',
  component: GroupBanner,
  args: { suggestions: suggestedOverview.group_suggestions, onReview: fn() },
} satisfies Meta<typeof GroupBanner>;

export default meta;
type Story = StoryObj<typeof meta>;

export const GroupsAndPuttingAway: Story = {};

export const OnlyPuttingAway: Story = { args: { suggestions: suggestedOverview.group_suggestions.slice(2) } };
