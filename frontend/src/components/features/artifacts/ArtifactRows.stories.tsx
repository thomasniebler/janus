import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { ArtifactRows } from './ArtifactRows';
import { floorPlan, letter, quoteComparison } from './artifactFixtures';

const meta = {
  title: 'Features/Artifacts/ArtifactRows',
  component: ArtifactRows,
  args: { artifacts: [quoteComparison, floorPlan, letter] },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof ArtifactRows>;

export default meta;
type Story = StoryObj<typeof meta>;

export const OnATopicPage: Story = {};

export const WithTopics: Story = { args: { showTopic: true } };
