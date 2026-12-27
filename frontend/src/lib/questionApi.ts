import api from './httpClient';
import type { UIBlockRow } from './uiBlocks';

/** What the user presses under a question Janus asks. */
export const questionApi = {
  /**
   * Keeps the answer; `null` skips the question. With `send` the server also sends the answer to
   * the thread, which has no chat session here.
   */
  answer: (conversationId: number, blockId: string, option: number | null, { send = false }: { send?: boolean } = {}) =>
    api.post<UIBlockRow>(`/api/conversations/${conversationId}/ui-blocks/${encodeURIComponent(blockId)}/answer`, {
      option,
      ...(send && { send }),
    }),
  /** Marks a thread read: its report was seen in the main chat. */
  read: (conversationId: number) => api.post<void>(`/api/conversations/${conversationId}/read`),
  /** Marks a conversation read without opening it, and skips its question. */
  skip: (conversationId: number) => api.post<void>(`/api/conversations/${conversationId}/skip`),
};
