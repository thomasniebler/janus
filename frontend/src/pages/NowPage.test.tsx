import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { dashboardApi, plannerApi } from '../api';
import { email, event, task } from '../components/features/now/nowFixtures';
import { triggerProposalCountQueryKey } from '../components/features/triggers/triggerProposalCount';
import { createPageContextStore, PageContextStoreContext } from '../contexts/pageContext';
import { coachesApi, type Coach } from '../lib/coachesApi';
import { questionApi } from '../lib/questionApi';
import { vacationApi } from '../lib/vacationApi';
import { runningCoach } from '../test/coachFixtures';
import { stubMatchMedia } from '../test/matchMedia';
import { vacationOff } from '../test/vacationFixtures';
import type { ConversationSummary, PlannerSuggestion } from '../types';
import NowPage from './NowPage';

vi.mock('../api', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

// The owl's mood reads vacation mode. Under `isolate: false`, loading `useVacation` here with the
// real client would leave it bound to that client and break Vacation.test.tsx.
vi.mock('../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

const suggestion = (id: number, title: string, type: PlannerSuggestion['suggestion_type'] = 'task'): PlannerSuggestion => ({
  id, suggestion_type: type, status: 'pending', source: 'email_agent', title, reason: 'She needs it soon.', all_day: false,
  source_email_sender: 'Anna Berg', created_at: '2026-12-28T06:00:00Z', updated_at: '2026-12-28T06:00:00Z',
});

const inHours = (hours: number) => new Date(Date.now() + hours * 3_600_000).toISOString();

const renderNow = (conversations: ConversationSummary[] = [], store = createPageContextStore(), coaches: Coach[] = []) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  // Queries of modules that other test files share are seeded (see `triggerProposalCount.ts`).
  queryClient.setQueryDefaults(['conversations'], { staleTime: Infinity });
  queryClient.setQueryDefaults(['coaches'], { staleTime: Infinity });
  queryClient.setQueryData(['coaches'], { coaches, google_connected: false, drive_allowed: false });
  queryClient.setQueryDefaults(triggerProposalCountQueryKey, { staleTime: Infinity });
  queryClient.setQueryData(['conversations'], conversations);
  queryClient.setQueryData(triggerProposalCountQueryKey, { open: 0 });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <PageContextStoreContext.Provider value={store}>
          <NowPage />
        </PageContextStoreContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>
  );
};

const ok = <T,>(data: T) => ({ data }) as never;

describe('NowPage', () => {
  beforeEach(() => {
    stubMatchMedia(true);
    vi.mocked(plannerApi.getSuggestions).mockReset().mockResolvedValue(ok([]));
    vi.mocked(plannerApi.approveSuggestion).mockReset().mockResolvedValue(ok({}));
    vi.mocked(plannerApi.dismissSuggestion).mockReset().mockResolvedValue(ok({}));
    vi.mocked(dashboardApi.getSchedule).mockReset().mockResolvedValue(ok([]));
    vi.mocked(dashboardApi.getTasks).mockReset().mockResolvedValue(ok([]));
    vi.mocked(vacationApi.get).mockReset().mockResolvedValue(ok(vacationOff));
    vi.mocked(dashboardApi.getImportantEmails).mockReset().mockResolvedValue(ok([]));
  });
  afterEach(() => vi.unstubAllGlobals());

  it('answers a coach right on the card and then has nothing left to ask', async () => {
    const report = vi.spyOn(coachesApi, 'report').mockResolvedValue(ok({ ...runningCoach, question: null }));
    renderNow([], createPageContextStore(), [runningCoach]);

    const card = await screen.findByRole('region', { name: 'Next question' });
    expect(within(card).getByRole('heading', { level: 1, name: 'How did it go today?' })).toBeInTheDocument();
    expect(within(card).getByText('Running, 45 min planned')).toBeInTheDocument();
    await userEvent.setup().click(within(card).getByRole('radio', { name: 'As planned' }));
    await userEvent.setup().click(within(card).getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(screen.queryByText('How did it go today?')).not.toBeInTheDocument());
    expect(report).toHaveBeenCalledWith(1, '2027-03-04', expect.objectContaining({ result: 'as_planned' }));
    report.mockRestore();
  });

  it('asks one question at a time and brings the next after an answer', async () => {
    vi.mocked(plannerApi.getSuggestions)
      .mockResolvedValueOnce(ok([suggestion(1, 'Sign the contract'), suggestion(2, 'Parents’ evening', 'event')]))
      .mockResolvedValue(ok([suggestion(2, 'Parents’ evening', 'event')]));
    renderNow();

    expect(await screen.findByRole('heading', { level: 1, name: 'Add “Sign the contract” to your tasks?' })).toBeInTheDocument();
    expect(screen.queryByText(/Parents’ evening/)).not.toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Janus the owl: 2 things need you' })).toHaveTextContent('2');

    await userEvent.setup().click(screen.getByRole('button', { name: 'Yes, add it' }));
    expect(plannerApi.approveSuggestion).toHaveBeenCalledWith(1);
    expect(await screen.findByRole('heading', { name: 'Put “Parents’ evening” in your calendar?' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Later' })).not.toBeInTheDocument();
  });

  it('dismisses on No, and Later only moves the question back', async () => {
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(ok([suggestion(1, 'First'), suggestion(2, 'Second')]));
    renderNow();
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Later' }));
    expect(screen.getByRole('heading', { name: 'Add “Second” to your tasks?' })).toBeInTheDocument();
    expect(plannerApi.dismissSuggestion).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Later' }));
    expect(screen.getByRole('heading', { name: 'Add “First” to your tasks?' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'No' }));
    expect(plannerApi.dismissSuggestion).toHaveBeenCalledWith(1);
  });

  it('keeps the question and says so when the answer could not be saved', async () => {
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(ok([suggestion(1, 'First')]));
    vi.mocked(plannerApi.approveSuggestion).mockRejectedValue(new Error('offline'));
    renderNow();
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Yes, add it' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work. Please try again.');
    expect(screen.getByRole('heading', { name: 'Add “First” to your tasks?' })).toBeInTheDocument();
  });

  it('skips what Janus wrote without opening it', async () => {
    // A spy, not a module mock: the module registry is shared between test files (`isolate: false`).
    vi.spyOn(questionApi, 'skip').mockReset().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(ok(undefined));
    renderNow([
      { id: 9, title: 'Bill', created_at: '2026-12-28T06:00:00Z', updated_at: '2026-12-28T06:00:00Z', origin: 'janus', unread: true },
    ]);
    const user = userEvent.setup();
    expect(await screen.findByRole('link', { name: 'Read it' })).toHaveAttribute('href', '/chat?conversation=9');
    await user.click(screen.getByRole('button', { name: 'Skip' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That did not work.');
    await user.click(screen.getByRole('button', { name: 'Skip' }));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    expect(questionApi.skip).toHaveBeenCalledTimes(2);
    expect(questionApi.skip).toHaveBeenCalledWith(9);
  });

  it('puts a tool call that waits for approval first', async () => {
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(ok([suggestion(1, 'First')]));
    const { container } = renderNow([
      { id: 9, title: 'Contract', created_at: '2026-12-28T06:00:00Z', updated_at: '2026-12-28T06:00:00Z', origin: 'user', activity: 'approval' },
    ]);
    expect(await screen.findByText('Then 1 more.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'May I go on?' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Take a look' })).toHaveAttribute('href', '/chat?conversation=9');
    expect(container.querySelector('[data-owl-mood="alert"]')).toBeInTheDocument();
  });

  it.each([true, false])('shows the day ahead and the important mail (wide=%s)', async (isWide) => {
    stubMatchMedia(isWide);
    vi.mocked(dashboardApi.getSchedule).mockResolvedValue(ok([event(1, 'Dentist', inHours(1), inHours(2))]));
    vi.mocked(dashboardApi.getTasks).mockResolvedValue(ok([task(2, 'Tax return', inHours(-30))]));
    vi.mocked(dashboardApi.getImportantEmails).mockResolvedValue(ok([email(5, 'Anna Berg', 'Contract')]));
    renderNow();

    const day = within(await screen.findByRole('list', { name: 'Your day ahead' }));
    await waitFor(() => expect(day.getAllByRole('listitem')).toHaveLength(2));
    expect(day.getAllByRole('listitem')[0]).toHaveTextContent('OverdueTax return');
    expect(await screen.findByRole('link', { name: /Anna Berg/ })).toHaveAttribute('href', '/emails?email=5');
    expect(screen.getByRole('link', { name: 'All widgets' })).toHaveAttribute('href', '/dashboard');
  });

  it('is content when nothing is left', async () => {
    const { container } = renderNow();
    expect(await screen.findByRole('heading', { name: 'Nothing needs you.' })).toBeInTheDocument();
    expect(screen.getByText('Nothing else is planned.')).toBeInTheDocument();
    await waitFor(() => expect(container.querySelector('[data-owl-mood="happy"]')).toBeInTheDocument());
  });

  it('does not call the day done while a task is overdue', async () => {
    vi.mocked(dashboardApi.getTasks).mockResolvedValue(ok([task(2, 'Tax return', inHours(-30))]));
    const { container } = renderNow();
    expect(await screen.findByText('Tax return')).toBeInTheDocument();
    expect(await screen.findByText('I will speak up when something comes in.')).toBeInTheDocument();
    expect(container.querySelector('[data-owl-mood="awake"]')).toBeInTheDocument();
  });

  it('tells Janus only about the items it shows', async () => {
    const over = event(1, 'Over', inHours(-2), inHours(-1));
    const ahead = [2, 3, 4, 5, 6].map((id) => event(id, `Event ${id}`, inHours(id), inHours(id + 0.5)));
    vi.mocked(dashboardApi.getSchedule).mockResolvedValue(ok([over, ...ahead]));
    vi.mocked(dashboardApi.getTasks).mockResolvedValue(
      ok([task(7, 'Undated', null), task(8, 'Late', inHours(-30), { children: [task(9, 'Hidden subtask', null)] })])
    );
    vi.mocked(dashboardApi.getImportantEmails).mockResolvedValue(ok([1, 2, 3, 4].map((id) => email(id, 'Anna', `Mail ${id}`))));
    const store = createPageContextStore();
    const { container } = renderNow([], store);
    await screen.findByText('Late');
    await screen.findByText('Event 2');
    await screen.findByText('Mail 3');

    const rendered = [...container.querySelectorAll('[data-ui-item]')].map((node) => node.getAttribute('data-ui-item'));
    const published = store.current('/', '').visible_items?.map((item) => `${item.type}:${item.id}`);
    expect(published?.sort()).toEqual(rendered.sort());
    expect(rendered).toHaveLength(7);
  });

  it('looks sick instead of content when the planner cannot be read', async () => {
    vi.mocked(dashboardApi.getSchedule).mockRejectedValue(new Error('offline'));
    const { container } = renderNow();
    expect(await screen.findByText('Your day could not be loaded.')).toBeInTheDocument();
    expect(container.querySelector('[data-owl-mood="sick"]')).toBeInTheDocument();
  });
});
