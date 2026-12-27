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

/** The mail beside the chat. */
export const relevantMailApi = {
  get: () => parseResponse(relevantMailSchema)(api.get('/api/emails/relevant')),
  /** Takes a mail off the list of those that wait for an answer. */
  skip: (emailId: number) => api.delete<void>(`/api/emails/${emailId}/needs-reply`),
};
