import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { searchApi } from '../../../lib/searchApi';
import { openSearch } from './openSearch';
import { hitEntries, matchingPages, pageEntries } from './searchEntries';
import { SearchPalette } from './SearchPalette';

vi.mock('../../../lib/searchApi', () => ({ searchApi: { search: vi.fn() } }));
vi.mock('../../layout/useNavItems', () => ({
  useNavItems: () => [
    { name: 'Chat', path: '/chat', icon: () => null },
    { name: 'Day', path: '/day', icon: () => null },
  ],
}));

const Where: React.FC = () => {
  const location = useLocation();
  return <output aria-label="Location">{location.pathname + location.search}</output>;
};

const show = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/chat']}>
        <SearchPalette />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>
  );

const found = (hits: unknown[], notSearched: unknown[] = []) => ({ data: { hits, searched: ['mail'], not_searched: notSearched } }) as never;

describe('SearchPalette', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(searchApi.search).mockResolvedValue(
      found([
        { source: 'mail', id: 7, title: 'Closing days in February', snippet: 'The daycare is closed.', when: '2026-12-30' },
        { source: 'tasks', id: 3, title: 'Ask the daycare', snippet: '' },
        { source: 'whatsapp', id: 9, title: 'No page for this', snippet: '' },
      ])
    );
  });

  it('opens on Ctrl+K and on Cmd+K, closes on the same keys, and starts empty each time', async () => {
    show();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    await userEvent.type(screen.getByRole('combobox', { name: 'Search Janus' }), 'da');
    fireEvent.keyDown(window, { key: 'K', metaKey: true });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    act(() => openSearch());
    expect(screen.getByRole('combobox', { name: 'Search Janus' })).toHaveValue('');
    expect(screen.getByRole('combobox', { name: 'Search Janus' })).toHaveFocus();
  });

  it('finds pages at once and stored things after a pause, and Enter opens the chosen line', async () => {
    show();
    act(() => openSearch());
    const field = screen.getByRole('combobox', { name: 'Search Janus' });

    await userEvent.type(field, 'da');
    const list = screen.getByRole('listbox', { name: 'Results' });
    expect(within(list).getByRole('option', { name: /Day.*Page/ })).toHaveAttribute('aria-selected', 'true');

    await userEvent.type(field, 'ycare');
    await waitFor(() => expect(searchApi.search).toHaveBeenCalledWith('daycare'));
    const options = await within(list).findAllByRole('option');
    expect(options.map((option) => option.textContent)).toEqual([
      'Closing days in FebruaryMail · 2026-12-30The daycare is closed.',
      'Ask the daycareTask',
    ]);

    await userEvent.keyboard('{ArrowDown}{ArrowDown}{Enter}');
    expect(screen.getByRole('status', { name: 'Location' })).toHaveTextContent('/emails?email=7');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('opens a line on a click and says what was not searched or not found', async () => {
    vi.mocked(searchApi.search).mockResolvedValue(found([], [{ source: 'mail', reason: 'failed (OperationalError)' }]));
    show();
    act(() => openSearch());

    await userEvent.type(screen.getByRole('combobox', { name: 'Search Janus' }), 'xyz');
    expect(await screen.findByText('Not searched: mail.')).toBeInTheDocument();
    expect(screen.getByText('Nothing found for "xyz".')).toBeInTheDocument();

    await userEvent.clear(screen.getByRole('combobox', { name: 'Search Janus' }));
    await userEvent.type(screen.getByRole('combobox', { name: 'Search Janus' }), 'chat');
    await userEvent.click(screen.getByRole('option', { name: /Chat.*Page/ }));
    expect(screen.getByRole('status', { name: 'Location' })).toHaveTextContent('/chat');
  });
});

describe('search entries', () => {
  it('names the pages of the app and of Settings', () => {
    const pages = pageEntries([{ name: 'Chat', path: '/chat', icon: (() => null) as never }]);

    expect(matchingPages(pages, 'mail').map((entry) => entry.path)).toEqual(['/emails', '/settings?tab=connections&sub=mail']);
    expect(matchingPages(pages, 'settings appear').map((entry) => entry.path)).toEqual(['/settings?tab=appearance']);
    expect(matchingPages(pages, '  ')).toEqual([]);
  });

  it('leads a hit to the page that shows it and drops a source without a page', () => {
    const entries = hitEntries([
      { source: 'mail', id: 7, title: 'A', snippet: '', when: null },
      { source: 'topics', id: 2, title: 'B', snippet: '' },
      { source: 'whatsapp', id: 9, title: 'C', snippet: '' },
    ]);

    expect(entries.map((entry) => [entry.path, entry.detail])).toEqual([
      ['/emails?email=7', 'Mail'],
      ['/memory?tab=topics', 'Topic'],
    ]);
  });
});
