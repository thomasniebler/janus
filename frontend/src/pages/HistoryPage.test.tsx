import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { timelineTopics } from '../components/features/history/historyFixtures';
import { historyApi } from '../lib/historyApi';
import HistoryPage from './HistoryPage';

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const renderPage = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <HistoryPage />
      </MemoryRouter>
    </QueryClientProvider>
  );

afterEach(() => vi.restoreAllMocks());

describe('HistoryPage', () => {
  it('says where to switch it on while it is off, and asks for no timeline', async () => {
    vi.spyOn(historyApi, 'settings').mockResolvedValue(response({ enabled: false }));
    const timeline = vi.spyOn(historyApi, 'timeline');
    renderPage();
    expect(await screen.findByRole('link', { name: 'Settings → Appearance' })).toHaveAttribute('href', '/settings?tab=appearance');
    expect(timeline).not.toHaveBeenCalled();
  });

  it('shows the topics and asks again for another range', async () => {
    vi.spyOn(historyApi, 'settings').mockResolvedValue(response({ enabled: true }));
    const timeline = vi.spyOn(historyApi, 'timeline').mockResolvedValue(response({ days: 90, topics: timelineTopics }));
    renderPage();
    expect(await screen.findAllByTestId('timeline-row')).toHaveLength(3);
    await userEvent.click(screen.getByRole('button', { name: 'Open only' }));
    expect(screen.getAllByTestId('timeline-row')).toHaveLength(1);
    await userEvent.click(screen.getByRole('button', { name: 'Year' }));
    await waitFor(() => expect(timeline).toHaveBeenLastCalledWith(365));
  });

  it('says so when the history cannot be loaded', async () => {
    vi.spyOn(historyApi, 'settings').mockResolvedValue(response({ enabled: true }));
    vi.spyOn(historyApi, 'timeline').mockRejectedValue(new Error('down'));
    renderPage();
    expect(await screen.findByRole('alert')).toHaveTextContent('The history could not be loaded.');
  });
});
