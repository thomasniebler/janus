import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { TurnSources } from './TurnSources';
import { turnSources } from './turnFixtures';

const meta = {
  title: 'Features/Chat/TurnSources',
  component: TurnSources,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof TurnSources>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Facts and finished work, with and without a chat to open. */
export const FactsAndFinishedWork: Story = { args: { sources: turnSources } };
/** Only facts were looked up. */
export const OnlyFacts: Story = { args: { sources: turnSources.filter((source) => source.kind === 'fact') } };
/** Nothing was looked up: nothing is shown. */
export const Nothing: Story = { args: { sources: [] } };
