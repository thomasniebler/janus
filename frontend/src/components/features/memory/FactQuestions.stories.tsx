import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../../test/storybookQueryClient';
import { FactQuestions } from './FactQuestions';
import { learned } from './factFixtures';

const meta = {
  title: 'Features/Memory/FactQuestions',
  component: FactQuestions,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>, withQueryData()],
  args: {
    facts: [learned(1, 'Lena is vegetarian'), learned(2, 'Pays bills on Thursdays')],
    onRight: () => undefined,
    onForget: () => undefined,
  },
} satisfies Meta<typeof FactQuestions>;

export default meta;
type Story = StoryObj<typeof meta>;

export const TwoFacts: Story = {};
export const MoreThanThree: Story = {
  args: { facts: ['Lena is vegetarian', 'Pays bills on Thursdays', 'Prefers trains', 'Runs on Tuesdays', 'Is planning Vienna'].map((text, i) => learned(i + 1, text)) },
};
export const Saving: Story = { args: { disabled: true } };
