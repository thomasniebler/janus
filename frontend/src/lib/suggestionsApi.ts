import { z } from 'zod';

import type { Parsed } from './apiValidation';
import { parseResponse } from './apiValidation';
import api from './httpClient';

const suggestionCountsSchema = z.looseObject({
  planner: z.number(),
  skills: z.number(),
  character: z.number(),
  wiki: z.number(),
  knowledge: z.number(),
});

/** How many suggestions of each kind wait for the user. */
export interface SuggestionCounts {
  planner: number;
  skills: number;
  character: number;
  wiki: number;
  knowledge: number;
}

export const suggestionsApi = {
  counts: (): Parsed<SuggestionCounts> => parseResponse(suggestionCountsSchema)(api.get('/api/suggestions/counts')),
};
