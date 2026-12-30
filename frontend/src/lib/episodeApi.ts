import type { ConversationMessage } from '../conversationTypes';
import api from './httpClient';

/**
 * Finished work as one line: a done thread, or a finished subject of the main chat. `title` and
 * `result` are model output and shown as plain text.
 */
export interface Episode {
  id: number;
  kind: 'thread' | 'section';
  title: string;
  result: string;
  happened_at: string;
  /** The done thread it stands for; null for a subject of the main chat. */
  thread_id: number | null;
  /** The messages of the main chat it stands for; null for a thread. */
  first_message_id: number | null;
  last_message_id: number | null;
  /** 0 when fresh, towards 1 the closer it is to leaving the chat. */
  fade: number;
  fades_at: string;
}

export const episodeApi = {
  /** The finished work that has not faded from the main chat, oldest first. */
  list: () => api.get<Episode[]>('/api/conversations/main/episodes'),
  /** The messages a subject of the main chat stands for; opening them keeps its line for another while. */
  open: (id: number) =>
    api.post<{ episode: Episode; messages: ConversationMessage[] }>(`/api/conversations/main/episodes/${id}/open`),
};
