import type { QueryClient } from '@tanstack/react-query';
import type { Meta, StoryObj } from '@storybook/react';
import { connectionsApi } from '../../api';
import { neverResolving, withApiOverride, withQueryData } from '../../test/storybookQueryClient';
import { ConnectionsConfig } from './ConnectionsConfig';
import type { ConnectionStatus, ConnectionsOverview } from '../../types';

const google: ConnectionStatus = {
  provider: 'google',
  configured: true,
  connected: false,
  account_email: null,
  mail_supported: true,
  mail_ready: false,
  files_supported: true,
  files_ready: false,
  calendar_write_supported: true,
  calendar_write_ready: false,
  redirect_uris: ['http://localhost:8090/api/connections/google/callback'],
  config_keys: ['google_client_id', 'google_client_secret'],
};

const microsoft: ConnectionStatus = {
  ...google,
  provider: 'microsoft',
  files_supported: false,
  calendar_write_supported: false,
  redirect_uris: ['http://localhost:8090/api/connections/microsoft/callback'],
  config_keys: ['microsoft_client_id', 'microsoft_tenant_id'],
};

const polar = { configured: false, redirect_uri: 'http://localhost:8090/api/polar/callback', config_keys: ['polar_client_id', 'polar_client_secret'] };

const seed =
  (overview: Omit<ConnectionsOverview, 'polar'>) =>
  (queryClient: QueryClient) => {
    queryClient.setQueryData(['connections'], { ...overview, polar });
    queryClient.setQueryData(['me'], { google_linked: true });
    queryClient.setQueryData(['planner-accounts'], []);
    for (const key of ['google-calendars', 'outlook-calendars']) {
      queryClient.setQueryData([key], [{ id: 'primary', summary: 'Personal', primary: true, access_role: 'owner', selected: true }]);
    }
  };

const meta = {
  title: 'Features/ConnectionsConfig',
  component: ConnectionsConfig,
} satisfies Meta<typeof ConnectionsConfig>;

export default meta;
type Story = StoryObj<typeof meta>;

export const NothingConnected: Story = {
  decorators: [withQueryData(seed({ google, microsoft }))],
};

export const BothConnected: Story = {
  decorators: [
    withQueryData(
      seed({
        google: { ...google, connected: true, account_email: 'me@gmail.com', mail_ready: true, calendar_write_ready: true },
        microsoft: { ...microsoft, connected: true, account_email: 'me@outlook.com', mail_ready: true },
      }),
    ),
  ],
};

export const NotConfigured: Story = {
  decorators: [withQueryData(seed({ google: { ...google, configured: false }, microsoft: { ...microsoft, configured: false } }))],
};

export const CalendarChangesNotAllowed: Story = {
  decorators: [
    withQueryData(seed({ google: { ...google, connected: true, account_email: 'me@gmail.com', mail_ready: true }, microsoft })),
  ],
};

export const MailAccessMissing: Story = {
  decorators: [
    withQueryData(seed({ google: { ...google, connected: true, account_email: 'me@gmail.com' }, microsoft })),
  ],
};

export const Loading: Story = {
  decorators: [withQueryData(), withApiOverride(connectionsApi, 'getOverview', () => neverResolving())],
};
