import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';
import { z } from 'zod';

/** A repeated tool routine from the user's chats that could become a skill, or extend one (JAN-407). */
export const skillSuggestionSchema = z.looseObject({
  key: z.string(),
  tools: z.array(z.string()),
  /** Per step of `tools`: true where the step only sometimes belongs to the routine. */
  optional: z.array(z.boolean()),
  turns: z.number().int(),
  /** In how many different chats; each day of the main chat counts as one. */
  chats: z.number().int(),
  examples: z.array(z.string()),
  /** Excerpts of what the user asked in those turns. */
  requests: z.array(z.string()),
  /** The model-written goal, once `intents` has produced it. */
  intent: z.string().nullish(),
  /** A library skill that already covers part of the routine. */
  extends: z.object({ id: z.number().int(), name: z.string() }).nullish(),
  brief: z.string(),
});

export type SkillSuggestion = z.infer<typeof skillSuggestionSchema>;

export const skillSuggestionsApi = {
  list: (): Parsed<SkillSuggestion[]> => parseResponse(z.array(skillSuggestionSchema))(api.get('/api/skills/suggestions')),
  /** Write the missing intent lines (one model call, cached); without a model only cached lines come back. */
  intents: (): Parsed<{ intents: Record<string, string> }> =>
    parseResponse(z.object({ intents: z.record(z.string(), z.string()) }))(api.post('/api/skills/suggestions/intents')),
  /** Hide a suggestion for 30 days. */
  dismiss: (key: string) => api.post('/api/skills/suggestions/dismiss', { key }),
};
