import { z } from 'zod';

import { parseResponse } from './apiValidation';
import api from './httpClient';

const hitSchema = z.looseObject({
  source: z.string(),
  id: z.union([z.number(), z.string()]),
  title: z.string(),
  snippet: z.string().default(''),
  when: z.string().nullable().optional(),
});

const resultSchema = z.looseObject({
  hits: z.array(hitSchema),
  searched: z.array(z.string()),
  not_searched: z.array(z.looseObject({ source: z.string(), reason: z.string() })),
});

export type SearchHit = z.infer<typeof hitSchema>;
export type SearchResult = z.infer<typeof resultSchema>;

/** One search over the user's stored mail, tasks and topics. */
export const searchApi = {
  search: (query: string) => parseResponse(resultSchema)(api.get('/api/search', { params: { q: query } })),
};
