import type { ConversationSummary } from '../types';
import api from './httpClient';

/** Words of the user that went from the main chat into a thread. */
export interface Handover {
  id: number;
  thread_id: number;
  text: string;
}

/** Where words belong instead; `mainChat` only takes them back, sending them there is up to the caller. */
export type MoveTarget = { threadId: number } | 'newThread' | 'mainChat';

const moveBody = (target: MoveTarget) => {
  if (target === 'mainChat') return {};
  return target === 'newThread' ? { new_thread: true } : { thread_id: target.threadId };
};

/** What becomes of threads and of the words passed on to them. */
export const threadApi = {
  /** Marks a thread as done or opens it again; its linked task follows. */
  setDone: (threadId: number, done: boolean) => api.patch<ConversationSummary>(`/api/conversations/${threadId}`, { done }),
  list: () => api.get<Handover[]>('/api/conversations/main/handovers'),
  move: (id: number, target: MoveTarget) => api.post<void>(`/api/conversations/main/handovers/${id}/move`, moveBody(target)),
  /** Whether a thread stops whose task was ticked off while it worked; otherwise it goes on to its end. */
  answerClose: (threadId: number, close: boolean) => api.post<void>(`/api/conversations/${threadId}/close`, { close }),
};
