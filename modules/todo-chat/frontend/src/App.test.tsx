import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { janusApi } from './api/janus';
import type { ChatEvent, ConnectionSettings, PlannerTask } from './types';

vi.mock('./api/janus', () => ({
  janusApi: {
    settings: vi.fn(),
    login: vi.fn(),
    saveSettings: vi.fn(),
    listTasks: vi.fn(),
    listConversations: vi.fn(),
    setConversationId: vi.fn(),
    updateTask: vi.fn(),
    createTask: vi.fn(),
    completeTask: vi.fn(),
    hideSidebar: vi.fn(),
    getConversation: vi.fn(),
    sendChat: vi.fn(),
    answerApproval: vi.fn(),
    stopChat: vi.fn(),
  },
}));

const connectedSettings: ConnectionSettings = {
  base_url: 'http://localhost:8080',
  conversation_id: null,
  connected: true,
  username: 'janus-user',
  storage: 'persistent',
  unreachable: null,
};

function task(overrides: Partial<PlannerTask> = {}): PlannerTask {
  return {
    id: 1,
    title: 'Root task',
    description: null,
    status: 'Todo',
    urgency: 'normal',
    priority: null,
    due_at: null,
    scheduled_for: null,
    completed_at: null,
    parent_task_id: null,
    sort_order: null,
    child_count: 0,
    open_child_count: 0,
    read_only: false,
    source: 'manual',
    children: [],
    ...overrides,
  };
}

describe('App refresh selection', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(janusApi.settings).mockResolvedValue(connectedSettings);
    vi.mocked(janusApi.listConversations).mockResolvedValue([]);
  });

  it('falls back when the selected task disappears after refresh', async () => {
    const child = task({
      id: 2,
      title: 'Nested task',
      parent_task_id: 1,
    });
    vi.mocked(janusApi.listTasks)
      .mockResolvedValueOnce([
        task({
          title: 'Parent task',
          child_count: 1,
          open_child_count: 1,
          children: [child],
        }),
      ])
      .mockResolvedValueOnce([
        task({
          id: 3,
          title: 'Replacement task',
        }),
      ]);

    render(<App />);
    const user = userEvent.setup();

    await screen.findByRole('button', { name: /nested tasktodo/i });
    await user.click(screen.getByRole('button', { name: /nested tasktodo/i }));
    expect(await screen.findByDisplayValue('Nested task')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Refresh' }));

    await waitFor(() => {
      expect(screen.getByDisplayValue('Replacement task')).toBeInTheDocument();
    });
  });

  it('creates a root task even when another task is selected', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    vi.mocked(janusApi.createTask).mockResolvedValue(task({ id: 2, title: 'New root' }));

    render(<App />);
    const user = userEvent.setup();

    await screen.findByRole('button', { name: /root tasktodo/i });
    await user.type(screen.getByPlaceholderText('Add a task…'), 'New root');
    await user.click(screen.getByRole('button', { name: 'Add task' }));

    await waitFor(() => {
      expect(janusApi.createTask).toHaveBeenCalledWith('New root', null, 'normal');
    });
  });

  it('creates a subtask only when explicitly requested', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    vi.mocked(janusApi.createTask).mockResolvedValue(task({ id: 2, title: 'New child', parent_task_id: 1 }));

    render(<App />);
    const user = userEvent.setup();

    await screen.findByRole('button', { name: /root tasktodo/i });
    await user.type(screen.getByPlaceholderText('Add a task…'), 'New child');
    await user.click(screen.getByRole('button', { name: 'Add subtask' }));

    await waitFor(() => {
      expect(janusApi.createTask).toHaveBeenCalledWith('New child', 1, 'normal');
    });
  });

  it('prefills the login form from the desktop shell endpoint', async () => {
    vi.mocked(janusApi.settings).mockResolvedValue({
      ...connectedSettings,
      base_url: 'https://janus.example.com',
      connected: false,
    });

    render(<App />);

    expect(await screen.findByDisplayValue('https://janus.example.com')).toBeInTheDocument();
  });

  it('does not ask for an agent while authenticating', async () => {
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, connected: false });
    vi.mocked(janusApi.login).mockResolvedValue(connectedSettings);

    render(<App />);
    const user = userEvent.setup();

    expect(await screen.findByRole('button', { name: 'Connect' })).toBeInTheDocument();
    expect(screen.queryByText(/agent id/i)).not.toBeInTheDocument();
    await user.type(screen.getByLabelText('Username'), 'alice');
    await user.type(screen.getByLabelText('Password'), 'secret');
    await user.click(screen.getByRole('button', { name: 'Connect' }));

    await waitFor(() => {
      expect(janusApi.login).toHaveBeenCalledWith('http://localhost:8080', 'alice', 'secret');
    });
  });

  it('offers no agent picker: chat always speaks as the Janus character', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task({ urgency: 'critical' })]);

    render(<App />);

    expect(await screen.findByRole('combobox', { name: 'Conversation' })).toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Chat agent' })).not.toBeInTheDocument();
    expect(await screen.findByLabelText('High urgency — needs attention now')).toHaveTextContent('!');
  });
});

describe('App chat', () => {
  /** Plays Janus: `emit` streams events, `finish` completes the reply. */
  function holdReply() {
    let emit: (event: ChatEvent) => void = () => undefined;
    let finish: () => void = () => undefined;
    let fail: (reason: string) => void = () => undefined;
    vi.mocked(janusApi.sendChat).mockImplementation((_text, _context, onEvent) => {
      emit = onEvent;
      return new Promise<void>((resolve, reject) => {
        finish = resolve;
        fail = reject;
      });
    });
    return {
      emit: (event: ChatEvent) => act(() => emit(event)),
      finish: () => act(async () => finish()),
      fail: (reason: string) => act(async () => fail(reason)),
    };
  }

  const approval: ChatEvent = {
    type: 'approval',
    request: { call_id: 'c1', tool_name: 'update_task', display_name: 'Change local planner', reason: 'Changes your tasks', args: { due: '2027-01-04' }, args_truncated: false },
  };

  async function ask(text: string) {
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByRole('textbox', { name: 'Message' }), `${text}{Enter}`);
    return user;
  }

  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(janusApi.settings).mockResolvedValue(connectedSettings);
    vi.mocked(janusApi.listTasks).mockResolvedValue([]);
    vi.mocked(janusApi.listConversations).mockResolvedValue([{ id: 7, title: 'Week plan' }]);
    vi.mocked(janusApi.answerApproval).mockResolvedValue(undefined);
  });

  it('shows the reply while it arrives and keeps the earlier messages', async () => {
    const reply = holdReply();
    const user = await ask('First question');

    reply.emit({ type: 'start' });
    reply.emit({ type: 'delta', text: 'Half an ' });
    expect(screen.getByText('Half an')).toBeInTheDocument();
    reply.emit({ type: 'delta', text: 'answer' });
    reply.emit({ type: 'end' });
    await reply.finish();
    await user.type(screen.getByRole('textbox', { name: 'Message' }), 'Second question{Enter}');

    expect(screen.getByText('First question')).toBeInTheDocument();
    expect(screen.getByText('Half an answer')).toBeInTheDocument();
    expect(screen.getByText('Second question')).toBeInTheDocument();
  });

  it('asks for approval and passes the answer on', async () => {
    const reply = holdReply();
    const user = await ask('Move the dentist');

    reply.emit({ type: 'start' });
    reply.emit(approval);
    const card = screen.getByRole('group', { name: 'Approve Change local planner' });
    expect(card).toHaveTextContent('2027-01-04');
    await user.click(within(card).getByRole('button', { name: 'Approve' }));

    expect(janusApi.answerApproval).toHaveBeenCalledWith('c1', 'approve');
    expect(card).not.toBeInTheDocument();
  });

  it('withdraws an approval when the connection breaks', async () => {
    const reply = holdReply();
    await ask('Move the dentist');

    reply.emit(approval);
    await reply.fail('Janus closed the chat');

    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument();
    expect(screen.getByText(/Janus closed the chat/)).toBeInTheDocument();
  });

  it('stops a running reply', async () => {
    holdReply();
    vi.mocked(janusApi.stopChat).mockResolvedValue(undefined);
    const user = await ask('Long question');

    await user.click(screen.getByRole('button', { name: 'Stop' }));

    expect(janusApi.stopChat).toHaveBeenCalled();
  });

  it('loads the messages of a chosen conversation', async () => {
    vi.mocked(janusApi.setConversationId).mockResolvedValue({ ...connectedSettings, conversation_id: 7 });
    vi.mocked(janusApi.getConversation).mockResolvedValue({
      messages: [{ role: 'user', content: 'Old question' }, { role: 'assistant', content: 'Old answer' }],
    });
    render(<App />);

    await screen.findByRole('option', { name: 'Week plan' });
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Conversation' }), '7');

    expect(await screen.findByText('Old answer')).toBeInTheDocument();
    expect(screen.getByText('Old question')).toBeInTheDocument();
  });
});

describe('App chat history', () => {
  it('does not send before the history arrived, so it cannot erase a live reply', async () => {
    vi.resetAllMocks();
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, conversation_id: 7 });
    vi.mocked(janusApi.listTasks).mockResolvedValue([]);
    vi.mocked(janusApi.listConversations).mockResolvedValue([]);
    vi.mocked(janusApi.sendChat).mockResolvedValue(undefined);
    let arrive: () => void = () => undefined;
    vi.mocked(janusApi.getConversation).mockReturnValue(new Promise((resolve) => {
      arrive = () => resolve({ messages: [{ role: 'assistant', content: 'Old answer' }] });
    }));
    render(<App />);
    const input = await screen.findByRole('textbox', { name: 'Message' });

    await userEvent.type(input, 'New question{Enter}');
    expect(janusApi.sendChat).not.toHaveBeenCalled();
    expect(input).toHaveValue('New question');
    await act(async () => arrive());
    await userEvent.type(input, '{Enter}');

    expect(janusApi.sendChat).toHaveBeenCalledOnce();
    expect(screen.getByText('Old answer')).toBeInTheDocument();
    expect(screen.getByText('New question')).toBeInTheDocument();
  });
});

describe('App session', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(janusApi.listTasks).mockResolvedValue([]);
    vi.mocked(janusApi.listConversations).mockResolvedValue([]);
  });

  it('returns to the login screen when the session expires', async () => {
    vi.mocked(janusApi.settings)
      .mockResolvedValueOnce(connectedSettings)
      .mockResolvedValue({ ...connectedSettings, connected: false, storage: null });
    vi.mocked(janusApi.listTasks).mockRejectedValue('Your Janus session has expired. Please log in again.');

    render(<App />);

    expect(await screen.findByRole('button', { name: 'Connect' })).toBeInTheDocument();
    expect(screen.getByText(/session has expired/)).toBeInTheDocument();
  });

  it('says when the login will not survive a restart', async () => {
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, storage: 'until_reboot' });

    render(<App />);

    expect(await screen.findByText(/log in again after a restart/)).toBeInTheDocument();
  });

  it('keeps trying the saved login while Janus is unreachable', async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(janusApi.settings).mockResolvedValueOnce({ ...connectedSettings, base_url: 'http://nas:8080', connected: false, storage: null, unreachable: 'connection refused' }).mockResolvedValue(connectedSettings);

      render(<App />);
      await act(() => vi.advanceTimersByTimeAsync(0));
      expect(screen.getByLabelText('Janus URL')).toHaveValue('http://nas:8080');
      expect(screen.getByText(/connection refused/)).toBeInTheDocument();
      await act(() => vi.advanceTimersByTimeAsync(5000));

      expect(screen.getByRole('heading', { name: 'Tasks' })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
