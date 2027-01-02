import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { memoryProposalsKey, type MemoryProposal } from '../../../lib/memoryProposalsApi';
import { withQueryData } from '../../../test/storybookQueryClient';
import { FactProposals } from './FactProposals';
import { mergeProposal, unsureProposal } from './factFixtures';

const withProposals = (proposals: MemoryProposal[]) => withQueryData((client) => client.setQueryData(memoryProposalsKey, proposals));

const meta = {
  title: 'Features/Memory/FactProposals',
  component: FactProposals,
  decorators: [(Story) => <MemoryRouter><div className="space-y-5"><Story /></div></MemoryRouter>],
} satisfies Meta<typeof FactProposals>;

export default meta;
type Story = StoryObj<typeof meta>;

/** Janus could not tell a standing rule from a wish about one piece of work. */
export const Unsure: Story = { decorators: [withProposals([unsureProposal, { ...unsureProposal, id: 23, summary: 'No meetings before ten', quote: 'Do not put anything before ten' }])] };
/** Two facts that say nearly the same, and the one that would replace them. */
export const Merge: Story = { decorators: [withProposals([mergeProposal])] };
export const Both: Story = { decorators: [withProposals([unsureProposal, mergeProposal])] };
/** Nothing waits: the card is not drawn. */
export const Nothing: Story = { decorators: [withProposals([])] };
