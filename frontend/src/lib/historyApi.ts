import type { ConversationMessage } from '../conversationTypes';
import api from './httpClient';

/** A decision the utility model noted. `text` is model output and shown as plain text. */
export interface TimelineDecision {
  id: number;
  text: string;
  decided_at: string;
}

/** One bar of the history timeline. `title` and `result` are model output and shown as plain text. */
export interface TimelineTopic {
  key: string;
  kind: 'thread' | 'section' | 'main';
  title: string;
  result: string;
  started_at: string;
  /** Null while the topic is open. */
  ended_at: string | null;
  /** `faded`: finished and no longer in what Janus reads without searching. */
  state: 'open' | 'finished' | 'faded';
  thread_id: number | null;
  episode_id: number | null;
  decisions: TimelineDecision[];
}

export interface DecisionContext {
  decision: TimelineDecision;
  conversation_id: number;
  /** The message the decision was made in. */
  message_id: number;
  messages: ConversationMessage[];
}

export const historyApi = {
  settings: () => api.get<{ enabled: boolean }>('/api/history/settings'),
  setEnabled: (enabled: boolean) => api.put<{ enabled: boolean }>('/api/history/settings', { enabled }),
  timeline: (days: number) => api.get<{ days: number; topics: TimelineTopic[] }>('/api/history/timeline', { params: { days } }),
  context: (decisionId: number) => api.get<DecisionContext>(`/api/history/decisions/${decisionId}/context`),
};
