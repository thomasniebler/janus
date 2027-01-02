import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { memoryApi } from '../../../api';
import { AboutYou } from './AboutYou';
import { aged, fact, learned } from './factFixtures';

// The proposals card asks for its own list.
vi.mock('../../../lib/memoryProposalsApi', () => ({ memoryProposalsKey: ['memory-facts', 'proposals'], memoryProposalsApi: { list: vi.fn(async () => ({ data: [] })), answer: vi.fn() } }));
vi.mock('../../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../../test/apiMock');
  return mockApiModule(importOriginal);
});

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;
const FACTS = [
  learned(1, 'Lena is vegetarian', { category: 'people' }),
  learned(2, 'Prefers trains', { category: 'likes', verification: 'confirmed', evidence_quote: 'I like trains' }),
  // Not asked about: older than a week, confirmed by the user, or written by the user.
  learned(3, 'Old news', { created_at: '2020-01-01T00:00:00' }),
  learned(4, 'Already confirmed', { verification: 'confirmed', category: 'habits' }),
  fact(5, 'Runs on Tuesdays', { category: 'habits', detail: 'In the park' }),
];

const renderAbout = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <AboutYou />
      </MemoryRouter>
    </QueryClientProvider>
  );
const questions = () => screen.findByRole('region', { name: 'New: did I get this right?' });

describe('AboutYou', () => {
  beforeEach(() => {
    vi.mocked(memoryApi.list).mockImplementation(async (params) => response(params?.query ? [FACTS[0]] : FACTS));
    vi.mocked(memoryApi.update).mockResolvedValue(response(FACTS[0]));
  });

  it('groups facts, and counts unsorted ones as other', async () => {
    renderAbout();
    const habits = await screen.findByRole('region', { name: 'Habits' });
    expect(within(habits).getAllByRole('listitem').map((item) => item.textContent)).toEqual(['Already confirmed', 'Runs on Tuesdays']);
    expect(within(screen.getByRole('region', { name: 'Other' })).getByText('Old news')).toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'Going on' })).getByText('Nothing right now.')).toBeInTheDocument();
  });

  it('asks only about what Janus learned lately, and confirms it', async () => {
    renderAbout();
    const region = await questions();
    expect(within(region).queryByText('Old news')).not.toBeInTheDocument();
    expect(within(region).queryByText('Already confirmed')).not.toBeInTheDocument();
    expect(within(region).getAllByRole('link', { name: 'From a chat' })[0]).toHaveAttribute('href', '/chat?conversation=4');

    const user = userEvent.setup();
    await user.click(within(region).getByRole('button', { name: 'Right: Lena is vegetarian' }));
    await waitFor(() => expect(memoryApi.update).toHaveBeenCalledWith(1, { summary: 'Lena is vegetarian' }));
    await user.click(await within(region).findByRole('button', { name: 'All of these are right' }));
    await waitFor(() => expect(memoryApi.update).toHaveBeenCalledWith(2, { summary: 'Prefers trains' }));
  });

  it('asks whether old facts it keeps using are still true, and says since when it knows them', async () => {
    const old = [aged(6, 'Works at the harbour'), aged(7, 'Takes the train to work', { user_confirmed_at: '2026-04-11T10:00:00' })];
    vi.mocked(memoryApi.list).mockResolvedValue(response([...FACTS, ...old]));
    renderAbout();
    const region = await screen.findByRole('region', { name: 'I keep using these. Are they still true?' });
    expect(region).toHaveTextContent(/I learned this on .*2026 and have used it 12 times\./);
    expect(region).toHaveTextContent(/You confirmed this on .*2026 and have used it 12 times\./);
    expect(within(region).queryByText('Lena is vegetarian')).not.toBeInTheDocument();

    await userEvent.setup().click(within(region).getByRole('button', { name: 'Still true: Works at the harbour' }));
    await waitFor(() => expect(memoryApi.update).toHaveBeenCalledWith(6, { summary: 'Works at the harbour' }));
  });

  it('changes a fact and its group', async () => {
    renderAbout();
    const user = userEvent.setup();
    await user.click(within(await questions()).getByRole('button', { name: 'Change: Lena is vegetarian' }));
    const form = screen.getByRole('form', { name: 'Edit memory fact "Lena is vegetarian"' });
    await user.clear(within(form).getByLabelText('Summary'));
    await user.type(within(form).getByLabelText('Summary'), 'Lena is vegan');
    await user.selectOptions(within(form).getByLabelText('About'), 'Likes');
    await user.click(within(form).getByRole('button', { name: 'Save changes' }));
    await waitFor(() => expect(memoryApi.update).toHaveBeenCalledWith(1, { summary: 'Lena is vegan', detail: '', category: 'likes' }));
  });

  it('forgets a fact only after asking', async () => {
    vi.mocked(memoryApi.delete).mockResolvedValue(response(undefined));
    renderAbout();
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Runs on Tuesdays' }));
    expect(screen.getByText('In the park')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Forget: Runs on Tuesdays' }));
    expect(memoryApi.delete).not.toHaveBeenCalled();
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Forget' }));
    await waitFor(() => expect(memoryApi.delete).toHaveBeenCalledWith(5));
  });

  it('searches, and remembers something new', async () => {
    vi.mocked(memoryApi.create).mockResolvedValue(response(FACTS[0]));
    renderAbout();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Something to remember'), 'Likes tea{Enter}');
    await waitFor(() => expect(memoryApi.create).toHaveBeenCalledWith({ summary: 'Likes tea' }));
    await user.type(screen.getByLabelText('Search what Janus knows'), 'Lena');
    expect(within(await screen.findByRole('region', { name: 'Found' })).getByText('Lena is vegetarian')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Habits' })).not.toBeInTheDocument();
  });
});
