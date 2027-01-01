import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { AxiosResponse } from 'axios';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { wikiApi } from '../../api';
import { topicsOverviewApi, type TopicsOverview } from '../../lib/topicsOverview';
import { TopicManager } from './TopicManager';
import { groupedOverview, suggestedOverview } from './topics/topicFixtures';

// Shared factory; see src/test/apiMock.ts for why every file must use it.
vi.mock('../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../test/apiMock');
  return mockApiModule(importOriginal);
});

const answer = <T,>(data: T) => ({ data }) as AxiosResponse<T>;

const show = (overview: TopicsOverview, address = 'view=knowledge') => {
  vi.spyOn(topicsOverviewApi, 'get').mockResolvedValue(answer(overview));
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <MemoryRouter initialEntries={[`/memory?tab=topics&${address}`]}>
        <TopicManager />
      </MemoryRouter>
    </QueryClientProvider>
  );
};

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(wikiApi.listPages).mockResolvedValue(answer([]));
});

describe('the groups of the knowledge list', () => {
  it('takes the suggestions as the user changed them, and asks about putting away apart', async () => {
    const decide = vi.spyOn(topicsOverviewApi, 'decideGroups').mockResolvedValue(answer(undefined));
    const user = userEvent.setup();
    show(suggestedOverview);

    expect(await screen.findByText('2 groups for 3 entries. 1 entry only came up in passing, I would put it away.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Look at it' }));
    const name = screen.getByRole('textbox', { name: 'Name of Home and building' });
    await user.clear(name);
    await user.type(name, 'House');
    await user.click(screen.getByRole('button', { name: 'Leave out Energy saving' }));
    await user.click(screen.getByRole('button', { name: 'Leave out Travel insurance' }));
    await user.click(screen.getByRole('button', { name: 'Use all groups' }));
    await waitFor(() =>
      expect(decide).toHaveBeenCalledWith([
        { id: 1, accept: true, name: 'House', entry_ids: [90] },
        { id: 2, accept: false, name: 'Insurance and money', entry_ids: [] },
      ])
    );

    await user.click(screen.getByRole('button', { name: 'Keep them' }));
    await waitFor(() => expect(decide).toHaveBeenLastCalledWith([{ id: 3, accept: false }]));
    await user.click(screen.getByRole('button', { name: 'All knowledge' }));
    expect(await screen.findByRole('list', { name: 'Knowledge' })).toBeInTheDocument();
  });

  it('leaves one line of the offer after "Not now"', async () => {
    const user = userEvent.setup();
    const { unmount } = show(suggestedOverview);
    await user.click(await screen.findByRole('button', { name: 'Not now' }));
    unmount();
    show(suggestedOverview);
    await user.click(await screen.findByRole('button', { name: 'Look at the suggested groups' }));
    expect(screen.getByText('2 groups suggested')).toBeInTheDocument();
  });

  it('folds the groups, and renames and dissolves them', async () => {
    const rename = vi.spyOn(topicsOverviewApi, 'renameGroup').mockResolvedValue(answer(undefined));
    const dissolve = vi.spyOn(topicsOverviewApi, 'dissolveGroup').mockResolvedValue(answer(undefined));
    const user = userEvent.setup();
    show(groupedOverview);

    const home = await screen.findByRole('region', { name: 'Home and building' });
    expect(screen.queryByText('Heat pump X2')).not.toBeInTheDocument();
    await user.click(within(home).getByRole('button', { name: /^Home and building/ }));
    expect(within(home).getByText('Heat pump X2')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Rename Home and building' }));
    await user.type(screen.getByRole('textbox', { name: 'New name of Home and building' }), ' site{Enter}');
    await waitFor(() => expect(rename).toHaveBeenCalledWith(1, 'Home and building site'));
    await user.click(await screen.findByRole('button', { name: 'Dissolve Home and building' }));
    await waitFor(() => expect(dissolve).toHaveBeenCalledWith(1));

    await user.click(screen.getByRole('button', { name: /^Put away/ }));
    expect(screen.getByText('Newsletter team')).toBeInTheDocument();
  });

  it('asks for groups again and says when nothing would answer', async () => {
    vi.spyOn(topicsOverviewApi, 'sortAgain').mockResolvedValue(answer({ entries: 2, enabled: false }));
    const user = userEvent.setup();
    show(groupedOverview);
    await user.click(await screen.findByRole('button', { name: /^Not in a group yet/ }));
    await user.click(screen.getByRole('button', { name: 'Suggest groups for these' }));
    expect(await screen.findByText(/Turn on Wiki synthesis/)).toBeInTheDocument();
  });

  it('moves an entry to a new group and brings back one that is put away', async () => {
    const place = vi.spyOn(topicsOverviewApi, 'place').mockResolvedValue(answer(undefined));
    const user = userEvent.setup();
    const { unmount } = show({ ...groupedOverview, knowledge: groupedOverview.knowledge.map((row) => ({ ...row, page_id: null })) }, 'entry=92');
    await user.click(await screen.findByRole('button', { name: 'Put into a group' }));
    await user.type(screen.getByRole('textbox', { name: 'Put into a group' }), 'Family');
    await user.click(screen.getByRole('button', { name: 'New group “Family”' }));
    await waitFor(() => expect(place).toHaveBeenCalledWith(92, { group: 'Family', put_away: false }));
    await user.click(screen.getByRole('button', { name: 'Put away' }));
    await waitFor(() => expect(place).toHaveBeenLastCalledWith(92, { group: null, put_away: true }));
    unmount();

    show(groupedOverview, 'entry=94');
    await user.click(await screen.findByRole('button', { name: 'Bring back' }));
    await waitFor(() => expect(place).toHaveBeenLastCalledWith(94, { group: null, put_away: false }));
  });
});
