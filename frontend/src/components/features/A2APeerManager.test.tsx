import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { a2aPeersApi } from '../../a2aPeersApi';
import type { A2APeer } from '../../types';
import { A2APeerManager } from './A2APeerManager';

beforeEach(() => {
  for (const method of ['list', 'shareableTools', 'create', 'update', 'rotateSecret', 'remove'] as const) {
    vi.spyOn(a2aPeersApi, method);
  }
  vi.mocked(a2aPeersApi.shareableTools).mockResolvedValue(response([{ id: 'calendar', name: 'Calendar tools' }, { id: 'mail', name: 'Mail tools' }]));
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const peer = (overrides: Partial<A2APeer> = {}): A2APeer => ({
  id: 3,
  name: 'Anna',
  enabled: true,
  secret_prefix: 'jpair_Ab3x',
  allowed_tool_ids: ['calendar'],
  auto_tier: 'pointer',
  last_token_at: null,
  last_request_at: null,
  request_count: 2,
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
  ...overrides,
});

const renderManager = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <A2APeerManager />
    </QueryClientProvider>
  );
};

describe('A2APeerManager', () => {
  it('pairs a peer with chosen tools and tier, and shows the secret once', async () => {
    vi.mocked(a2aPeersApi.list).mockResolvedValue(response([]));
    vi.mocked(a2aPeersApi.create).mockResolvedValue(response({ peer: peer(), secret: 'jpair_SECRET' }));
    renderManager();
    const user = userEvent.setup();

    expect(await screen.findByText(/This instance answers nobody/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /pair a peer/i }));
    await user.type(screen.getByLabelText(/peer name/i), 'Anna');
    await user.click(await screen.findByRole('checkbox', { name: /calendar tools/i }));
    await user.selectOptions(screen.getByLabelText(/sent without asking you/i), 'existence');
    expect(screen.getByText(/A yes or no goes out automatically/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /pair and show secret/i }));

    expect(a2aPeersApi.create).toHaveBeenCalledWith({ name: 'Anna', allowed_tool_ids: ['calendar'], auto_tier: 'existence' });
    const notice = await screen.findByTestId('a2a-peer-secret');
    expect(notice).toHaveTextContent('jpair_SECRET');
    await user.click(within(notice).getByRole('button', { name: 'Done' }));
    expect(screen.queryByText('jpair_SECRET')).not.toBeInTheDocument();
  });

  it('warns when nothing is shared', async () => {
    vi.mocked(a2aPeersApi.list).mockResolvedValue(response([]));
    renderManager();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /pair a peer/i }));
    expect(screen.getByText(/every question from this peer is refused/)).toBeInTheDocument();
  });

  it('changes the tier and the shared tools, rotates the secret, and switches off', async () => {
    vi.mocked(a2aPeersApi.list).mockResolvedValue(response([peer()]));
    vi.mocked(a2aPeersApi.update).mockResolvedValue(response(peer()));
    vi.mocked(a2aPeersApi.rotateSecret).mockResolvedValue(response({ peer: peer(), secret: 'jpair_NEW' }));
    renderManager();
    const user = userEvent.setup();

    const row = await screen.findByTestId('a2a-peer-3');
    expect(row).toHaveTextContent('May read: Calendar tools');
    await user.selectOptions(within(row).getByLabelText(/sent without asking you/i), 'full');
    expect(a2aPeersApi.update).toHaveBeenCalledWith(3, { auto_tier: 'full' });

    await user.click(within(row).getByRole('button', { name: /shared tools/i }));
    await user.click(within(row).getByRole('checkbox', { name: /mail tools/i }));
    await user.click(within(row).getByRole('button', { name: /save shared tools/i }));
    expect(a2aPeersApi.update).toHaveBeenCalledWith(3, { allowed_tool_ids: ['calendar', 'mail'] });

    await user.click(within(row).getByRole('button', { name: /new secret/i }));
    expect(await screen.findByTestId('a2a-peer-secret')).toHaveTextContent('jpair_NEW');

    await user.click(within(row).getByRole('button', { name: /switch off/i }));
    expect(a2aPeersApi.update).toHaveBeenCalledWith(3, { enabled: false });
  });

  it('shows the server refusal', async () => {
    vi.mocked(a2aPeersApi.list).mockResolvedValue(response([peer()]));
    vi.mocked(a2aPeersApi.remove).mockRejectedValue({ response: { data: { detail: 'Peer not found' } } });
    renderManager();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /unpair anna/i }));
    expect(a2aPeersApi.remove).not.toHaveBeenCalled(); // asks first: unpairing deletes the peer's questions
    await user.click(await screen.findByRole('button', { name: /^unpair$/i }));
    expect(await screen.findByText('Peer not found')).toBeInTheDocument();
  });
});
