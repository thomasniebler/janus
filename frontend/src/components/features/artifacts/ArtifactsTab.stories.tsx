import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../../test/storybookQueryClient';
import { ArtifactsTab } from './ArtifactsTab';
import { floorPlan, letter, quoteComparison } from './artifactFixtures';
import { artifactListQueryKey } from './artifactWords';

const meta = {
  title: 'Features/Artifacts/ArtifactsTab',
  component: ArtifactsTab,
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof ArtifactsTab>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Several: Story = {
  decorators: [withQueryData((client) => client.setQueryData(artifactListQueryKey(''), [quoteComparison, floorPlan, letter]))],
};

export const Empty: Story = { decorators: [withQueryData((client) => client.setQueryData(artifactListQueryKey(''), []))] };
