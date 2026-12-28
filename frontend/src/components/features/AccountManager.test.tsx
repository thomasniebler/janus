import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { connectionsApi, emailApi } from '../../api';
import { AccountManager } from './AccountManager';

vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const show = (google: object, microsoft: object) => {
  vi.mocked(connectionsApi.getOverview).mockResolvedValue({ data: { google, microsoft } } as never);
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <AccountManager />
    </QueryClientProvider>,
  );
};

describe('AccountManager', () => {
  beforeEach(() => {
    vi.mocked(emailApi.getAccounts).mockResolvedValue({ data: [] } as never);
  });

  it('offers a mailbox only for providers the server is set up for', async () => {
    show(
      { configured: true, connected: true, mail_supported: true, mail_ready: true },
      { configured: false, connected: false, mail_supported: true, mail_ready: false },
    );

    expect(await screen.findByRole('button', { name: 'Add Google mailbox' })).toBeEnabled();
    expect(screen.queryByRole('button', { name: /Microsoft/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Custom IMAP' })).toBeInTheDocument();
  });

  it('offers to connect a provider that is set up but not connected yet', async () => {
    const waiting = { configured: true, connected: false, mail_supported: true, mail_ready: false };
    show(waiting, waiting);

    expect(await screen.findByRole('button', { name: 'Connect Google' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Connect Microsoft' })).toBeEnabled();
  });
});
