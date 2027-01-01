import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';
import type { SkillSuggestion } from '../../skillSuggestionsApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { SkillSuggestions, SkillSuggestionThreshold } from './SkillSuggestions';
import { skillSuggestion } from './skillSuggestionFixtures';

const seed = (data: SkillSuggestion[]) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['skill-suggestions', 'list'], data);
  queryClient.setQueryData(['skill-suggestions', 'settings'], 5);
};

const meta = {
  title: 'Features/SkillSuggestions',
  component: SkillSuggestions,
  args: { onChange: fn() },
} satisfies Meta<typeof SkillSuggestions>;

export default meta;

type Story = StoryObj<typeof meta>;

/** One finished skill. */
export const OneSuggestion: Story = { decorators: [withQueryData(seed([skillSuggestion()]))] };

/** A new skill, and a new version of one in the library. */
export const NewAndExtended: Story = {
  decorators: [
    withQueryData(
      seed([skillSuggestion(), skillSuggestion({ id: 8, goal: 'Answer meeting invitations', name: 'meeting-replies', extends_skill_id: 4, chats: 5 })])
    ),
  ],
};

/** Nothing worth suggesting: the card is not shown at all. */
export const NoSuggestions: Story = { decorators: [withQueryData(seed([]))] };

/** How often is enough. */
export const Threshold: Story = { decorators: [withQueryData(seed([]))], render: () => <SkillSuggestionThreshold /> };
