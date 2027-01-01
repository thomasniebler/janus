import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { authApi, connectionsApi, plannerApi } from '../../api';
import type { ConnectionStatus, ConnectionsOverview } from '../../types';
import { ConnectionsConfig } from './ConnectionsConfig';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const status = (overrides: Partial<ConnectionStatus>): ConnectionStatus => ({
  provider: 'google',
  configured: true,
  connected: false,
  account_email: null,
  mail_supported: true,
  mail_ready: false,
  files_supported: false,
  files_ready: false,
  calendar_write_supported: false,
  calendar_write_ready: false,
  redirect_uris: ['http://janus.test/api/connections/google/callback'],
  config_keys: ['google_client_id', 'google_client_secret'],
  ...overrides,
});

const overview = (google: Partial<ConnectionStatus>, microsoft: Partial<ConnectionStatus>): ConnectionsOverview => ({
  google: status(google),
  microsoft: status({
    provider: 'microsoft',
    redirect_uris: ['http://janus.test/api/connections/microsoft/callback'],
    config_keys: ['microsoft_client_id', 'microsoft_tenant_id'],
    ...microsoft,
  }),
  polar: { configured: false, redirect_uri: 'http://janus.test/api/polar/callback', config_keys: ['polar_client_id', 'polar_client_secret'] },
});

const renderConfig = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ConnectionsConfig />
    </QueryClientProvider>
  );

describe('ConnectionsConfig', () => {
  beforeEach(() => {
    vi.mocked(authApi.getMe).mockResolvedValue(response({ google_linked: false } as never));
    vi.mocked(plannerApi.getAccounts).mockResolvedValue(response([]));
    vi.mocked(connectionsApi.getCalendars).mockResolvedValue(response([]));
    vi.mocked(connectionsApi.getAuthUrl).mockRejectedValue(new Error('stop before leaving the page'));
  });

  it('starts the Google sign-in from the Connect Google button', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({}, { configured: false })));
    const user = userEvent.setup();
    renderConfig();

    await user.click(await screen.findByRole('button', { name: 'Connect Google' }));

    await waitFor(() => expect(connectionsApi.getAuthUrl).toHaveBeenCalledWith('google'));
    expect(connectionsApi.getAuthUrl).toHaveBeenCalledTimes(1);
  });

  it('hides a provider the server is not set up for, and explains it only behind the question mark', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({}, { configured: false })));
    const user = userEvent.setup();
    renderConfig();

    expect(await screen.findByRole('heading', { name: 'Google' })).toBeInTheDocument();
    expect(screen.queryByText(/Microsoft/)).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Help: Accounts' }));
    expect(screen.getByText('microsoft_client_id, microsoft_tenant_id')).toBeInTheDocument();
    expect(screen.getByText('http://janus.test/api/connections/microsoft/callback')).toBeInTheDocument();
  });

  it('says that nothing can be connected when neither provider is set up', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({ configured: false }, { configured: false })));
    renderConfig();

    expect(await screen.findByText('No account can be connected on this server yet.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Connect/ })).not.toBeInTheDocument();
  });

  it('keeps an old connection visible when its provider is no longer set up, so it can be removed', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({}, { configured: false, connected: true })));
    renderConfig();

    expect(await screen.findByRole('button', { name: 'Disconnect Microsoft' })).toBeEnabled();
    expect(screen.getByText('Microsoft is not set up on this server')).toBeInTheDocument();
  });

  it('offers the calendars of connected providers only', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({ connected: true }, {})));
    renderConfig();

    expect(await screen.findByRole('heading', { name: 'Google Calendar' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Outlook Calendar' })).not.toBeInTheDocument();
    expect(connectionsApi.getCalendars).not.toHaveBeenCalledWith('microsoft');
  });

  it('shows the connected account and disconnects it', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(
      response(overview({}, { connected: true, account_email: 'me@outlook.com', mail_ready: true }))
    );
    vi.mocked(connectionsApi.disconnect).mockResolvedValue({} as never);
    const user = userEvent.setup();
    renderConfig();

    expect(await screen.findByText('Connected as me@outlook.com')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Disconnect Microsoft' }));

    await waitFor(() => expect(connectionsApi.disconnect).toHaveBeenCalledWith('microsoft'));
    expect(await screen.findByText('Microsoft disconnected.')).toBeInTheDocument();
  });

  it('offers Google Drive separately, and no longer once it is allowed', async () => {
    const connected = { configured: true, connected: true, account_email: 'me@example.com', files_supported: true };
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({ ...connected, files_ready: false })));
    const { unmount } = renderConfig();
    expect(await screen.findByRole('button', { name: 'Allow Google Drive' })).toBeEnabled();
    unmount();

    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview({ ...connected, files_ready: true })));
    renderConfig();
    expect(await screen.findByText('Connected as me@example.com')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Allow Google Drive' })).not.toBeInTheDocument();
  });

  it('asks Google again for calendar changes, until they are allowed', async () => {
    const connected = { connected: true, account_email: 'me@example.com', calendar_write_supported: true };
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(response(overview(connected, {})));
    const user = userEvent.setup();
    const { unmount } = renderConfig();
    await user.click(await screen.findByRole('button', { name: 'Allow calendar changes' }));
    await waitFor(() => expect(connectionsApi.getAuthUrl).toHaveBeenCalledWith('google'));
    unmount();

    vi.mocked(connectionsApi.getOverview).mockResolvedValue(
      response(overview({ ...connected, calendar_write_ready: true }, {}))
    );
    renderConfig();
    expect(await screen.findByText(/Calendar changes: allowed/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Allow calendar changes' })).not.toBeInTheDocument();
  });
});
