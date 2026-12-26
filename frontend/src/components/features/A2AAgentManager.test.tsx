import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { a2aApi } from '../../a2aApi';
import type { A2AAgent } from '../../types';
import { A2AAgentManager } from './A2AAgentManager';

// Spies on the shared object rather than vi.mock: with `isolate: false`, MCPRegistryManager.test or
// Settings.test may already have loaded this component with the real module in the same worker, and a
// module mock registered later would not reach it. A spy replaces the method on the one shared object.
beforeEach(() => {
  for (const method of ['list', 'create', 'update', 'refresh', 'remove', 'pending'] as const) {
    vi.spyOn(a2aApi, method);
  }
  vi.mocked(a2aApi.pending).mockResolvedValue(response([]));
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const agent = (overrides: Partial<A2AAgent>): A2AAgent => ({
  id: 7,
  name: 'Research helper',
  base_url: 'https://agent.example.com',
  enabled: false,
  card_name: 'Helper',
  card_description: 'Helps',
  protocol_version: '1.0',
  skills: [{ name: 'Summaries', description: 'Summarizes text' }],
  rpc_url: 'https://agent.example.com/a2a/v1',
  token_configured: false,
  pairing_configured: false,
  last_error: null,
  last_checked_at: null,
  created_at: '2026-11-25T00:00:00Z',
  updated_at: '2026-11-25T00:00:00Z',
  ...overrides,
});

const renderManager = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <A2AAgentManager />
    </QueryClientProvider>
  );
};

describe('A2AAgentManager', () => {
  it('adds an agent with a write-only token', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(response([]));
    vi.mocked(a2aApi.create).mockResolvedValue(response(agent({ token_configured: true })));
    renderManager();
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: /add remote agent/i }));
    await user.type(screen.getByLabelText(/^name/i), 'Research helper');
    await user.type(screen.getByLabelText(/agent url/i), 'https://agent.example.com');
    const token = screen.getByLabelText('Bearer token (optional)');
    expect(token).toHaveAttribute('type', 'password');
    await user.type(token, ' tok ');
    await user.click(screen.getByRole('button', { name: /add and fetch card/i }));

    expect(a2aApi.create).toHaveBeenCalledWith({ name: 'Research helper', base_url: 'https://agent.example.com', token: 'tok' });
  });

  it('adds another Janus with a pairing secret instead of a token', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(response([]));
    vi.mocked(a2aApi.create).mockResolvedValue(response(agent({ pairing_configured: true })));
    renderManager();
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: /add remote agent/i }));
    await user.type(screen.getByLabelText(/^name/i), 'Work Janus');
    await user.type(screen.getByLabelText(/agent url/i), 'https://work.example.com');
    await user.click(screen.getByLabelText(/pairing secret from another janus/i));
    const submit = screen.getByRole('button', { name: /add and fetch card/i });
    expect(submit).toBeDisabled();
    await user.type(screen.getByLabelText('Pairing secret'), 'jpair_abc');
    await user.click(submit);

    expect(a2aApi.create).toHaveBeenCalledWith({ name: 'Work Janus', base_url: 'https://work.example.com', pairing_secret: 'jpair_abc' });
  });

  it('lists questions whose answers are still awaited', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(response([agent({ id: 7, name: 'Work Janus' })]));
    vi.mocked(a2aApi.pending).mockResolvedValue(
      response([{ id: 1, agent_id: 7, prompt: 'Who leads the migration?', next_check_at: '2026-12-01T12:00:00Z', give_up_at: '2026-12-09T12:00:00Z', last_error: null, created_at: '2026-12-01T11:00:00Z' }])
    );
    renderManager();

    const pending = await screen.findByTestId('a2a-pending');
    expect(pending).toHaveTextContent('Work Janus: Who leads the migration?');
    expect(pending).toHaveTextContent(/posts the answer as a new conversation/);
  });

  it('switches an agent with a card on, and cannot switch one without a card on', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(
      response([agent({}), agent({ id: 8, name: 'Broken', rpc_url: null, last_error: 'no agent card found' })])
    );
    vi.mocked(a2aApi.update).mockResolvedValue(response(agent({ enabled: true })));
    renderManager();
    const user = userEvent.setup();

    const row = await screen.findByTestId('a2a-agent-7');
    expect(row).toHaveTextContent('A2A 1.0');
    await user.click(screen.getAllByRole('button', { name: /switch on/i })[0]);
    expect(a2aApi.update).toHaveBeenCalledWith(7, { enabled: true });

    const broken = screen.getByTestId('a2a-agent-8');
    expect(broken).toHaveTextContent('no agent card found');
    expect(screen.getAllByRole('button', { name: /switch on/i })[1]).toBeDisabled();
  });

  it('replaces the pairing secret and says why an agent is not usable', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(
      response([agent({ pairing_configured: true, last_error: 'the remote agent refused the pairing secret' })])
    );
    vi.mocked(a2aApi.update).mockResolvedValue(response(agent({ pairing_configured: true })));
    renderManager();
    const user = userEvent.setup();

    expect(await screen.findByTestId('a2a-agent-7')).toHaveTextContent('Not usable yet: the remote agent refused the pairing secret');
    await user.click(screen.getByRole('button', { name: /new credential/i }));
    const save = screen.getByRole('button', { name: /save credential/i });
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText('Pairing secret'), ' jpair_new ');
    await user.click(save);

    expect(a2aApi.update).toHaveBeenCalledWith(7, { pairing_secret: 'jpair_new' });
    expect(screen.queryByLabelText('Pairing secret')).not.toBeInTheDocument();
  });

  it('refreshes and removes an agent', async () => {
    vi.mocked(a2aApi.list).mockResolvedValue(response([agent({ enabled: true })]));
    vi.mocked(a2aApi.refresh).mockResolvedValue(response(agent({ enabled: true })));
    vi.mocked(a2aApi.remove).mockResolvedValue(response(undefined) as never);
    renderManager();
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: /refresh card/i }));
    expect(a2aApi.refresh).toHaveBeenCalledWith(7);
    await user.click(screen.getByRole('button', { name: /remove research helper/i }));
    expect(a2aApi.remove).toHaveBeenCalledWith(7);
  });
});
