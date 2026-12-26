import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { yearReviewApi, type YearReview } from '../../lib/yearReviewApi';
import { YearInReview } from './YearInReview';
import { makeYearReview, manyThemes } from './yearInReviewFixtures';

type Response = Awaited<ReturnType<typeof yearReviewApi.get>>;
const answer = (review: YearReview) => ({ data: review }) as Response;

const renderReview = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <YearInReview />
      </MemoryRouter>
    </QueryClientProvider>
  );

describe('YearInReview', () => {
  afterEach(() => vi.restoreAllMocks());

  it('opens the busiest topic and switches the timeline to the selected one', async () => {
    vi.spyOn(yearReviewApi, 'get').mockResolvedValue(answer(makeYearReview()));
    renderReview();

    const timeline = await screen.findByRole('list', { name: 'House renovation timeline' });
    expect(within(timeline).getByText('Sign the offer')).toBeInTheDocument();
    expect(within(timeline).getByText('and 7 more')).toBeInTheDocument();
    expect(within(timeline).queryByText('January')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Roof/ })).toHaveAttribute('href', '/memory?tab=topics&topic=2');

    await userEvent.click(screen.getByRole('button', { name: 'Without a topic' }));
    expect(screen.getByText('Renew passport')).toBeInTheDocument();
    expect(screen.queryByText('Sign the offer')).not.toBeInTheDocument();
  });

  it('shows the number of every busy month in the overview', async () => {
    vi.spyOn(yearReviewApi, 'get').mockResolvedValue(answer(makeYearReview()));
    renderReview();

    const row = (await screen.findByRole('button', { name: 'House renovation' })).closest('tr')!;
    expect(within(row).getAllByRole('cell').map((cell) => cell.textContent)).toEqual([
      '0', '0', '9', '1', '0', '0', '0', '0', '4', '0', '0', '0', '14',
    ]);
  });

  it('moves between the years that have data', async () => {
    const get = vi
      .spyOn(yearReviewApi, 'get')
      .mockImplementation(async (year) => answer(makeYearReview({ year: year ?? 2026, ...(year === 2025 && { themes: [] }) })));
    renderReview();

    expect(await screen.findByRole('button', { name: 'Next year' })).toBeDisabled();
    await userEvent.click(screen.getByRole('button', { name: 'Previous year' }));

    expect(await screen.findByRole('heading', { name: '2025 in review' })).toBeInTheDocument();
    expect(get).toHaveBeenLastCalledWith(2025, expect.any(String));
    expect(screen.getByText(/Nothing to show for 2025 yet/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Previous year' })).toBeDisabled();
  });

  it('folds a long list of topics', async () => {
    vi.spyOn(yearReviewApi, 'get').mockResolvedValue(answer(makeYearReview({ themes: manyThemes(12) })));
    renderReview();

    await userEvent.click(await screen.findByRole('button', { name: 'Show all 12 topics' }));
    expect(screen.getByRole('button', { name: 'Topic 12' })).toBeInTheDocument();
  });

  it('says so when a year fails to load and leads back to the current one', async () => {
    vi.spyOn(yearReviewApi, 'get').mockImplementation(async (year) => {
      if (year === 2025) throw new Error('boom');
      return answer(makeYearReview());
    });
    renderReview();

    await userEvent.click(await screen.findByRole('button', { name: 'Previous year' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('unavailable');
    await userEvent.click(screen.getByRole('button', { name: 'Back to this year' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: '2026 in review' })).toBeInTheDocument());
  });
});
