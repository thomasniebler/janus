import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { plannerApi } from '../../../api';
import { connectionsApi } from '../../../connectionsApi';
import { remindersApi, taskBackendsApi, type TaskBackends } from '../../../lib/taskBackendsApi';
import { ReadOnlyTasksNotice } from './ReadOnlyTasksNotice';
import { ReminderList } from './ReminderList';
import { TaskHomeCard } from './TaskHomeCard';
import { reminder, taskBackends } from './taskBackendFixtures';

// The shared API mock, like every other file that renders TaskSyncStatus: with `isolate: false`, DayPage.test may
// load that component first, and it then keeps the mocked `plannerApi` while a spy here would sit on the real one.
vi.mock('../../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../../test/apiMock');
  return mockApiModule(importOriginal);
});

const show = (children: React.ReactNode) =>
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>{children}</QueryClientProvider>
    </MemoryRouter>
  );

const serve = (backends: TaskBackends) => {
  vi.spyOn(taskBackendsApi, 'get').mockResolvedValue({ data: backends } as never);
  return vi.spyOn(taskBackendsApi, 'choose').mockResolvedValue({ data: backends } as never);
};

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
});
afterEach(() => vi.restoreAllMocks());

describe('TaskHomeCard', () => {
  it('asks what to do with the open tasks before it switches, and moves them', async () => {
    const choose = serve(taskBackends());
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    expect(await screen.findByText(/Not chosen yet/)).toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: /Google Tasks/ }));
    expect(choose).not.toHaveBeenCalled();
    const dialog = screen.getByRole('dialog', { name: 'Move your tasks to Google Tasks?' });
    // Tasks that were only in Janus have no original to delete.
    expect(within(dialog).queryByRole('checkbox')).not.toBeInTheDocument();
    await user.click(within(dialog).getByRole('button', { name: 'Move 3 tasks' }));

    expect(choose).toHaveBeenCalledWith({ backend: 'google', move: true, delete_originals: false });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('deletes the originals at a service only when told to', async () => {
    const choose = serve(taskBackends({ chosen: 'google' }));
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    await user.click(await screen.findByRole('radio', { name: /Janus/ }));
    await user.click(screen.getByRole('checkbox', { name: /Then delete them in Google Tasks/ }));
    await user.click(screen.getByRole('button', { name: 'Move 12 tasks' }));
    expect(choose).toHaveBeenCalledWith({ backend: 'local', move: true, delete_originals: true });
  });

  it('switches without moving, or not at all', async () => {
    const choose = serve(taskBackends());
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    await user.click(await screen.findByRole('radio', { name: /Google Tasks/ }));
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(choose).not.toHaveBeenCalled();
    await user.click(screen.getByRole('radio', { name: /Google Tasks/ }));
    await user.click(screen.getByRole('button', { name: 'Switch without moving' }));
    expect(choose).toHaveBeenCalledWith({ backend: 'google', move: false, delete_originals: false });
  });

  it('switches at once when there is nothing to move, and says why it failed', async () => {
    const backends = taskBackends();
    backends.options[0].open_tasks = 0;
    const choose = serve(backends).mockRejectedValue(new Error('down'));
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    await user.click(await screen.findByRole('radio', { name: /Google Tasks/ }));
    expect(choose).toHaveBeenCalledWith({ backend: 'google', move: false, delete_originals: false });
    expect(await screen.findByRole('alert')).toHaveTextContent('That could not be saved');
  });

  it('shows what was left behind and what is still on the way', async () => {
    const choose = serve(taskBackends({ chosen: 'google', unsent: 1 }));
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    expect(await screen.findByText('1 change is still on the way.')).toBeInTheDocument();
    expect(screen.getByText(/3 open tasks still in Janus/)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Move here' }));
    expect(screen.queryByRole('button', { name: 'Switch without moving' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Move 3 tasks' }));
    expect(choose).toHaveBeenCalledWith({ backend: 'google', move: true, delete_originals: false });
  });

  it('lets the user allow changes first, and goes on with the pick afterwards', async () => {
    serve(taskBackends({}, 'read'));
    const signIn = vi.spyOn(connectionsApi, 'getTasksAuthUrl').mockResolvedValue({ data: { url: '#signed-in' } } as never);
    const user = userEvent.setup();
    const { unmount } = show(<TaskHomeCard />);
    expect(await screen.findByRole('radio', { name: /Google Tasks/ })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Allow changes in Google Tasks' }));
    await waitFor(() => expect(window.location.hash).toBe('#signed-in'));
    expect(signIn).toHaveBeenCalledWith('google');
    unmount();

    serve(taskBackends());
    show(<TaskHomeCard />);
    expect(await screen.findByRole('dialog', { name: 'Move your tasks to Google Tasks?' })).toBeInTheDocument();
  });

  it('chooses the place right after the sign-in when there is nothing to move', async () => {
    window.sessionStorage.setItem('janus.wantedTaskBackend', 'google');
    const backends = taskBackends();
    backends.options[0].open_tasks = 0;
    const choose = serve(backends);
    show(<TaskHomeCard />);
    await waitFor(() => expect(choose).toHaveBeenCalledWith({ backend: 'google', move: false, delete_originals: false }));
    expect(choose).toHaveBeenCalledTimes(1);
  });

  it('says when the tasks were fetched, and fetches them on request', async () => {
    serve(taskBackends({ chosen: 'google', last_sync_at: '2026-12-31T08:00:00' }));
    const syncNow = vi.spyOn(plannerApi, 'syncNow').mockRejectedValueOnce(new Error('down')).mockResolvedValue({ data: {} } as never);
    const user = userEvent.setup();
    show(<TaskHomeCard />);
    expect(await screen.findByText(/^Tasks from Google Tasks, synced /)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Sync now' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The sync failed');
    await user.click(screen.getByRole('button', { name: 'Sync now' }));
    await waitFor(() => expect(taskBackendsApi.get).toHaveBeenCalledTimes(2));
    expect(syncNow).toHaveBeenCalledTimes(2);
  });

  it('says that a connected service is left out while the tasks live in Janus', async () => {
    serve(taskBackends({ chosen: 'local' }));
    show(<TaskHomeCard />);
    expect(await screen.findByText('Your tasks live in Janus. Google Tasks is not synced.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sync now' })).not.toBeInTheDocument();
  });

  it('is not there when tasks can only live in Janus', async () => {
    const backends = taskBackends();
    serve({ ...backends, options: backends.options.slice(0, 1) });
    show(<TaskHomeCard />);
    await waitFor(() => expect(taskBackendsApi.get).toHaveBeenCalled());
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
  });
});

describe('ReadOnlyTasksNotice', () => {
  it('leads to the choice, and stays away once put off', async () => {
    serve(taskBackends({}, 'read'));
    const user = userEvent.setup();
    const { unmount } = show(<ReadOnlyTasksNotice />);
    expect(await screen.findByRole('link', { name: 'Choose where they live' })).toHaveAttribute('href', expect.stringContaining('task-home'));
    await user.click(screen.getByRole('button', { name: 'Not now' }));
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
    unmount();
    show(<ReadOnlyTasksNotice />);
    await waitFor(() => expect(taskBackendsApi.get).toHaveBeenCalledTimes(2));
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });

  it('is not shown after the choice', async () => {
    serve(taskBackends({ chosen: 'local' }, 'read'));
    show(<ReadOnlyTasksNotice />);
    await waitFor(() => expect(taskBackendsApi.get).toHaveBeenCalled());
    expect(screen.queryByRole('link')).not.toBeInTheDocument();
  });
});

describe('ReminderList', () => {
  it('ticks a reminder off and takes that back', async () => {
    let open = [reminder()];
    vi.spyOn(remindersApi, 'list').mockImplementation(async () => ({ data: open }) as never);
    const complete = vi.spyOn(remindersApi, 'complete').mockImplementation(async () => ((open = []), {}) as never);
    const reopen = vi.spyOn(remindersApi, 'reopen').mockImplementation(async () => ((open = [reminder()]), {}) as never);
    const user = userEvent.setup();
    show(<ReminderList frame={(list) => <section aria-label="Reminders">{list}</section>} />);

    expect(await screen.findByText('84.20 EUR, to City Power')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'From City Power: Your bill for December' })).toHaveAttribute('href', '/emails?email=7');
    await user.click(screen.getByRole('checkbox', { name: 'Mark Pay the electricity bill done' }));
    expect(complete).toHaveBeenCalledWith(1);
    await waitFor(() => expect(screen.queryByRole('checkbox')).not.toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: 'Undo: Pay the electricity bill' }));
    expect(reopen).toHaveBeenCalledWith(1);
    expect(await screen.findByRole('checkbox')).toBeInTheDocument();
  });

  it('shows nothing without reminders', async () => {
    vi.spyOn(remindersApi, 'list').mockResolvedValue({ data: [] } as never);
    show(<ReminderList frame={(list) => <section aria-label="Reminders">{list}</section>} />);
    await waitFor(() => expect(remindersApi.list).toHaveBeenCalled());
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
  });
});
