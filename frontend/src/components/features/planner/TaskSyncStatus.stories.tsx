import type { Meta, StoryObj } from '@storybook/react';

import { withQueryData } from '../../../test/storybookQueryClient';
import { TaskSyncStatus } from './TaskSyncStatus';
import { taskBackends } from './taskBackendFixtures';

const meta = {
  title: 'Features/Planner/TaskSyncStatus',
  component: TaskSyncStatus,
  decorators: [withQueryData(() => undefined)],
} satisfies Meta<typeof TaskSyncStatus>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Synced: Story = { args: { backends: taskBackends({ chosen: 'google', last_sync_at: '2026-12-31T08:00:00' }), canSync: true } };
export const NotSyncedYet: Story = { args: { backends: taskBackends({ chosen: 'google' }), canSync: true } };
/** Google is connected, but the tasks were kept in Janus. */
export const LeftOut: Story = { args: { backends: taskBackends({ chosen: 'local' }) } };
