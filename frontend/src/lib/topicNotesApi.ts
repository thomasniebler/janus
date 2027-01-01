import { z } from 'zod';

import api from './httpClient';
import type { components } from '../generated/api';
import { parseResponse, type Parsed } from './apiValidation';

/** Something that matters for one topic only. */
export type TopicNote = components['schemas']['TopicNoteResponse'];

const topicNoteSchema = z.looseObject({ id: z.number().int(), text: z.string(), by_user: z.boolean(), updated_at: z.string() });

const notesUrl = (topicId: number) => `/api/topics/${topicId}/notes`;

export const topicNotesQueryKey = (topicId: number) => ['topic-notes', topicId] as const;

export const topicNotesApi = {
  /** The newest first. */
  list: (topicId: number): Parsed<TopicNote[]> => parseResponse(z.array(topicNoteSchema))(api.get(notesUrl(topicId))),
  add: (topicId: number, text: string): Parsed<TopicNote> => parseResponse(topicNoteSchema)(api.post(notesUrl(topicId), { text })),
  edit: (topicId: number, noteId: number, text: string): Parsed<TopicNote> =>
    parseResponse(topicNoteSchema)(api.patch(`${notesUrl(topicId)}/${noteId}`, { text })),
  delete: (topicId: number, noteId: number) => api.delete<void>(`${notesUrl(topicId)}/${noteId}`),
};
