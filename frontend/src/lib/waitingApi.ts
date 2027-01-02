import { z } from 'zod';

import type { components } from '../generated/api';
import { parseResponse, type Parsed } from './apiValidation';
import api from './httpClient';

type ApiSchemas = components['schemas'];

/** One thing that waits for the user. Titles, details and arguments are untrusted plain text. */
export type WaitingItem = ApiSchemas['WaitingItem'];
export type ApprovalDetail = ApiSchemas['ApprovalDetail'];
export type TidyingCount = ApiSchemas['TidyingCount'];

export interface WaitingList {
  /** What blocks work first. */
  items: WaitingItem[];
  /** Housekeeping, not part of the number the owl shows. */
  tidying: TidyingCount[];
}

export const waitingQueryKey = ['waiting'] as const;

const refSchema = z.looseObject({ id: z.number().int(), title: z.string() });

const itemSchema = z.looseObject({
  kind: z.enum([
    'approval', 'question', 'mail', 'planner_suggestion', 'coach_question', 'peer_question', 'conversation', 'trigger_proposal', 'vacation_proposal', 'memory_check', 'memory_question',
  ]),
  id: z.number().int(),
  is_blocking: z.boolean(),
  title: z.string(),
  detail: z.string(),
  created_at: z.string(),
  open_url: z.string(),
  thread: refSchema.extend({ is_main: z.boolean() }).nullable(),
  topic: refSchema.nullable(),
  approval: z
    .looseObject({
      call_id: z.string(),
      tool_id: z.string(),
      tool_name: z.string(),
      display_name: z.string(),
      risk_level: z.string(),
      reason: z.string(),
      args: z.unknown(),
    })
    .nullable(),
  question: z.looseObject({ block_id: z.string(), options: z.array(z.string()) }).nullable(),
  suggestion: z
    .looseObject({
      suggestion_type: z.enum(['task', 'event', 'task_update', 'event_update']),
      when: z.string().nullable(),
      all_day: z.boolean(),
      sender: z.string().nullable(),
    })
    .nullable(),
});

const listSchema = z.looseObject({
  items: z.array(itemSchema),
  tidying: z.array(z.looseObject({ kind: z.enum(['knowledge', 'wiki', 'skills', 'character']), count: z.number().int() })),
});

/** Everything that waits for the user, and the answer to an approval request. */
export const waitingApi = {
  list: (): Parsed<WaitingList> => parseResponse(listSchema)(api.get('/api/waiting')),
  /** Approve runs exactly the call shown, once; `always` also stops asking for the tool in chat. */
  answerApproval: (id: number, decision: ApiSchemas['ApprovalAnswer']['decision']) =>
    api.post<void>(`/api/waiting/approvals/${id}`, { decision }),
};
