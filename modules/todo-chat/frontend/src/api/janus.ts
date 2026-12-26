import { Channel, invoke } from '@tauri-apps/api/core';
import type { ApprovalDecision, ChatEvent, ChatMessage, ConnectionSettings, Conversation, DomainChange, PlannerTask, TaskPatch, Urgency } from '../types';

const browserPreviewSettings: ConnectionSettings = {
  base_url: 'http://localhost:8080',
  conversation_id: null,
  connected: false,
  username: null,
  storage: null,
  unreachable: null,
};

function inDesktopShell() {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
}

function desktopOnly<T>(command: string, args?: Record<string, unknown>) {
  if (!inDesktopShell()) {
    return Promise.reject(new Error('Das geht nur in der Desktop-App, nicht in der Browser-Vorschau.'));
  }
  return invoke<T>(command, args);
}

export const janusApi = {
  settings: () => (inDesktopShell() ? invoke<ConnectionSettings>('get_connection_settings') : Promise.resolve(browserPreviewSettings)),
  login: (baseUrl: string, username: string, password: string) =>
    desktopOnly<ConnectionSettings>('login', { baseUrl, username, password }),
  saveSettings: (baseUrl: string) => desktopOnly<ConnectionSettings>('save_connection_settings', { baseUrl }),
  listTasks: () => desktopOnly<PlannerTask[]>('list_local_tasks', { includeCompleted: true }),
  listConversations: () => desktopOnly<Conversation[]>('list_conversations'),
  getConversation: (conversationId: number) =>
    desktopOnly<{ messages: ChatMessage[] }>('get_conversation', { conversationId }),
  setConversationId: (conversationId: number | null) =>
    desktopOnly<ConnectionSettings>('set_conversation_id', { conversationId }),
  updateTask: (taskId: number, patch: TaskPatch) =>
    desktopOnly<PlannerTask>('update_local_task', { taskId, patch }),
  createTask: (title: string, parentTaskId: number | null, urgency: Urgency, dueAt: string | null) =>
    desktopOnly<PlannerTask>('create_local_task', { title, parentTaskId, urgency, dueAt }),
  completeTask: (taskId: number) => desktopOnly<PlannerTask>('complete_local_task', { taskId }),
  hideSidebar: () => desktopOnly<void>('hide_sidebar'),
  /** Resolves when the reply is complete; `onEvent` gets it piece by piece. */
  sendChat: (text: string, pageContext: string, onEvent: (event: ChatEvent) => void) => {
    if (!inDesktopShell()) return desktopOnly<void>('send_chat');
    const events = new Channel<ChatEvent>();
    events.onmessage = onEvent;
    return desktopOnly<void>('send_chat', { text, pageContext, events });
  },
  answerApproval: (callId: string, decision: ApprovalDecision) =>
    desktopOnly<void>('answer_approval', { callId, decision }),
  /** Reports what changes in Janus. Resolves when Janus ends the session. */
  watchChanges: (onChange: (change: DomainChange) => void) => {
    if (!inDesktopShell()) return desktopOnly<void>('watch_changes');
    const events = new Channel<DomainChange>();
    events.onmessage = onChange;
    return desktopOnly<void>('watch_changes', { events });
  },
  openLink: (url: string) => desktopOnly<void>('open_link', { url }),
  stopChat: () => desktopOnly<void>('stop_chat'),
};
