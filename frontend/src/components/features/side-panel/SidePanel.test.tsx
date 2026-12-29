import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { plannerApi } from '../../../api';
import { ChatSessionContext, type ChatSessionValue } from '../../../contexts/chatSession';
import { relevantMailApi } from '../../../lib/relevantMailApi';
import { chatSession, chatThread } from '../../../test/chatFixtures';
import type { Task, ToolCallRecord } from '../../../types';
import { ShowPanelButton, SidePanel, SidePanelFold, SidePanelOverlay } from './SidePanel';
import { panelTask, relevantMail } from './panelFixtures';
import { SidePanelContext } from './sidePanel';
import { useSidePanelState } from './useSidePanelState';

vi.mock('../../../api', async (importOriginal) => {
  const { mockApiModule } = await import('../../../test/apiMock');
  return mockApiModule(importOriginal);
});

const taskCall = { call_id: 'c', tool_id: 'planner.local.write', tool_name: 'update_local_task' } as ToolCallRecord;

let queryClient: QueryClient;
let setSession: (overrides: Partial<ChatSessionValue>) => void;
let tasks: Task[];

const Panel = ({ isBeside }: { isBeside: boolean }) => {
  const panel = useSidePanelState(isBeside);
  return (
    <SidePanelContext.Provider value={panel}>
      <ShowPanelButton />
      {isBeside && panel.isOpen && <SidePanel />}
      <SidePanelOverlay />
      <SidePanelFold />
    </SidePanelContext.Provider>
  );
};

const page = (isBeside: boolean, session: Partial<ChatSessionValue>) => (
  <MemoryRouter>
    <QueryClientProvider client={queryClient}>
      <ChatSessionContext.Provider value={chatSession(session)}>
        <Panel isBeside={isBeside} />
      </ChatSessionContext.Provider>
    </QueryClientProvider>
  </MemoryRouter>
);

const renderPanel = async (isBeside = true, session: Partial<ChatSessionValue> = {}) => {
  const { rerender } = render(page(isBeside, session));
  setSession = (next) => rerender(page(isBeside, { ...session, ...next }));
  await waitFor(() => expect(queryClient.isFetching()).toBe(0));
};

/** Janus works on a message with a task tool; meanwhile the list becomes `after`. */
const janusChanges = async (after: Task[]) => {
  const messages: ChatSessionValue['messages'] = [
    { role: 'user', content: 'Move it' },
    { role: 'assistant', content: '', toolCalls: [taskCall] },
  ];
  setSession({ isBusy: true, messages: messages.slice(0, 1) });
  setSession({ isBusy: true, messages });
  tasks = after;
  await act(() => queryClient.invalidateQueries({ queryKey: ['planner', 'tasks'] }));
  setSession({ isBusy: false, messages });
};

describe('tasks and mail beside the chat', () => {
  beforeEach(() => {
    window.localStorage.clear();
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    tasks = [panelTask(1, 'Tax papers', { due_at: '2020-01-01T12:00:00' }), panelTask(2, 'Bill')];
    vi.mocked(plannerApi.getTasks).mockImplementation(async () => ({ data: tasks }));
    vi.spyOn(relevantMailApi, 'get').mockResolvedValue({ data: relevantMail } as never);
  });
  afterEach(() => vi.restoreAllMocks());

  it('opens by itself when Janus turns to the tasks, and marks what it changed until the next message', async () => {
    await renderPanel();
    expect(screen.queryByRole('region', { name: 'Tasks and mail' })).toBeNull();
    await janusChanges([{ ...tasks[0], due_at: null }, panelTask(3, 'Tyres')]);

    const panel = within(screen.getByRole('region', { name: 'Tasks and mail' }));
    expect(panel.getByText(/^Moved from/)).toBeInTheDocument();
    expect(panel.getByText('New')).toBeInTheDocument();
    expect(panel.getByText('Done')).toBeInTheDocument();
    expect(panel.getByRole('checkbox', { name: 'Mark Bill done' })).toBeChecked();
    // The finished one is shown, but no longer counts.
    expect(panel.getByRole('tab', { name: 'Tasks 2' })).toHaveAttribute('aria-selected', 'true');

    setSession({ isBusy: true, messages: [{ role: 'user', content: 'Thanks' }] });
    expect(panel.queryByText('New')).toBeNull();
    expect(panel.queryByText('Bill')).toBeNull();
  });

  it('opens for a reply that was complete at once, but not for one from before', async () => {
    const messages: ChatSessionValue['messages'] = [{ role: 'assistant', content: 'Moved.', toolCalls: [taskCall] }];
    await renderPanel(true, { messages });
    expect(screen.queryByRole('region', { name: 'Tasks and mail' })).toBeNull();
    setSession({ isBusy: true, messages: [...messages, { role: 'user', content: 'Move it' }] });
    setSession({ isBusy: false, messages: [...messages, { role: 'user', content: 'Move it' }, ...messages] });
    expect(screen.getByRole('region', { name: 'Tasks and mail' })).toBeInTheDocument();
  });

  it('opens when the chat was stored only after the reply', async () => {
    await renderPanel(true, { messages: [], activeConversationId: null });
    const messages: ChatSessionValue['messages'] = [{ role: 'user', content: 'Move it' }];
    setSession({ isBusy: true, messages });
    setSession({ isBusy: false, messages });
    setSession({ isBusy: false, messages: [...messages, { role: 'assistant', content: 'Moved.', toolCalls: [taskCall] }], activeConversationId: 9 });
    expect(screen.getByRole('region', { name: 'Tasks and mail' })).toBeInTheDocument();
  });

  describe('a task with a thread', () => {
    const linked = (overrides: Parameters<typeof chatThread>[0] = {}) =>
      chatThread({ state: 'approval', todo: { id: tasks[0].id, title: tasks[0].title, done: false }, ...overrides });
    /** What the server lists; written into the cache, because the module that asks for it may be loaded without the mock. */
    const listThreads = (...threads: ReturnType<typeof chatThread>[]) => {
      queryClient.setQueryDefaults(['conversations'], { enabled: false });
      queryClient.setQueryData(['conversations'], threads);
    };

    it('leads to the thread, and asks about it when the task is ticked off while the thread waits', async () => {
      listThreads(linked());
      const [first] = tasks;
      vi.mocked(plannerApi.updateLocalTask).mockImplementation(async () => {
        tasks = tasks.slice(1);
        listThreads(linked({ close_asked: true, todo: { id: first.id, title: first.title, done: true } }));
        return { data: first } as never;
      });
      await renderPanel();
      const user = userEvent.setup();
      await user.click(screen.getByRole('button', { name: 'Tasks and mail' }));
      expect(screen.getByRole('button', { name: 'Thread needs your approval' })).toBeInTheDocument();
      await user.click(screen.getByRole('checkbox', { name: `Mark ${first.title} done` }));
      expect(await screen.findByRole('button', { name: 'Close both' })).toBeInTheDocument();
      expect(screen.getByRole('checkbox', { name: `Mark ${first.title} done` })).toBeChecked();
      expect(screen.queryByRole('region', { name: 'Ticked off' })).not.toBeInTheDocument(); // it stays where it was
    });

    it('asks about a task that was ticked off elsewhere', async () => {
      listThreads(linked({ state: 'running', close_asked: true, todo: { id: 99, title: 'Book Vienna', done: true } }));
      await renderPanel();
      await userEvent.setup().click(screen.getByRole('button', { name: 'Tasks and mail' }));
      const asked = within(screen.getByRole('region', { name: 'Ticked off' }));
      expect(asked.getByText('Book Vienna')).toBeInTheDocument();
      expect(asked.getByRole('button', { name: 'Keep running' })).toBeInTheDocument();
    });

    it('says when a task was closed with its thread', async () => {
      listThreads(linked({ state: 'running' }));
      const [first] = tasks;
      await renderPanel();
      act(() => listThreads(linked({ state: 'done', done_at: '2026-12-26T10:00:00Z', todo: { id: first.id, title: first.title, done: true } })));
      await janusChanges(tasks.slice(1));
      expect(await screen.findByText('Done with its thread')).toBeInTheDocument();
    });
  });

  it('takes a change back: a moved task gets its date, a new one goes', async () => {
    const [original] = tasks;
    const update = vi.mocked(plannerApi.updateLocalTask).mockImplementation(async () => {
      tasks = [original, ...tasks.slice(1)];
      return { data: original };
    });
    const remove = vi.mocked(plannerApi.deleteLocalItem).mockImplementation(async () => {
      tasks = tasks.filter((task) => task.id !== 3);
      return {} as never;
    });
    await renderPanel();
    await janusChanges([{ ...original, due_at: null }, tasks[1], panelTask(3, 'Tyres')]);

    await userEvent.click(screen.getByRole('button', { name: 'Undo: Tax papers' }));
    await waitFor(() => expect(screen.queryByText(/^Moved from/)).toBeNull());
    expect(update).toHaveBeenCalledWith(1, { title: 'Tax papers', status: 'To Do', due_at: '2020-01-01T12:00:00', scheduled_for: null });
    await userEvent.click(screen.getByRole('button', { name: 'Undo: Tyres' }));
    await waitFor(() => expect(screen.queryByText('Tyres')).toBeNull());
    expect(remove).toHaveBeenCalledWith('tasks', 3);
  });

  it('does not mark what the user does in the panel', async () => {
    vi.mocked(plannerApi.updateLocalTask).mockImplementation(async (id) => {
      tasks = tasks.filter((task) => task.id !== id);
      return { data: panelTask(id, 'Bill', { status: 'Done' }) };
    });
    vi.mocked(plannerApi.createLocalTask).mockImplementation(async ({ title }) => {
      const added = panelTask(4, title);
      tasks = [...tasks, added];
      return { data: added };
    });
    await renderPanel();
    await janusChanges(tasks);
    await userEvent.click(screen.getByRole('checkbox', { name: 'Mark Bill done' }));
    await waitFor(() => expect(screen.queryByText('Bill')).toBeNull());
    await userEvent.type(screen.getByRole('textbox', { name: 'Add a task' }), 'Buy milk{Enter}');
    expect(await screen.findByText('Buy milk')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Undo/ })).toBeNull();
  });

  it('lists mail that needs an answer first; Reply asks Janus for a draft and Skip takes it off', async () => {
    const sendText = vi.fn(() => true);
    const skip = vi.spyOn(relevantMailApi, 'skip').mockResolvedValue({} as never);
    await renderPanel(true, { sendText });
    await userEvent.click(screen.getByRole('button', { name: 'Tasks and mail' }));
    await userEvent.click(screen.getByRole('tab', { name: 'Mail 1' }));

    const waiting = within(screen.getByRole('region', { name: 'Needs your answer' }));
    await userEvent.click(waiting.getByRole('button', { name: 'Reply to Your appointment on Monday' }));
    expect(sendText).toHaveBeenCalledWith('Please draft a reply to email 7.');
    await userEvent.click(waiting.getByRole('button', { name: 'Skip Your appointment on Monday' }));
    expect(skip).toHaveBeenCalledWith(7);
    const rest = within(screen.getByRole('region', { name: 'Good to know' }));
    expect(rest.getByRole('link', { name: /Your bill for December/ })).toHaveAttribute('href', '/emails?email=8');
    expect(rest.queryByRole('button')).toBeNull();
    expect(screen.getByRole('link', { name: '3 others in two days' })).toHaveAttribute('href', '/emails');
  });

  it('stays closed once closed, also after a reload', async () => {
    window.localStorage.setItem('janus.sidePanel', 'mail');
    await renderPanel();
    expect(screen.getByRole('tab', { name: 'Mail 1' })).toHaveAttribute('aria-selected', 'true');
    await userEvent.click(screen.getByRole('button', { name: 'Close tasks and mail' }));
    expect(screen.queryByRole('region', { name: 'Tasks and mail' })).toBeNull();
    expect(window.localStorage.getItem('janus.sidePanel')).toBeNull();
  });

  it('is one line above the composer where there is no room, and does not unfold by itself', async () => {
    await renderPanel(false);
    expect(screen.getByRole('button', { name: '2 tasks, 1 mail to answer' })).toBeInTheDocument();
    await janusChanges([...tasks, panelTask(3, 'Tyres')]);
    expect(screen.queryByRole('region', { name: 'Tasks and mail' })).toBeNull();
    await userEvent.click(screen.getByRole('button', { name: '3 tasks, 1 just changed' }));
    expect(within(screen.getByRole('region', { name: 'Tasks and mail' })).getByText('Tyres')).toBeInTheDocument();
  });

  it('can be unfolded with nothing to count, to read mail or add the first task', async () => {
    tasks = [];
    vi.mocked(relevantMailApi.get).mockResolvedValue({ data: { ...relevantMail, needs_answer: [] } } as never);
    await renderPanel(false);
    await userEvent.click(screen.getByRole('button', { name: 'Tasks and mail' }));
    expect(screen.getByRole('textbox', { name: 'Add a task' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('tab', { name: 'Mail' }));
    expect(screen.getByRole('region', { name: 'Good to know' })).toBeInTheDocument();
  });

  it('says when tasks or mail cannot be loaded', async () => {
    vi.mocked(plannerApi.getTasks).mockRejectedValue(new Error('down'));
    vi.mocked(relevantMailApi.get).mockRejectedValue(new Error('down'));
    window.localStorage.setItem('janus.sidePanel', 'tasks');
    await renderPanel();
    expect(screen.getByRole('alert')).toHaveTextContent('Your tasks could not be loaded.');
    await userEvent.click(screen.getByRole('tab', { name: 'Mail' }));
    expect(screen.getByRole('alert')).toHaveTextContent('Your mail could not be loaded.');
  });
});
