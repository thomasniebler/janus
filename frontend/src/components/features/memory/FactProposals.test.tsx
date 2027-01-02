import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { memoryProposalsApi, type MemoryProposal } from '../../../lib/memoryProposalsApi';
import { FactProposals } from './FactProposals';
import { mergeProposal, unsureProposal } from './factFixtures';

vi.mock('../../../lib/memoryProposalsApi', () => ({ memoryProposalsKey: ['memory-facts', 'proposals'], memoryProposalsApi: { list: vi.fn(), answer: vi.fn() } }));

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const renderCard = (proposals: MemoryProposal[]) => {
  vi.mocked(memoryProposalsApi.list).mockResolvedValue(response(proposals) as never);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidated = vi.spyOn(client, 'invalidateQueries');
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <FactProposals />
      </MemoryRouter>
    </QueryClientProvider>
  );
  return invalidated;
};

describe('FactProposals', () => {
  beforeEach(() => {
    vi.mocked(memoryProposalsApi.answer).mockReset().mockResolvedValue(response(null));
  });

  it('asks about an entry with the user\'s own words, and remembers or drops it', async () => {
    const invalidated = renderCard([unsureProposal, { ...unsureProposal, id: 23, summary: 'No meetings before ten', quote: null }]);
    const region = await screen.findByRole('region', { name: 'Should I remember this?' });
    expect(within(region).getByText(/You said: “Keep it short”/)).toBeInTheDocument();
    expect(within(region).getAllByRole('link', { name: 'Open the chat' })[0]).toHaveAttribute('href', '/chat?conversation=4');
    expect(screen.queryByRole('region', { name: /nearly the same/ })).not.toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(within(region).getByRole('button', { name: 'Remember: Wants short answers' }));
    await waitFor(() => expect(memoryProposalsApi.answer).toHaveBeenCalledWith(21, true));
    await user.click(within(region).getByRole('button', { name: 'Only this once: No meetings before ten' }));
    await waitFor(() => expect(memoryProposalsApi.answer).toHaveBeenCalledWith(23, false));
    // The fact lists and the waiting list show the answer at once.
    expect(invalidated).toHaveBeenCalledWith({ queryKey: ['memory-facts'] });
    expect(invalidated).toHaveBeenCalledWith({ queryKey: ['waiting'] });
  });

  it('shows what a merge would replace, and merges or keeps both', async () => {
    renderCard([mergeProposal]);
    const region = await screen.findByRole('region', { name: 'These say nearly the same. One instead?' });
    expect(within(region).getByText('Mia swims every Tuesday')).toBeInTheDocument();
    expect(within(within(region).getByRole('list', { name: /Instead of/ })).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Mia swims on Tuesdays', 'Mia has swimming on Tuesday',
    ]);

    const user = userEvent.setup();
    await user.click(within(region).getByRole('button', { name: 'Keep both: Mia swims every Tuesday' }));
    await waitFor(() => expect(memoryProposalsApi.answer).toHaveBeenCalledWith(22, false));
    await user.click(within(region).getByRole('button', { name: 'Merge: Mia swims every Tuesday' }));
    await waitFor(() => expect(memoryProposalsApi.answer).toHaveBeenCalledWith(22, true));
  });

  it('draws nothing when nothing waits, and says when an answer could not be saved', async () => {
    renderCard([]);
    await waitFor(() => expect(memoryProposalsApi.list).toHaveBeenCalled());
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
  });

  it('says when an answer could not be saved', async () => {
    vi.mocked(memoryProposalsApi.answer).mockRejectedValue(new Error('offline'));
    renderCard([unsureProposal]);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Remember: Wants short answers' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That could not be saved.');
  });
});
