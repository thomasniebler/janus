import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { SuggestionTidy } from './SuggestionTidy';

const COUNT = 4;
/** Seeds the number of duplicate copies the server would report for `COUNT` suggestions. */
const withDuplicates = (duplicates: number) =>
  withQueryData((queryClient) => queryClient.setQueryData(['planner', 'suggestions', 'duplicates', COUNT], duplicates));

const meta = {
  title: 'Features/Day/SuggestionTidy',
  component: SuggestionTidy,
  args: { count: COUNT, onSkipped: () => undefined },
} satisfies Meta<typeof SuggestionTidy>;

export default meta;
type Story = StoryObj<typeof meta>;

export const WithDuplicates: Story = { decorators: [withDuplicates(2)] };
export const NoDuplicates: Story = { decorators: [withDuplicates(0)] };
/** A single suggestion needs no tidying: nothing is drawn. */
export const OneSuggestion: Story = { args: { count: 1 }, decorators: [withDuplicates(0)] };
