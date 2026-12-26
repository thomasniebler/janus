import { useCallback, useEffect, useRef, useState } from 'react';
import { ChatPane } from './ChatPane';
import type { ChatState } from './ChatPane';
import { LoginScreen } from './LoginScreen';
import { Owl } from './Owl';
import type { Eye } from './Owl';
import { QuickAdd } from './QuickAdd';
import { TaskList } from './TaskList';
import { janusApi } from './api/janus';
import { daysUntil, toDueAt } from './dates';
import { errorText } from './labels';
import type { QuickTask } from './quickAdd';
import { earliestDue, flattenTasks, isDone } from './taskTree';
import type { ConnectionSettings, Conversation, PlannerTask, TaskPatch, TaskStatus } from './types';

/** How long to wait before asking for the saved login again while Janus is unreachable. */
const RECONNECT_MS = 5000;
const UNDO_MS = 8000;
/** From this many overdue or due tasks on, the owl's feathers stand on end. */
const STRESSFUL = 5;

type Undo = { task: PlannerTask; previous: TaskStatus };

function App() {
  const [settings, setSettings] = useState<ConnectionSettings | null>(null);
  /** `null` until Janus has answered for the first time. */
  const [tasks, setTasks] = useState<PlannerTask[] | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [offline, setOffline] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);
  const [undo, setUndo] = useState<Undo | null>(null);
  const [chatInput, setChatInput] = useState('');
  const [chatState, setChatState] = useState<ChatState>('idle');
  const [error, setError] = useState<string | null>(null);
  const today = useToday();
  const connected = Boolean(settings?.connected);
  /** Counts requests for the task list, so a slow old answer can't replace a newer one. */
  const taskRequest = useRef(0);

  /** Shows an error, and the login screen when Janus no longer accepts the session. */
  const fail = useCallback((reason: unknown) => {
    setError(errorText(reason));
    janusApi.settings().then((next) => {
      if (!next.connected) setSettings(next);
    }).catch(() => undefined);
  }, []);

  const loadTasks = useCallback(async () => {
    const request = ++taskRequest.current;
    const next = await janusApi.listTasks();
    if (request === taskRequest.current) setTasks(next);
  }, []);

  /** Loads everything again. A failure shows on the owl unless it ends the session. */
  const refresh = useCallback(async () => {
    try {
      const [next] = await Promise.all([janusApi.listConversations(), loadTasks()]);
      setConversations(next);
      setOffline(false);
    } catch (reason) {
      setOffline(true);
      const next = await janusApi.settings().catch(() => null);
      if (next && !next.connected) {
        setError(errorText(reason));
        setSettings(next);
      }
    }
  }, [loadTasks]);

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout> | undefined;
    let cancelled = false;
    const connect = () => {
      janusApi.settings().then((next) => {
        if (cancelled) return;
        // A login typed in meanwhile wins over the saved one.
        setSettings((current) => (current?.connected ? current : next));
        if (next.unreachable) retry = setTimeout(connect, RECONNECT_MS);
      }).catch((reason) => {
        if (!cancelled) setError(errorText(reason));
      });
    };
    connect();
    return () => {
      cancelled = true;
      clearTimeout(retry);
    };
  }, []);

  useEffect(() => {
    if (!connected) return;
    let cancelled = false;
    void refresh();
    janusApi.watchChanges((change) => {
      if (cancelled) return;
      if (change.type !== 'changed') void refresh();
      else {
        if (change.domains.includes('planner')) loadTasks().catch(() => undefined);
        if (change.domains.includes('conversations')) janusApi.listConversations().then(setConversations).catch(() => undefined);
      }
    }).catch(() => undefined).finally(() => {
      if (!cancelled) void refresh();
    });
    return () => {
      cancelled = true;
    };
  }, [connected, loadTasks, refresh]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing) return;
      const typing = event.target instanceof HTMLInputElement || event.target instanceof HTMLTextAreaElement;
      if (event.key === 'Escape') {
        // Leaving a field saves it.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
        if (openId !== null) setOpenId(null);
        else void janusApi.hideSidebar().catch(() => undefined);
      } else if (event.key === 'n' && !typing && !event.ctrlKey && !event.metaKey && !event.altKey) {
        event.preventDefault();
        document.getElementById('quick-add')?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [openId]);

  useEffect(() => {
    if (!undo) return;
    const timer = setTimeout(() => setUndo(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [undo]);

  /** Runs one change and shows its result. Says whether Janus accepted it. */
  const change = useCallback(async (action: () => Promise<unknown>) => {
    try {
      setError(null);
      await action();
      await loadTasks();
      return true;
    } catch (reason) {
      fail(reason);
      return false;
    }
  }, [fail, loadTasks]);

  const addTask = (task: QuickTask, parentId: number | null) =>
    change(() => janusApi.createTask(task.title, parentId, task.urgency, task.day && toDueAt(task.day)));

  const saveTask = (id: number, patch: TaskPatch) => change(() => janusApi.updateTask(id, patch));

  async function toggleTask(task: PlannerTask) {
    if (isDone(task)) {
      setUndo(null);
      await saveTask(task.id, { status: 'Todo' });
    } else if (await change(() => janusApi.completeTask(task.id))) {
      setUndo({ task, previous: task.status });
      setOpenId((current) => (current === task.id ? null : current));
    }
  }

  async function undoCompletion({ task, previous }: Undo) {
    setUndo(null);
    await saveTask(task.id, { status: previous });
  }

  function askJanus(text: string) {
    setChatInput(text);
    document.getElementById('chat-input')?.focus();
  }

  if (!settings?.connected) {
    return (
      <LoginScreen
        settings={settings}
        error={error}
        onLogin={async (...credentials) => {
          setError(null);
          try {
            const next = await janusApi.login(...credentials);
            setTasks(null);
            setSettings(next);
          } catch (reason) {
            setError(errorText(reason));
          }
        }}
      />
    );
  }

  const open = flattenTasks(tasks ?? []).filter((task) => !isDone(task));
  const dueDays = open.flatMap((task) => earliestDue({ ...task, children: [] }) ?? []).map((due) => daysUntil(due, today));
  const overdue = dueDays.filter((days) => days < 0).length;
  const mood = readMood({ offline, chatState, justDone: Boolean(undo), loaded: tasks !== null, openCount: open.length });

  return (
    <main className="app">
      <header className="top">
        <div>
          <h1>{mood.heading}</h1>
          <p>{offline ? 'Ich versuche es weiter' : tasks && countLabel(open.length)}{!offline && overdue > 0 && <>, <b>{overdue} überfällig</b></>}</p>
          <button className="hide" onClick={() => void janusApi.hideSidebar().catch(fail)}>Ausblenden</button>
        </div>
        <Owl left={mood.left} right={mood.right} ruffled={dueDays.filter((days) => days <= 0).length >= STRESSFUL} />
      </header>
      <div className="sheet">
        <QuickAdd today={today} onAdd={(task) => addTask(task, null)} />
        {settings.storage !== 'persistent' && <p className="note">{settings.storage === 'unsaved' ? 'Deine Anmeldung ließ sich nicht speichern.' : 'Ich habe keinen Schlüsselbund gefunden.'} Nach einem Neustart musst du dich wieder anmelden.</p>}
        {tasks && <TaskList tasks={tasks} today={today} openId={openId} onOpen={setOpenId} onToggle={toggleTask} onSave={saveTask} onAddStep={addTask} onAsk={askJanus} />}
      </div>
      <ChatPane settings={settings} conversations={conversations} tasks={tasks ?? []} today={today} input={chatInput} onInput={setChatInput} onSettings={setSettings} onReplied={refresh} onState={setChatState} onError={fail}>
        {error && <div className="bar" role="alert"><span>{error}</span><button onClick={() => setError(null)}>Schließen</button></div>}
        {undo && <div className="bar" role="status"><span>„{undo.task.title}“ ist erledigt</span><button onClick={() => void undoCompletion(undo)}>Zurück</button></div>}
      </ChatPane>
    </main>
  );
}

function countLabel(count: number) {
  if (count === 0) return 'Keine Aufgabe offen';
  return count === 1 ? '1 Aufgabe offen' : `${count} Aufgaben offen`;
}

type MoodInput = { offline: boolean; chatState: ChatState; justDone: boolean; loaded: boolean; openCount: number };

/** What the owl shows: what needs you comes first. */
function readMood({ offline, chatState, justDone, loaded, openCount }: MoodInput): { heading: string; left: Eye; right: Eye } {
  const left: Eye = { kind: 'number', value: openCount };
  if (chatState === 'asking') return { heading: 'Kurze Frage', left, right: { kind: 'wide' } };
  if (offline) return { heading: 'Offline', left: { kind: 'sleep' }, right: { kind: 'sleep' } };
  if (chatState === 'busy') return { heading: 'Ich denke nach', left, right: { kind: 'look', x: 16, y: -24 } };
  if (loaded && openCount === 0) return { heading: 'Alles erledigt', left: { kind: 'happy' }, right: { kind: 'happy' } };
  if (justDone) return { heading: 'Eine weniger', left, right: { kind: 'happy' } };
  return { heading: 'Dein Plan', left: loaded ? left : { kind: 'follow' }, right: { kind: 'follow' } };
}

/** The current day; the sidebar stays open past midnight. */
function useToday(): Date {
  const [today, setToday] = useState(() => new Date());
  useEffect(() => {
    const timer = setInterval(() => {
      setToday((current) => (daysUntil(new Date(), current) === 0 ? current : new Date()));
    }, 60_000);
    return () => clearInterval(timer);
  }, []);
  return today;
}

export default App;
