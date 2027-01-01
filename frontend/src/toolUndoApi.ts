import api from './lib/httpClient';
import type { components } from './generated/api';

export type ToolUndo = components['schemas']['ToolUndoInfo'];

/** The chat tools whose calls can be taken back; only their tool lines ask the server for an Undo. */
export const UNDOABLE_TOOLS: ReadonlySet<string> = new Set([
  'create_local_task',
  'update_calendar_event',
  'relabel_email',
  'relabel_emails_batch',
  'add_memory_fact',
]);

const SHARED_FOR_MS = 5000;
let shared: { at: number; offers: Promise<ToolUndo[]> } | null = null;

/** Undo for chat tool calls: which calls can still be taken back, and taking one back. */
export const toolUndoApi = {
  /**
   * The user's calls that can still be undone. Every message of a chat asks when the page loads, so they share one
   * answer for a few seconds; `fresh` asks again, for a call that has just finished.
   */
  open: (fresh = false): Promise<ToolUndo[]> => {
    const now = Date.now();
    if (fresh || !shared || now - shared.at > SHARED_FOR_MS) {
      shared = { at: now, offers: api.get<ToolUndo[]>('/api/tool-undos').then((response) => response.data) };
    }
    return shared.offers;
  },
  /** Takes the call back. 410 once it is undone or its ten minutes are over, 409 when the inverse failed. */
  undo: (callId: string): Promise<ToolUndo> => {
    shared = null;
    return api.post<ToolUndo>(`/api/tool-undos/${encodeURIComponent(callId)}`).then((response) => response.data);
  },
};
