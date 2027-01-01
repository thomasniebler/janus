import api from './lib/httpClient';
import { parseResponse } from './lib/apiValidation';
import type { Parsed } from './lib/apiValidation';
import { z } from 'zod';

/** A skill Janus wrote for something the user keeps asking for. */
export const skillSuggestionSchema = z.looseObject({
  id: z.number().int(),
  /** What the user wants done, in one line. */
  goal: z.string(),
  name: z.string(),
  description: z.string(),
  /** What Janus would do from now on. */
  summary: z.array(z.string()),
  content: z.string(),
  /** The library skill this is a new version of. */
  extends_skill_id: z.number().int().nullable(),
  /** In how many different chats; each day of the main chat counts as one. */
  chats: z.number().int(),
  last_asked_at: z.string(),
});

export type SkillSuggestion = z.infer<typeof skillSuggestionSchema>;

const settingsSchema = z.object({ min_chats: z.number().int() });

export const skillSuggestionsApi = {
  list: (): Parsed<SkillSuggestion[]> => parseResponse(z.array(skillSuggestionSchema))(api.get('/api/skills/suggestions')),
  /** Close a suggestion for good. */
  dismiss: (id: number) => api.post(`/api/skills/suggestions/${id}/dismiss`),
  getMinChats: (): Parsed<{ min_chats: number }> => parseResponse(settingsSchema)(api.get('/api/skills/suggestions/settings')),
  setMinChats: (minChats: number): Parsed<{ min_chats: number }> =>
    parseResponse(settingsSchema)(api.put('/api/skills/suggestions/settings', { min_chats: minChats })),
};
