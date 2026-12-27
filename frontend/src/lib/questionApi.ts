import api from './httpClient';

/** What the user presses under a question Janus asks. */
export const questionApi = {
  /** Keeps the answer; `null` skips the question. */
  answer: (conversationId: number, blockId: string, option: number | null) =>
    api.post<void>(`/api/conversations/${conversationId}/ui-blocks/${encodeURIComponent(blockId)}/answer`, { option }),
  /** Marks a conversation read without opening it, and skips its question. */
  skip: (conversationId: number) => api.post<void>(`/api/conversations/${conversationId}/skip`),
};
