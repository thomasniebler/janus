import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withStillChat } from '../../../test/chatFixtures';
import { withQueryData } from '../../../test/storybookQueryClient';
import { ArtifactView } from './ArtifactView';
import { comparisonContent, comparisonDetail, letterContent, letterDetail, unreadContent } from './artifactFixtures';
import { artifactQueryKey, artifactVersionQueryKey } from './artifactWords';

const meta = {
  title: 'Features/Artifacts/ArtifactView',
  component: ArtifactView,
  args: { id: 51, onDeleted: () => {} },
  decorators: [
    (Story) => <MemoryRouter>{Story()}</MemoryRouter>,
    withStillChat(),
    withQueryData((client) => {
      client.setQueryData(artifactQueryKey(51), comparisonDetail);
      client.setQueryData(artifactVersionQueryKey(51, 3), comparisonContent);
      client.setQueryData(artifactQueryKey(53), letterDetail);
      client.setQueryData(artifactVersionQueryKey(53, 1), letterContent);
      client.setQueryData(artifactQueryKey(54), { ...comparisonDetail, id: 54 });
      client.setQueryData(artifactVersionQueryKey(54, 3), unreadContent);
    }),
  ],
} satisfies Meta<typeof ArtifactView>;

export default meta;
type Story = StoryObj<typeof meta>;

export const GoogleSheet: Story = {};
export const Text: Story = { args: { id: 53 } };
export const WithoutPreview: Story = { args: { id: 54 } };
