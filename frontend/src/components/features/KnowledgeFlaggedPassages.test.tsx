import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi, type MockInstance } from 'vitest';
import { knowledgeFlaggedApi } from '../../lib/knowledgeFlagged';
import type { KnowledgeFlaggedPage } from '../../types';
import { KnowledgeFlaggedPassages } from './KnowledgeFlaggedPassages';

/** A batch with one passage per id. */
const batch = (ids: number[], next: number | null): { data: KnowledgeFlaggedPage } => ({
  data: {
    passages: ids.map((id) => ({
      chunk_id: id,
      source: { id, type: 'email', title: `Mail ${id}`, date: null },
      rules: ['role_spoofing'],
      before: 'Hi <b>there</b>\n',
      match: `assistant: ${id}`,
      after: ' bye',
    })),
    checked: 300,
    total: 900,
    next_before: next,
  },
});

const renderList = () =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <KnowledgeFlaggedPassages />
    </QueryClientProvider>,
  );

describe('KnowledgeFlaggedPassages', () => {
  // A spy on the shared object, not vi.mock: test files share one module registry (see src/test/apiMock.ts).
  let listFlagged: MockInstance<typeof knowledgeFlaggedApi.list>;
  beforeEach(() => {
    listFlagged = vi.spyOn(knowledgeFlaggedApi, 'list');
  });
  afterEach(() => listFlagged.mockRestore());

  it('checks nothing before the user asks, then reads batch after batch to the end', async () => {
    listFlagged
      .mockResolvedValueOnce(batch([], 600) as never)
      .mockResolvedValueOnce(batch([500], 300) as never)
      .mockResolvedValueOnce(batch([], null) as never);
    const { container } = renderList();
    expect(listFlagged).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Check passages' }));
    expect(await screen.findByText('900 of 900 passages checked, 1 flagged.')).toBeInTheDocument();
    expect(listFlagged.mock.calls.map(([before]) => before)).toEqual([null, 600, 300]);
    expect(screen.queryByRole('button', { name: /Check/ })).not.toBeInTheDocument();
    // Other people's text: marked, never rendered as markup, and hidden from Janus's page outline.
    expect(container.querySelector('mark')).toHaveTextContent('assistant: 500');
    expect(container.querySelector('b')).toBeNull();
    expect(screen.getByRole('list').closest('[data-janus-private]')).not.toBeNull();
  });

  it('pauses once there is enough to look at', async () => {
    const ids = Array.from({ length: 20 }, (_, index) => 900 - index);
    listFlagged.mockResolvedValueOnce(batch(ids, 600) as never).mockResolvedValueOnce(batch([5], null) as never);
    renderList();
    await userEvent.click(screen.getByRole('button', { name: 'Check passages' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Check older passages' }));
    expect(await screen.findByText(/21 flagged/)).toBeInTheDocument();
    expect(listFlagged).toHaveBeenCalledTimes(2);
  });

  it('keeps what it found when a later batch fails, and tries again', async () => {
    listFlagged
      .mockResolvedValueOnce(batch([700], 600) as never)
      .mockRejectedValueOnce(new Error('down'))
      .mockResolvedValueOnce(batch([400], null) as never);
    renderList();
    await userEvent.click(screen.getByRole('button', { name: 'Check passages' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The check failed.');
    expect(screen.getByText('Mail 700')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Mail 400')).toBeInTheDocument();
  });
});
