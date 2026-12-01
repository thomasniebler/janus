import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { a2aPeersApi } from '../../a2aPeersApi';
import type { A2APeerQuestion } from '../../types';
import { A2APeerQuestions } from './A2APeerQuestions';

beforeEach(() => {
  for (const method of ['questions', 'approve', 'decline'] as const) {
    vi.spyOn(a2aPeersApi, method);
  }
});
afterEach(() => vi.restoreAllMocks());

const response = <T,>(data: T): AxiosResponse<T> => ({ data }) as AxiosResponse<T>;

const question = (overrides: Partial<A2APeerQuestion> = {}): A2APeerQuestion => ({
  id: 9,
  peer_id: 3,
  peer_name: 'Anna',
  question: 'Who leads the VPN migration?',
  auto_tier: 'pointer',
  status: 'awaiting_approval',
  has_context: true,
  pointer: 'Mail threads from October',
  draft: 'Tom leads it; the cut-over is on the 14th.',
  answer: null,
  sent: 'Has context: yes.\nFound with: search_emails',
  expires_at: '2026-12-08T10:00:00Z',
  decided_at: null,
  created_at: '2026-12-01T10:00:00Z',
  ...overrides,
});

const renderQueue = () => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <A2APeerQuestions />
    </QueryClientProvider>
  );
};

describe('A2APeerQuestions', () => {
  it('approves the draft unchanged without resending its text', async () => {
    vi.mocked(a2aPeersApi.questions).mockResolvedValue(response([question()]));
    vi.mocked(a2aPeersApi.approve).mockResolvedValue(response(question({ status: 'answered' })));
    renderQueue();
    const user = userEvent.setup();

    const item = await screen.findByTestId('peer-question-9');
    expect(item).toHaveTextContent('Already sent automatically: Has context: yes. Found with: search_emails');
    await user.click(within(item).getByRole('button', { name: /approve and send/i }));
    expect(a2aPeersApi.approve).toHaveBeenCalledWith(9, undefined);
  });

  it('sends the edited answer, and refuses an empty one', async () => {
    vi.mocked(a2aPeersApi.questions).mockResolvedValue(response([question()]));
    vi.mocked(a2aPeersApi.approve).mockResolvedValue(response(question({ status: 'answered' })));
    renderQueue();
    const user = userEvent.setup();

    const box = await screen.findByLabelText(/answer to send/i);
    await user.clear(box);
    expect(screen.getByRole('button', { name: /approve and send/i })).toBeDisabled();
    await user.type(box, 'Ask Tom.');
    await user.click(screen.getByRole('button', { name: /approve and send/i }));
    expect(a2aPeersApi.approve).toHaveBeenCalledWith(9, 'Ask Tom.');
  });

  it('declines', async () => {
    vi.mocked(a2aPeersApi.questions).mockResolvedValue(response([question()]));
    vi.mocked(a2aPeersApi.decline).mockResolvedValue(response(question({ status: 'declined' })));
    renderQueue();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /decline/i }));
    expect(a2aPeersApi.decline).toHaveBeenCalledWith(9);
  });

  it('shows the log of what peers asked and got, and an empty queue', async () => {
    vi.mocked(a2aPeersApi.questions).mockResolvedValue(
      response([question({ id: 1, status: 'answered', draft: null, answer: 'Ask Tom.', sent: 'Ask Tom.' }), question({ id: 2, status: 'expired', draft: null, sent: null })])
    );
    renderQueue();
    const user = userEvent.setup();

    expect(await screen.findByText('Nothing waits for your approval.')).toBeInTheDocument();
    await user.click(screen.getByText(/What peers asked and got \(2\)/));
    expect(screen.getByText('Sent: Ask Tom.')).toBeInTheDocument();
    expect(screen.getByText('Expired')).toBeInTheDocument();
  });

  it('shows a refused decision', async () => {
    vi.mocked(a2aPeersApi.questions).mockResolvedValue(response([question()]));
    vi.mocked(a2aPeersApi.approve).mockRejectedValue({ response: { data: { detail: 'this question is not waiting for approval' } } });
    renderQueue();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: /approve and send/i }));
    expect(await screen.findByText('this question is not waiting for approval')).toBeInTheDocument();
  });
});
