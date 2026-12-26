import type { Page } from '@playwright/test';
import type { ChatEvent, DomainChange, PlannerTask } from '../src/types';

type Call = { command: string; args: Record<string, unknown> };

type Shell = {
  calls: Call[];
  tasks: PlannerTask[];
  /** Sends an event of the running reply or of the change watcher. */
  emit: (command: 'send_chat' | 'watch_changes', event: ChatEvent | DomainChange) => void;
  finishChat: () => void;
};

declare global {
  interface Window {
    shell: Shell;
  }
}

/** The day the tests take place: a Saturday. */
export const TODAY = new Date('2026-12-26T10:00:00+01:00');

/**
 * Opens the sidebar with a stand-in for the Tauri commands, which keeps tasks in the page.
 * Everything inside `addInitScript` runs in the browser and can't use this file's scope.
 */
export async function openSidebar(page: Page, { connected = true, tasks = [] as Partial<PlannerTask>[] } = {}) {
  await page.clock.setFixedTime(TODAY);
  await page.addInitScript(({ connected, tasks }) => {
    const settings = { base_url: 'http://janus.test:8080', conversation_id: null, connected, username: 'demo', storage: 'persistent', unreachable: null };
    const newTask = (id: number, values: Partial<PlannerTask>): PlannerTask => ({
      id, title: '', description: null, status: 'Todo', urgency: 'normal', priority: null, due_at: null, scheduled_for: null, completed_at: null,
      parent_task_id: null, sort_order: null, child_count: 0, open_child_count: 0, read_only: false, source: 'manual', ...values,
    });
    const tree = (parent: number | null): PlannerTask[] =>
      shell.tasks.filter((task) => task.parent_task_id === parent).map((task) => ({ ...task, children: tree(task.id) }));
    const update = (id: number, patch: Partial<PlannerTask>) => {
      shell.tasks = shell.tasks.map((task) => (task.id === id ? { ...task, ...patch } : task));
      return shell.tasks.find((task) => task.id === id);
    };

    const callbacks = new Map<number, (message: unknown) => void>();
    const channels = new Map<string, { id: number; sent: number }>();
    let finishChat: () => void = () => undefined;
    const shell: Shell = {
      calls: [],
      tasks: tasks.map((task, index) => newTask(index + 1, task)),
      emit: (command, message) => {
        const channel = channels.get(command);
        if (!channel) throw new Error(`${command} is not running`);
        callbacks.get(channel.id)?.({ index: channel.sent++, message });
      },
      finishChat: () => finishChat(),
    };

    const commands: Record<string, (args: never) => unknown> = {
      get_connection_settings: () => ({ ...settings }),
      login: () => ({ ...Object.assign(settings, { connected: true }) }),
      list_local_tasks: () => tree(null),
      list_conversations: () => [],
      create_local_task: (args: { title: string; parentTaskId: number | null; urgency: PlannerTask['urgency']; dueAt: string | null }) => {
        const task = newTask(shell.tasks.length + 1, { title: args.title, parent_task_id: args.parentTaskId, urgency: args.urgency, due_at: args.dueAt });
        shell.tasks.push(task);
        return task;
      },
      update_local_task: (args: { taskId: number; patch: Partial<PlannerTask> }) => update(args.taskId, args.patch),
      complete_local_task: (args: { taskId: number }) => update(args.taskId, { status: 'Done' }),
      watch_changes: () => new Promise(() => undefined),
      send_chat: () => new Promise<void>((resolve) => { finishChat = resolve; }),
      answer_approval: () => null,
      hide_sidebar: () => null,
    };

    window.shell = shell;
    Object.assign(window, {
      __TAURI_INTERNALS__: {
        transformCallback: (callback: (message: unknown) => void) => {
          callbacks.set(callbacks.size + 1, callback);
          return callbacks.size;
        },
        unregisterCallback: () => undefined,
        invoke: async (command: string, args: Record<string, unknown> = {}) => {
          shell.calls.push({ command, args: { ...args, events: undefined } });
          if (args.events) channels.set(command, { id: (args.events as { id: number }).id, sent: 0 });
          if (!commands[command]) throw new Error(`Unknown command: ${command}`);
          return commands[command](args as never);
        },
      },
    });
  }, { connected, tasks });
  await page.goto('/');
}

/** The arguments of every call of one command so far. */
export function callsOf(page: Page, command: string) {
  return page.evaluate((name) => window.shell.calls.filter((call) => call.command === name).map((call) => call.args), command);
}

export function emit(page: Page, command: 'send_chat' | 'watch_changes', event: ChatEvent | DomainChange) {
  return page.evaluate(([name, message]) => window.shell.emit(name, message), [command, event] as const);
}
