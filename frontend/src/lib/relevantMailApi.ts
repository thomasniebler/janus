import { z } from 'zod';

import { parseResponse } from './apiValidation';
import api from './httpClient';
import { emailSchema } from './schemas';

const relevantMailSchema = z.looseObject({
  needs_answer: z.array(emailSchema),
  good_to_know: z.array(emailSchema),
  other_count: z.number(),
});

export type RelevantMail = z.infer<typeof relevantMailSchema>;

/** The mail beside the chat, and the mail its links lead to. */
export const relevantMailApi = {
  get: () => parseResponse(relevantMailSchema)(api.get('/api/emails/relevant')),
  /** One stored mail, also one the inbox list is too short for. */
  open: (emailId: number) => parseResponse(emailSchema)(api.get(`/api/emails/${emailId}`)),
  /** Takes a mail off the list of those that wait for an answer. */
  skip: (emailId: number) => api.delete<void>(`/api/emails/${emailId}/needs-reply`),
};
