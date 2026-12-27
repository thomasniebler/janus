import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { MemoryRouter } from 'react-router-dom';

import { withQueryData } from '../../../test/storybookQueryClient';
import type { PlannerAccount } from '../../../types';
import { DaySources } from './DaySources';

const google: PlannerAccount = {
  id: 1, name: 'Google Calendar', provider: 'google_calendar', is_active: true, last_sync_at: '2026-12-27T20:00:00',
};

const seed = (connected: boolean, accounts: PlannerAccount[]) => (client: QueryClient) => {
  client.setQueryData(['connections'], { google: { connected }, microsoft: { connected: false } });
  client.setQueryData(['planner-accounts'], accounts);
};

const meta = {
  title: 'Features/Day/DaySources',
  component: DaySources,
  decorators: [(Story) => <MemoryRouter><Story /></MemoryRouter>],
} satisfies Meta<typeof DaySources>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Synced: Story = { decorators: [withQueryData(seed(true, [google]))] };
export const SyncError: Story = {
  decorators: [withQueryData(seed(true, [{ ...google, last_sync_error: 'Google sign-in expired. Reconnect Google in Settings.' }]))],
};
export const NothingConnected: Story = { decorators: [withQueryData(seed(false, []))] };
