import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { artifactsApi } from '../../../lib/artifactsApi';
import { withApiOverride, withQueryData } from '../../../test/storybookQueryClient';
import { ArtifactCard } from './ArtifactCard';
import { comparisonDetail } from './artifactFixtures';
import { artifactQueryKey } from './artifactWords';

const meta = {
  title: 'Features/Artifacts/ArtifactCard',
  component: ArtifactCard,
  args: { block: { id: 'blk_1', version: 1, type: 'artifact', artifact_id: 51, kind: 'google_sheet', title: 'Quote comparison', artifact_version: 3 } },
  decorators: [(Story) => <MemoryRouter>{Story()}</MemoryRouter>],
} satisfies Meta<typeof ArtifactCard>;

export default meta;
type Story = StoryObj<typeof meta>;

const known = withQueryData((client) => client.setQueryData(artifactQueryKey(51), comparisonDetail));

export const Newest: Story = { decorators: [known] };

export const ChangedSince: Story = { args: { block: { ...meta.args.block, artifact_version: 2 } }, decorators: [known] };

export const Deleted: Story = { decorators: [withApiOverride(artifactsApi, 'get', () => Promise.reject(new Error('404'))), withQueryData()] };
