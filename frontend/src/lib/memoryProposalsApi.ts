import { z } from 'zod';
import api from './httpClient';
import { parseResponse, type Parsed } from './apiValidation';

const proposalSchema = z.looseObject({
  id: z.number(),
  /** `fact`: Janus is unsure whether to remember it. `merge`: one fact for several that overlap. */
  kind: z.enum(['fact', 'merge']),
  summary: z.string(),
  detail: z.string().nullable().default(null),
  /** For a `fact`: the user's own words it comes from. */
  quote: z.string().nullable().default(null),
  source_conversation_id: z.number().nullable().default(null),
  created_at: z.string(),
  /** For a `merge`: the facts it would replace. */
  replaces: z.array(z.looseObject({ id: z.number(), summary: z.string() })).default([]),
});

export type MemoryProposal = z.infer<typeof proposalSchema>;

/** Under the facts' key, so whatever refreshes the facts refreshes the proposals. */
export const memoryProposalsKey = ['memory-facts', 'proposals'] as const;

/** Changes to memory that wait for the user's word. */
export const memoryProposalsApi = {
  list: (): Parsed<MemoryProposal[]> => parseResponse(z.array(proposalSchema))(api.get('/api/memory/proposals')),
  /** Remember or drop an entry, or merge or keep apart the facts of a merge. */
  answer: (id: number, accept: boolean) => api.post<unknown>(`/api/memory/proposals/${id}`, { accept }),
};
