import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from './App';
import { janusApi } from './api/janus';
import { addDays, daysUntil, toDueAt } from './dates';
import { task } from './test/task';
import type { ChatEvent, ConnectionSettings, DomainChange } from './types';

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
    watchChanges: vi.fn(),
    openLink: vi.fn(),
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

/** Janus with a saved login; `report` plays a change made elsewhere. */
function connect() {
  vi.resetAllMocks();
  vi.mocked(janusApi.settings).mockResolvedValue(connectedSettings);
  vi.mocked(janusApi.listTasks).mockResolvedValue([]);
  vi.mocked(janusApi.listConversations).mockResolvedValue([{ id: 7, title: 'Wochenplanung' }]);
  vi.mocked(janusApi.hideSidebar).mockResolvedValue(undefined);
  let onChange: (change: DomainChange) => void = () => undefined;
  let end: () => void = () => undefined;
  vi.mocked(janusApi.watchChanges).mockImplementation((listener) => {
    onChange = listener;
    return new Promise<void>((resolve) => {
      end = resolve;
    });
  });
  return { report: (change: DomainChange) => act(async () => onChange(change)), end: () => act(async () => end()) };
}

describe('App tasks', () => {
  beforeEach(() => {
    connect();
    vi.mocked(janusApi.createTask).mockResolvedValue(task());
    vi.mocked(janusApi.updateTask).mockResolvedValue(task());
    vi.mocked(janusApi.completeTask).mockResolvedValue(task());
  });

  it('reads day and urgency from the quick add line', async () => {
    render(<App />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText('Neue Aufgabe'), 'Zahnarzt morgen !hoch{Enter}');

    const [title, parent, urgency, dueAt] = vi.mocked(janusApi.createTask).mock.calls[0];
    expect([title, parent, urgency]).toEqual(['Zahnarzt', null, 'high']);
    expect(daysUntil(new Date(dueAt as string), new Date())).toBe(1);
    expect(screen.getByLabelText('Neue Aufgabe')).toHaveValue('');
  });

  it('keeps a day in the title when its chip is dismissed', async () => {
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByLabelText('Neue Aufgabe');

    await user.type(input, 'Film morgen');
    await user.click(screen.getByRole('button', { name: 'Kein Datum, Text behalten' }));
    await user.type(input, '{Enter}');

    expect(janusApi.createTask).toHaveBeenCalledWith('Film morgen', null, 'normal', null);
  });

  it('keeps the line when Janus refuses the task', async () => {
    vi.mocked(janusApi.createTask).mockRejectedValue('Kein Platz');
    render(<App />);

    await userEvent.type(await screen.findByLabelText('Neue Aufgabe'), 'Zahnarzt{Enter}');

    expect(await screen.findByRole('alert')).toHaveTextContent('Kein Platz');
    expect(screen.getByLabelText('Neue Aufgabe')).toHaveValue('Zahnarzt');
  });

  it('completes a task and takes it back with its earlier status', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValueOnce([task({ status: 'In Progress' }), task({ id: 2, title: 'Rad' })]).mockResolvedValue([task({ status: 'Done' }), task({ id: 2, title: 'Rad' })]);
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: '„Steuererklärung“ abhaken' }));
    expect(janusApi.completeTask).toHaveBeenCalledWith(1);
    expect(await screen.findByRole('heading', { name: 'Eine weniger' })).toBeInTheDocument();
    expect(screen.getByText('1 Aufgabe offen')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Zurück' }));

    expect(janusApi.updateTask).toHaveBeenCalledWith(1, { status: 'In Progress' });
  });

  it('shows progress on steps and hides finished tasks until asked', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([
      task({ children: [task({ id: 2, title: 'Belege', status: 'Done' }), task({ id: 3, title: 'Spenden' })] }),
      task({ id: 4, title: 'Alte Aufgabe', status: 'Done' }),
    ]);
    render(<App />);

    expect(await screen.findByText('1 von 2')).toBeInTheDocument();
    expect(screen.getByText('Belege')).toBeInTheDocument();
    expect(screen.queryByText('Alte Aufgabe')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Erledigte zeigen (1)' }));
    expect(screen.getByText('Alte Aufgabe')).toBeInTheDocument();
  });

  it('saves notes on leaving the field, also through Escape', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Steuererklärung' }));
    await user.type(screen.getByLabelText('Notizen'), 'Blauer Ordner{Escape}');

    expect(janusApi.updateTask).toHaveBeenCalledWith(1, { description: 'Blauer Ordner' });
    expect(janusApi.hideSidebar).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.queryByLabelText('Notizen')).not.toBeInTheDocument());
    await user.keyboard('{Escape}');
    expect(janusApi.hideSidebar).toHaveBeenCalledOnce();
  });

  it('keeps what is typed while an earlier save is still running', async () => {
    let saved: () => void = () => undefined;
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    vi.mocked(janusApi.updateTask).mockReturnValueOnce(new Promise((resolve) => { saved = () => resolve(task()); }));
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Steuererklärung' }));
    const notes = screen.getByLabelText('Notizen');

    await user.type(notes, 'Blauer Ordner');
    await user.tab();
    await user.type(notes, ' im Regal');
    await act(async () => saved());

    expect(notes).toHaveValue('Blauer Ordner im Regal');
  });

  it('keeps the next quick add line typed while the first is being added', async () => {
    let added: () => void = () => undefined;
    vi.mocked(janusApi.createTask).mockReturnValueOnce(new Promise((resolve) => { added = () => resolve(task()); }));
    render(<App />);
    const user = userEvent.setup();
    const input = await screen.findByLabelText('Neue Aufgabe');

    await user.type(input, 'Zahnarzt{Enter}');
    await user.clear(input);
    await user.type(input, 'Fahrrad');
    await act(async () => added());

    expect(input).toHaveValue('Fahrrad');
  });

  it('changes the day in words and adds a step', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Steuererklärung' }));

    await user.click(screen.getByRole('button', { name: '+ Datum' }));
    await user.type(screen.getByLabelText('Anderer Tag'), 'irgendwann{Enter}');
    expect(screen.getByRole('alert')).toHaveTextContent('verstehe ich nicht');
    await user.clear(screen.getByLabelText('Anderer Tag'));
    await user.type(screen.getByLabelText('Anderer Tag'), 'in 3 Tagen{Enter}');
    expect(janusApi.updateTask).toHaveBeenCalledWith(1, { due_at: toDueAt(addDays(new Date(), 3)) });

    await user.click(screen.getByRole('button', { name: '+ Schritt' }));
    await user.type(screen.getByLabelText('Neuer Schritt'), 'Belege sortieren{Enter}');
    expect(janusApi.createTask).toHaveBeenCalledWith('Belege sortieren', 1, 'normal', null);
  });

  it('shows changes made elsewhere', async () => {
    const janus = connect();
    render(<App />);
    expect(await screen.findByRole('heading', { name: 'Alles erledigt' })).toBeInTheDocument();

    vi.mocked(janusApi.listTasks).mockResolvedValue([task({ title: 'Vom Handy' })]);
    await janus.report({ type: 'changed', domains: ['emails'] });
    expect(screen.queryByText('Vom Handy')).not.toBeInTheDocument();
    await janus.report({ type: 'changed', domains: ['planner'] });

    expect(screen.getByText('Vom Handy')).toBeInTheDocument();
  });

  it('sleeps while Janus is away and wakes up afterwards', async () => {
    const janus = connect();
    render(<App />);
    await screen.findByRole('heading', { name: 'Alles erledigt' });

    vi.mocked(janusApi.listTasks).mockRejectedValueOnce('connection refused');
    await janus.report({ type: 'offline' });
    expect(screen.getByRole('heading', { name: 'Offline' })).toBeInTheDocument();
    await janus.report({ type: 'live' });

    expect(screen.getByRole('heading', { name: 'Alles erledigt' })).toBeInTheDocument();
  });

  it('ignores a slow old answer that arrives after a newer one', async () => {
    const janus = connect();
    render(<App />);
    await screen.findByRole('heading', { name: 'Alles erledigt' });
    let arriveLate: () => void = () => undefined;
    vi.mocked(janusApi.listTasks)
      .mockReturnValueOnce(new Promise((resolve) => { arriveLate = () => resolve([task({ title: 'Veraltet' })]); }))
      .mockResolvedValueOnce([task({ title: 'Aktuell' })]);

    await janus.report({ type: 'changed', domains: ['planner'] });
    await janus.report({ type: 'changed', domains: ['planner'] });
    await act(async () => arriveLate());

    expect(screen.getByText('Aktuell')).toBeInTheDocument();
    expect(screen.queryByText('Veraltet')).not.toBeInTheDocument();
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
    request: { call_id: 'c1', tool_name: 'complete_local_task', display_name: 'Local planner', reason: 'Changes your tasks', args: { task_id: 1 }, args_truncated: false },
  };

  async function ask(text: string) {
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByRole('textbox', { name: 'Nachricht' }), `${text}{Enter}`);
    return user;
  }

  beforeEach(() => {
    connect();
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
    await user.type(screen.getByRole('textbox', { name: 'Nachricht' }), 'Second question{Enter}');

    expect(screen.getByText('First question')).toBeInTheDocument();
    expect(screen.getByText('Half an answer')).toBeInTheDocument();
    expect(screen.getByText('Second question')).toBeInTheDocument();
  });

  it('asks for approval and passes the answer on', async () => {
    vi.mocked(janusApi.listTasks).mockResolvedValue([task()]);
    const reply = holdReply();
    const user = await ask('Move the dentist');

    reply.emit({ type: 'start' });
    reply.emit(approval);
    const card = screen.getByRole('group', { name: 'Darf ich das abhaken?' });
    expect(card).toHaveTextContent('Steuererklärung');
    expect(screen.getByRole('heading', { name: 'Kurze Frage' })).toBeInTheDocument();
    await user.click(within(card).getByRole('button', { name: 'Ja, abhaken' }));

    expect(janusApi.answerApproval).toHaveBeenCalledWith('c1', 'approve');
    expect(card).not.toBeInTheDocument();
  });

  it('withdraws an approval when the connection breaks', async () => {
    const reply = holdReply();
    await ask('Move the dentist');

    reply.emit(approval);
    await reply.fail('Janus closed the chat');

    expect(screen.queryByRole('button', { name: 'Ja, abhaken' })).not.toBeInTheDocument();
    expect(screen.getByText(/Janus closed the chat/)).toBeInTheDocument();
  });

  it('stops a running reply', async () => {
    holdReply();
    vi.mocked(janusApi.stopChat).mockResolvedValue(undefined);
    const user = await ask('Long question');

    await user.click(screen.getByRole('button', { name: 'Stopp' }));

    expect(janusApi.stopChat).toHaveBeenCalled();
  });

  it('loads the messages of a chosen conversation', async () => {
    vi.mocked(janusApi.setConversationId).mockResolvedValue({ ...connectedSettings, conversation_id: 7 });
    vi.mocked(janusApi.getConversation).mockResolvedValue({
      messages: [{ role: 'user', content: 'Old question' }, { role: 'assistant', content: 'Old answer' }],
    });
    render(<App />);

    await userEvent.click(await screen.findByRole('button', { name: 'Verlauf' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Wochenplanung' }));

    expect(await screen.findByText('Old answer')).toBeInTheDocument();
    expect(screen.getByText('Old question')).toBeInTheDocument();
  });

  it('formats replies, opens links outside and loads no pictures', async () => {
    vi.mocked(janusApi.openLink).mockResolvedValue(undefined);
    const reply = holdReply();
    const user = await ask('Links?');

    reply.emit({ type: 'delta', text: '**Wichtig**: [Seite](https://example.com) ![Bild](https://example.com/x.png)' });
    expect(screen.getByText('Wichtig').tagName).toBe('STRONG');
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Seite' }));

    expect(janusApi.openLink).toHaveBeenCalledWith('https://example.com');
  });
});

describe('App chat history', () => {
  it('does not send before the history arrived, so it cannot erase a live reply', async () => {
    connect();
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, conversation_id: 7 });
    vi.mocked(janusApi.sendChat).mockResolvedValue(undefined);
    let arrive: () => void = () => undefined;
    vi.mocked(janusApi.getConversation).mockReturnValue(new Promise((resolve) => {
      arrive = () => resolve({ messages: [{ role: 'assistant', content: 'Old answer' }] });
    }));
    render(<App />);
    const input = await screen.findByRole('textbox', { name: 'Nachricht' });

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
    connect();
  });

  it('returns to the login screen when the session expires', async () => {
    vi.mocked(janusApi.settings)
      .mockResolvedValueOnce(connectedSettings)
      .mockResolvedValue({ ...connectedSettings, connected: false, storage: null });
    vi.mocked(janusApi.listTasks).mockRejectedValue('Deine Anmeldung ist abgelaufen.');

    render(<App />);

    expect(await screen.findByRole('button', { name: 'Anmelden' })).toBeInTheDocument();
    expect(screen.getByText(/Anmeldung ist abgelaufen/)).toBeInTheDocument();
  });

  it('passes the login on to the desktop shell', async () => {
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, base_url: 'https://janus.example.com', connected: false });
    vi.mocked(janusApi.login).mockResolvedValue(connectedSettings);
    render(<App />);
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText('Benutzername'), 'alice');
    await user.type(screen.getByLabelText('Passwort'), 'secret');
    await user.click(screen.getByRole('button', { name: 'Anmelden' }));

    expect(janusApi.login).toHaveBeenCalledWith('https://janus.example.com', 'alice', 'secret');
    expect(await screen.findByRole('heading', { name: 'Alles erledigt' })).toBeInTheDocument();
  });

  it('says when the login will not survive a restart', async () => {
    vi.mocked(janusApi.settings).mockResolvedValue({ ...connectedSettings, storage: 'until_reboot' });

    render(<App />);

    expect(await screen.findByText(/musst du dich wieder anmelden/)).toBeInTheDocument();
  });

  it('keeps trying the saved login while Janus is unreachable', async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(janusApi.settings).mockResolvedValueOnce({ ...connectedSettings, base_url: 'http://nas:8080', connected: false, storage: null, unreachable: 'connection refused' }).mockResolvedValue(connectedSettings);

      render(<App />);
      await act(() => vi.advanceTimersByTimeAsync(0));
      expect(screen.getByLabelText('Adresse von Janus')).toHaveValue('http://nas:8080');
      expect(screen.getByText(/connection refused/)).toBeInTheDocument();
      await act(() => vi.advanceTimersByTimeAsync(5000));

      expect(screen.getByRole('heading', { name: 'Alles erledigt' })).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });
});
