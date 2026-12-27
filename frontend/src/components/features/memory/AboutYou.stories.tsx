import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { memoryApi } from '../../../api';
import { neverResolving, withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import type { AgentMemoryFact } from '../../../types';
import { AboutYou } from './AboutYou';
import { fact, learned } from './factFixtures';

const withFacts = (facts: AgentMemoryFact[]) => withQueryData((client) => client.setQueryData(['memory-facts', 'about-you'], facts));

const meta = {
  title: 'Features/Memory/AboutYou',
  component: AboutYou,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof AboutYou>;

export default meta;
type Story = StoryObj<typeof meta>;

export const WithFacts: Story = {
  decorators: [
    withFacts([
      learned(1, 'Lena is vegetarian', { category: 'people' }),
      fact(2, 'Runs on Tuesdays and Saturdays', { category: 'habits' }),
      fact(3, 'Prefers trains', { category: 'likes' }),
      fact(4, 'A weekend in Vienna, April', { category: 'ongoing' }),
      fact(5, 'Shoe size 43'),
    ]),
  ],
};
export const NothingYet: Story = { decorators: [withFacts([])] };
export const Loading: Story = { decorators: [withQueryData(), withApiOverride(memoryApi, 'list', () => neverResolving())] };
