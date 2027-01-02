import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AxiosError, type AxiosResponse } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { connectionsApi, dashboardApi, plannerApi } from '../api';
import { suggestion } from '../components/features/day/dayFixtures';
import { eventCalendars } from '../components/features/planner/eventCalendarFixtures';
import { EVENT_CALENDARS_KEY } from '../lib/eventCalendars';
import { vacationApi } from '../lib/vacationApi';
import { vacationOff } from '../test/vacationFixtures';
import { chatThread } from '../test/chatFixtures';
import { email, event, task } from '../components/features/day/dayFixtures';
import DayPage from './DayPage';

vi.mock('../components/features/day/DayWaiting', () => ({ DayWaiting: () => null }));
vi.mock('../components/features/BriefingWidget', () => ({ BriefingWidget: () => <section aria-label="Briefing" /> }));
// The Day page shows the vacation notice: without this, the real module is loaded first and stays bound
// to the notice for every later test file of the worker.
vi.mock('../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});
vi.mock('../lib/dayPlanApi', () => ({ dayPlanApi: { plan: vi.fn() } }));
vi.mock('../api', async (importOriginal) => {
  const { mockApiModule } = await import('../test/apiMock');
  return mockApiModule(importOriginal);
});

const response = <T,>(data: T) => ({ data }) as AxiosResponse<T>;
/** An hour of the day `days` from today, in local time. */
const at = (days: number, hour: number) => {
  const day = new Date();
  day.setDate(day.getDate() + days);
  day.setHours(hour, 0, 0, 0);
  return day.toISOString();
};
const connected = (google: boolean, configured = true) =>
  response({ google: { configured, connected: google }, microsoft: { configured: false, connected: false } } as never);

const renderPage = (queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })) =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <DayPage />
      </MemoryRouter>
    </QueryClientProvider>
  );

describe('DayPage', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.mocked(vacationApi.get).mockResolvedValue(response(vacationOff));
    vi.mocked(plannerApi.getEvents).mockResolvedValue(response([event(1, 'Dentist', at(1, 10), at(1, 11))]));
    vi.mocked(plannerApi.getTasks).mockResolvedValue(
      response([task(3, 'Slides', at(1, 14), { status: 'In Progress' }), task(4, 'Winter tyres', null), task(5, 'Jira bug', at(0, 23), { read_only: true, source_label: 'Jira' })])
    );
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(response([]));
    vi.mocked(plannerApi.getAccounts).mockResolvedValue(response([]));
    vi.mocked(dashboardApi.getImportantEmails).mockResolvedValue(response([email(9, 'City Power <bills@example.org>', 'Your bill')]));
    vi.mocked(dashboardApi.getWhatsAppMessages).mockResolvedValue(response([]));
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(connected(false));
  });

  // Regression: the Planner asked without a range, which the server answers with today's events only,
  // so it said "No events yet" with a dentist appointment on the next day.
  it('asks for the coming days and shows tomorrow\'s event', async () => {
    renderPage();
    const tomorrow = await screen.findByRole('region', { name: /^Tomorrow/ });
    expect(within(tomorrow).getByText('Dentist')).toBeInTheDocument();
    const { start, end } = vi.mocked(plannerApi.getEvents).mock.calls[0][0];
    expect(new Date(start).getTime()).toBeLessThan(new Date(at(0, 0)).getTime());
    expect(new Date(end).getTime()).toBeGreaterThan(new Date(at(13, 12)).getTime());
  });

  it('shows the briefing card on the page', async () => {
    renderPage();
    expect(await screen.findByRole('region', { name: 'Briefing' })).toBeInTheDocument();
  });

  it('ticks a task off and takes it back', async () => {
    vi.mocked(plannerApi.updateLocalTask).mockResolvedValue(response(task(3, 'Slides', null)));
    const user = userEvent.setup();
    renderPage();
    await user.click(await screen.findByRole('checkbox', { name: 'Mark Slides done' }));
    await waitFor(() => expect(plannerApi.updateLocalTask).toHaveBeenLastCalledWith(3, { status: 'Done' }));
    await user.click(await screen.findByRole('button', { name: 'Undo' }));
    await waitFor(() => expect(plannerApi.updateLocalTask).toHaveBeenLastCalledWith(3, { status: 'In Progress' }));
    await waitFor(() => expect(screen.queryByText('Done: Slides')).not.toBeInTheDocument());
  });

  it('asks about the thread of a task that was ticked off while the thread works', async () => {
    // In the cache, not through the API: the module that lists the threads may be loaded without the mock.
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    queryClient.setQueryDefaults(['conversations'], { enabled: false });
    queryClient.setQueryData(['conversations'], [
      chatThread({ state: 'running', close_asked: true, todo: { id: 3, title: 'Slides', done: true } }),
    ]);
    renderPage(queryClient);
    expect(await screen.findByText('“Slides” is ticked off. The thread is still working on it.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close both' })).toBeInTheDocument();
  });

  it('keeps imported tasks read-only and lists undated ones apart', async () => {
    renderPage();
    expect(await screen.findByText('Jira bug')).toBeInTheDocument();
    expect(screen.queryByRole('checkbox', { name: 'Mark Jira bug done' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Delete Jira bug' })).not.toBeInTheDocument();
    expect(within(screen.getByRole('region', { name: 'No date' })).getByText('Winter tyres')).toBeInTheDocument();
  });

  it('answers a suggested change under its event, and a new one on its own', async () => {
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(
      response([
        suggestion(7, 'Dentist', { suggestion_type: 'event_update', target_event_id: 1, start_time: at(1, 11) }),
        suggestion(8, 'Pay the bill'),
      ])
    );
    vi.mocked(plannerApi.approveSuggestion).mockResolvedValue(response(suggestion(7, 'Dentist')));
    vi.mocked(plannerApi.dismissSuggestion).mockResolvedValue(response(suggestion(8, 'Pay the bill')));
    const user = userEvent.setup();
    renderPage();
    const tomorrow = await screen.findByRole('region', { name: /^Tomorrow/ });
    await user.click(await within(tomorrow).findByRole('button', { name: 'Accept: Dentist' }));
    await waitFor(() => expect(plannerApi.approveSuggestion).toHaveBeenCalledWith(7));
    await user.click(within(screen.getByRole('region', { name: 'Suggestions' })).getByRole('button', { name: 'Skip: Pay the bill' }));
    await waitFor(() => expect(plannerApi.dismissSuggestion).toHaveBeenCalledWith(8));
  });

  it('shows a longer event on each of its days, with one place to answer a change', async () => {
    vi.mocked(plannerApi.getEvents).mockResolvedValue(response([event(7, 'Trip', at(1, 9), at(3, 18))]));
    vi.mocked(plannerApi.getSuggestions).mockResolvedValue(
      response([suggestion(8, 'Trip', { suggestion_type: 'event_update', target_event_id: 7, start_time: at(1, 11) })])
    );
    renderPage();
    const rows = (await screen.findAllByText('Trip')).map((title) => title.closest('li')!);
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent('All day');
    expect(rows[2]).toHaveTextContent('until');
    expect(screen.getAllByRole('button', { name: 'Accept: Trip' })).toHaveLength(1);
    expect(within(rows[0]).getByRole('button', { name: 'Accept: Trip' })).toBeInTheDocument();
  });

  it('adds a task without a time, and an event with one', async () => {
    vi.mocked(plannerApi.createLocalTask).mockResolvedValue(response(task(10, 'Call', null)));
    vi.mocked(plannerApi.createLocalEvent).mockResolvedValue(response(event(11, 'Lunch', at(2, 12), at(2, 13))));
    const user = userEvent.setup();
    renderPage();
    expect(screen.queryByRole('button', { name: 'Add task' })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Title'), 'Call{Enter}');
    await waitFor(() => expect(plannerApi.createLocalTask).toHaveBeenCalledWith({ title: 'Call', due_at: null }));
    await waitFor(() => expect(screen.getByLabelText('Title')).toHaveValue(''));

    await user.type(screen.getByLabelText('Title'), 'Lunch');
    expect(screen.getByRole('button', { name: 'Add event' })).toBeDisabled();
    await user.type(screen.getByLabelText('When'), '2027-01-02T23:30');
    await user.type(screen.getByLabelText('Until'), '00:15');
    await user.click(screen.getByRole('button', { name: 'Add event' }));
    // An end earlier than the start is on the next day.
    await waitFor(() =>
      expect(plannerApi.createLocalEvent).toHaveBeenCalledWith({
        title: 'Lunch', start_time: new Date('2027-01-02T23:30').toISOString(), end_time: new Date('2027-01-03T00:15').toISOString(),
        calendar_id: null,
      })
    );
  });

  it('says which calendar each event is in once there are several, and adds an event to the chosen one', async () => {
    const google = { read_only: true, source: 'imported', source_label: 'Google Calendar' } as const;
    vi.mocked(plannerApi.getEvents).mockResolvedValue(
      response([
        event(1, 'Own', at(1, 8), at(1, 9), { calendar_name: 'Janus' }),
        event(2, 'Zoo', at(1, 10), at(1, 11), { ...google, calendar_name: 'Family', calendar_color: '#ff8800' }),
        event(3, 'Unnamed', at(1, 12), at(1, 13), google),
      ])
    );
    vi.mocked(plannerApi.createLocalEvent).mockRejectedValueOnce(
      Object.assign(new AxiosError('x'), { response: { data: { detail: 'Google is busy right now.' } } })
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
    queryClient.setQueryData(EVENT_CALENDARS_KEY, eventCalendars('family'));
    const user = userEvent.setup();
    renderPage(queryClient);

    const row = (title: string) => screen.getByText(title).closest('li')!;
    await screen.findByText('Zoo');
    expect(row('Own')).toHaveTextContent('Calendar: Janus');
    expect(row('Zoo')).toHaveTextContent('Calendar: Family');
    expect(row('Unnamed')).toHaveTextContent('Calendar: Google Calendar');

    await user.type(screen.getByLabelText('Title'), 'Lunch');
    await user.type(screen.getByLabelText('When'), '2027-01-02T12:00');
    const target = screen.getByLabelText('Calendar for the event');
    expect(target).toHaveDisplayValue('Calendar: Family');
    await user.selectOptions(target, 'Calendar: Work');
    await user.click(screen.getByRole('button', { name: 'Add event' }));
    expect(vi.mocked(plannerApi.createLocalEvent).mock.lastCall?.[0].calendar_id).toBe('work');
    expect(await screen.findByRole('alert')).toHaveTextContent('Google is busy right now.');
    // Nothing the user typed is lost.
    expect(screen.getByLabelText('Title')).toHaveValue('Lunch');
  });

  it('shows the mail that matters without its address, and offers a calendar only when none is connected', async () => {
    renderPage();
    expect(await screen.findByRole('link', { name: /Your bill/ })).toHaveAttribute('href', '/emails?email=9');
    expect(screen.getByText('City Power')).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'Connect a calendar' })).toHaveAttribute('href', '/settings?tab=connections&sub=calendar');
    expect(screen.queryByRole('button', { name: 'Sync now' })).not.toBeInTheDocument();
  });

  it('does not offer to connect a calendar on a server without Google or Microsoft', async () => {
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(connected(false, false));
    renderPage();
    expect(await screen.findByText(/Only your own events and tasks/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Connect a calendar' })).not.toBeInTheDocument();
  });

  it('names only the connected provider, and hides a sync problem until it is news again', async () => {
    const calendar = { id: 1, name: 'Google Calendar', provider: 'google_calendar', is_active: true, last_sync_at: null };
    const tasks = { id: 2, name: 'Google Tasks', provider: 'google_tasks', is_active: true, last_sync_at: null, last_sync_error: 'token expired' };
    vi.mocked(connectionsApi.getOverview).mockResolvedValue(connected(true));
    vi.mocked(plannerApi.getAccounts).mockResolvedValue(response([calendar, tasks]));
    vi.mocked(plannerApi.syncNow).mockResolvedValue(response({ synced_accounts: 2, errors: ['Google Tasks: token expired'] } as never));
    const user = userEvent.setup();
    const problem = 'Google Tasks: token expired';
    const page = renderPage();
    expect(await screen.findByText('Google, not synced yet')).toBeInTheDocument();
    expect(screen.queryByText(/Outlook/)).not.toBeInTheDocument();
    expect(screen.getByText(problem)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Hide the problem with Google Tasks' }));
    expect(screen.queryByText(problem)).not.toBeInTheDocument();
    page.unmount();
    const again = renderPage();
    expect(await screen.findByText('Google, not synced yet')).toBeInTheDocument();
    expect(screen.queryByText(problem)).not.toBeInTheDocument();

    // It synced in between and failed again: that is a new problem.
    again.unmount();
    vi.mocked(plannerApi.getAccounts).mockResolvedValue(response([calendar, { ...tasks, last_sync_at: '2027-01-02T10:00:00' }]));
    renderPage();
    await user.click(await screen.findByRole('button', { name: 'Hide the problem with Google Tasks' }));
    await user.click(screen.getByRole('button', { name: 'Sync now' }));
    expect(await screen.findByText(problem)).toBeInTheDocument();
  });

  it('says so when the plan cannot be loaded', async () => {
    vi.mocked(plannerApi.getEvents).mockRejectedValue(new Error('down'));
    renderPage();
    expect(await screen.findByText('Your plan could not be loaded completely.')).toBeInTheDocument();
    expect(screen.queryByText('Nothing planned.')).not.toBeInTheDocument();
  });
});
