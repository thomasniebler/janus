import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { yearReviewApi, type YearWrappedStory } from '../../lib/yearReviewApi';
import { makeYearWrapped } from './yearInReviewFixtures';
import { YearWrapped } from './YearWrapped';

const answer = (story: YearWrappedStory) => ({ data: story }) as Awaited<ReturnType<typeof yearReviewApi.wrap>>;

const renderWrapped = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <YearWrapped year={2026} timezone="UTC" />
      </MemoryRouter>
    </QueryClientProvider>
  );

describe('YearWrapped', () => {
  afterEach(() => vi.restoreAllMocks());

  it('calls the model only when asked and tells the year slide by slide', async () => {
    const wrap = vi.spyOn(yearReviewApi, 'wrap').mockResolvedValue(answer(makeYearWrapped()));
    renderWrapped();
    expect(screen.getByText(/gets topic names, mail subjects and counts/)).toBeInTheDocument();
    expect(wrap).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Wrap up 2026' }));
    const dialog = within(await screen.findByRole('dialog', { name: '2026 wrapped' }));
    expect(wrap).toHaveBeenCalledExactlyOnceWith(2026, 'UTC');
    expect(dialog.getByText('The year of the roof')).toBeInTheDocument();
    expect(dialog.getByRole('button', { name: 'Back' })).toBeDisabled();

    await userEvent.keyboard('{ArrowRight}');
    expect(dialog.getByText('1,240')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Next' }));
    expect(dialog.getByText('March was your busiest month')).toBeInTheDocument();
    expect(dialog.getByText('Monday')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Next' }));
    expect(dialog.getByText('A new roof, and everyone lived to tell.')).toBeInTheDocument();
    expect(dialog.getByRole('link', { name: 'Open topic' })).toHaveAttribute('href', '/memory?tab=topics&topic=1');
    await userEvent.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}');
    expect(dialog.getByText('May next year stay dry.')).toBeInTheDocument();
    await userEvent.click(dialog.getByRole('button', { name: 'Done' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Open story' }));
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(wrap).toHaveBeenCalledOnce();
  });

  it('keeps the numbers when the model gave no words', async () => {
    const story = makeYearWrapped({ headline: null, opening: null, closing: null, topics: [], error: 'Model is offline.' });
    vi.spyOn(yearReviewApi, 'wrap').mockResolvedValue(answer(story));
    renderWrapped();

    await userEvent.click(screen.getByRole('button', { name: 'Wrap up 2026' }));
    expect(await screen.findByText(/Only the numbers this time. Model is offline./)).toBeInTheDocument();
    expect(screen.getByText('That was 2026')).toBeInTheDocument();
  });

  it('says so when the request fails', async () => {
    vi.spyOn(yearReviewApi, 'wrap').mockRejectedValue(new Error('boom'));
    renderWrapped();

    await userEvent.click(screen.getByRole('button', { name: 'Wrap up 2026' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be created');
    expect(screen.getByRole('button', { name: 'Wrap up 2026' })).toBeEnabled();
  });
});
