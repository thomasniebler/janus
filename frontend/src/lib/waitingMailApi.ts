import { z } from 'zod';

import { parseResponse } from './apiValidation';
import api from './httpClient';
import type { Email } from '../types';
import { emailSchema } from './schemas';

const sentMailSchema = z.looseObject({
  id: z.number(),
  recipients: z.string(),
  subject: z.string(),
  snippet: z.string(),
  sent_at: z.string(),
});

const waitingMailSchema = z.looseObject({
  for_me: z.array(emailSchema),
  for_them: z.array(sentMailSchema),
});

export type SentMail = z.infer<typeof sentMailSchema>;

export interface WaitingMail {
  /** Mail that waits for the user's answer. */
  for_me: Email[];
  /** Sent mail with a question that nobody answered yet. */
  for_them: SentMail[];
}

/** Who waits for whom in the mail: answers the user owes, and answers the user waits for. */
export const waitingMailApi = {
  get: () => parseResponse(waitingMailSchema)(api.get('/api/emails/waiting')) as Promise<{ data: WaitingMail }>,
  /** Stops waiting for an answer to one sent mail. */
  stopWaiting: (sentId: number) => api.delete<void>(`/api/emails/sent/${sentId}/waiting`),
};
