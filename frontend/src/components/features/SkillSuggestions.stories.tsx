import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { fn } from 'storybook/test';
import type { SkillSuggestion } from '../../skillSuggestionsApi';
import { withQueryData } from '../../test/storybookQueryClient';
import { SkillSuggestions } from './SkillSuggestions';

const suggestions: SkillSuggestion[] = [
  {
    key: 'a',
    tools: ['search_mail', 'read_email', 'create_task'],
    optional: [false, false, true],
    turns: 9,
    chats: 7,
    examples: ['Invoices from ACME', 'Travel receipts', 'Contract renewal'],
    requests: ['Make tasks from the new invoices', 'Anything to pay this week?'],
    intent: 'Turn incoming invoices into planner tasks',
    extends: null,
    brief: 'Goal (as Janus understood it): Turn incoming invoices into planner tasks. ...',
  },
  {
    key: 'b',
    tools: ['list_events', 'draft_reply', 'send_reply'],
    optional: [false, false, false],
    turns: 5,
    chats: 5,
    examples: ['Meeting reschedule'],
    requests: ['Move my 3pm and tell them'],
    intent: null,
    extends: { id: 4, name: 'meeting-replies' },
    brief: '...',
  },
];

const seed = (data: SkillSuggestion[]) => (queryClient: QueryClient) => {
  queryClient.setQueryData(['skill-suggestions'], data);
};

const meta = {
  title: 'Features/SkillSuggestions',
  component: SkillSuggestions,
  args: { onDraft: fn(), onExtend: fn() },
} satisfies Meta<typeof SkillSuggestions>;

export default meta;

type Story = StoryObj<typeof meta>;

/** A new routine with its goal and an optional last step, and one that extends a library skill (goal not written yet). */
export const WithSuggestions: Story = { decorators: [withQueryData(seed(suggestions))] };

/** No routine repeated often enough: the card is not shown at all. */
export const NoSuggestions: Story = { decorators: [withQueryData(seed([]))] };
